"""本机 Web 服务与 REST 接口。页面和外部 Agent 用的是同一套接口，说明见 /docs。"""
import hmac
import json
import re
import shutil
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal
from urllib.parse import quote, urlsplit

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from PIL import Image
from pydantic import BaseModel, Field

from . import __version__, annotate, api, demo, drafting, exchange, exporters, grading, i18n, identify, imaging, jobs, lesson, merge, omr, plugins, providers, quality, reading, report, word
from . import rubric as rb
from .store import Conflict, Exam, NotFound, parse_roster

STATIC = Path(__file__).parent / "static"
MAX_UPLOAD = 1 << 30
LOCAL = {"127.0.0.1", "localhost", "::1"}
queue = jobs.Jobs()


class ExamIn(BaseModel):
    title: str
    subject: str = ""
    reads: Literal[1, 2] = 2
    lang: str = Field("", max_length=10, description="考试的语言，如 zh、en。导出和 AI 写的说明跟着它走；改名时留空表示不变")


class RubricIn(BaseModel):
    rev: int
    rubric: dict


class TemplateIn(BaseModel):
    rev: int
    regions: dict[str, list[dict]]
    masks: list[dict] = []
    total: dict | None = None
    number: dict | None = Field(None, description="考号区：框的坐标，加 kind（bubble 填涂 / write 手写）和 digits 位数")


class Roster(BaseModel):
    students: list[dict]


class Assign(BaseModel):
    mapping: dict[str, str | None]


class Decision(BaseModel):
    paper: str
    point: str
    revision: int = Field(ge=0)
    action: Literal["score", "hold", "clear"]
    score: float | None = None
    note: str = Field("", max_length=500)


class Decisions(BaseModel):
    items: list[Decision]


class MarkIn(BaseModel):
    paper: str
    point: str
    box: dict | None = Field(None, description="整页坐标 {page,x,y,w,h}，0–1；null 表示改回 AI 的位置")


class IdentifyIn(BaseModel):
    method: str
    profile_id: str | None = None
    everyone: bool = Field(False, description="连已经对上的也重新识别，用来核对")


class RunIn(BaseModel):
    readers: list[Literal["A", "B", "C"]] = Field(min_length=1)
    questions: list[str] | None = None
    sample: int | None = Field(None, ge=1, le=1000, description="只判前几份，用来试批")
    force: bool = False


class SettingsIn(BaseModel):
    profiles: list[dict]
    readers: dict[Literal["A", "B", "C"], str | None]
    concurrency: int = Field(8, ge=1, le=32)


class PluginIn(BaseModel):
    enabled: bool


class ProfileRef(BaseModel):
    profile: dict


def create_app(token=None, port=None):
    """token 非空表示允许局域网访问，此时所有请求都要带口令。"""
    plugins.load_enabled(providers.load_settings()["plugins"])
    app = FastAPI(title="OpenGrade", version=__version__, description="本机 AI 阅卷接口。AI 只提交判读建议；教师给分走 decisions。")

    @app.middleware("http")
    async def guard(request: Request, call_next):
        host = urlsplit("//" + request.headers.get("host", "")).hostname or ""
        if token:
            given = (request.headers.get("authorization", "").removeprefix("Bearer ") or request.cookies.get("opengrade") or "")
            first = request.query_params.get("token", "")
            if first and hmac.compare_digest(first.encode(), token.encode()):
                r = Response(status_code=303, headers={"Location": "/"})
                r.set_cookie("opengrade", token, httponly=True, samesite="strict", max_age=86400 * 30)
                return r
            if not hmac.compare_digest(given.encode(), token.encode()):
                return JSONResponse({"error": "需要访问口令，请用启动时终端里显示的完整地址打开"}, 401)
        elif host not in LOCAL:  # 防 DNS 重绑定
            return JSONResponse({"error": "只允许本机访问"}, 403)
        if request.method not in ("GET", "HEAD"):
            origin = request.headers.get("origin")
            if origin and urlsplit(origin).netloc != request.headers.get("host"):  # 防其他网页偷偷提交
                return JSONResponse({"error": "拒绝来自其他网站的操作"}, 403)
            if int(request.headers.get("content-length") or 0) > MAX_UPLOAD:
                return JSONResponse({"error": "单次上传不能超过 1 GB，请分批"}, 413)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not request.url.path.startswith(("/docs", "/openapi")):
            response.headers.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; style-src 'self' 'unsafe-inline'; "
                                                           "frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if "cache-control" not in response.headers:
            response.headers["Cache-Control"] = "no-store" if request.url.path.startswith("/api") else "no-cache"
        return response

    def fail(code):
        async def handler(request, exc):
            return JSONResponse({"error": str(exc) or type(exc).__name__}, code)
        return handler
    for kind, code in ((Conflict, 409), (jobs.Busy, 409), (NotFound, 404), (ValueError, 400), (providers.ProviderError, 502)):
        app.add_exception_handler(kind, fail(code))

    @app.exception_handler(HTTPException)
    async def http_error(request, exc):
        return JSONResponse({"error": exc.detail}, exc.status_code)

    from fastapi.exceptions import RequestValidationError

    @app.exception_handler(RequestValidationError)
    async def invalid(request, exc):
        e = exc.errors()[0]
        return JSONResponse({"error": f"参数不对：{'.'.join(map(str, e['loc'][1:]))} {e['msg']}"}, 400)

    def idle(exam_id):
        if queue.running(exam_id):
            raise jobs.Busy("后台任务还在进行，请等它结束再改")

    def download(content, name, mime):
        return Response(content, media_type=mime, headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})

    def safe_name(title):
        return re.sub(r'[\\/:*?"<>|\s]+', "_", title)[:60]

    # ---------- 全局 ----------
    @app.get("/api/health")
    def health():
        from .store import home
        return {"ok": True, "version": __version__, "data": str(home())}

    @app.get("/api/settings")
    def get_settings():
        return providers.public_settings()

    def resolve_profile(raw):
        old = next((p for p in providers.load_settings()["profiles"] if p["id"] == raw.get("id")), None)
        return providers.clean_profile(raw | {"id": raw.get("id") or uuid.uuid4().hex[:8]}, old)

    @app.put("/api/settings")
    def put_settings(body: SettingsIn):
        with providers.LOCK:
            profiles = [resolve_profile(p) for p in body.profiles]
            ids = {p["id"] for p in profiles} | {"plugin:" + j["name"] for j in plugins.registry.all("judge")}
            providers.save_settings({"plugins": providers.load_settings()["plugins"], "profiles": profiles, "concurrency": body.concurrency,
                                     "readers": {k: body.readers.get(k) if body.readers.get(k) in (ids | {"none"} if k == "C" else ids) else None for k in "ABC"}})
        return providers.public_settings()

    @app.get("/api/plugins")
    def plugin_list():
        return {"folder": str(plugins.folder()), "api": plugins.API, "plugins": plugins.listing(providers.load_settings()["plugins"])}

    @app.put("/api/plugins/{pid}")
    def plugin_switch(pid: str, body: PluginIn):
        """启用或停用插件，立即生效。启用会运行插件代码，它能读到全部考试数据。"""
        with providers.LOCK:
            data = providers.load_settings()
            data["plugins"] = [p for p in data["plugins"] if p != pid]
            if body.enabled:
                state = plugins.enable(pid)
                if state["error"]:
                    raise ValueError(f"没有启用：{state['error']}")
                data["plugins"].append(pid)
            else:
                plugins.disable(pid)
            providers.save_settings(data)
        return plugin_list()

    @app.post("/api/settings/models")
    def models(body: ProfileRef):
        return {"models": providers.list_models(resolve_profile(body.profile))}

    @app.post("/api/settings/test")
    def test_model(body: ProfileRef):
        return providers.vision_test(resolve_profile(body.profile))

    # ---------- 考试 ----------
    @app.get("/api/exams")
    def exams():
        out = []
        for e in Exam.all():
            st = merge.state(e)
            cells = st["cells"].values()
            out.append({"id": e.id, **st["info"], "papers": len(st["papers"]), "questions": len(st["rubric"]["questions"]),
                        "full": rb.total(st["rubric"]), "template": bool(st["template"]["pages"]), "cells": len(st["cells"]), "pending": sum(c["score"] is None for c in cells),
                        "job": queue.get(e.id)})
        return out

    @app.post("/api/exams", status_code=201)
    def create(body: ExamIn):
        return {"id": Exam.create(body.title, body.subject, body.reads, lang=body.lang or "zh").id}

    @app.post("/api/demo", status_code=201)
    def create_demo(lang: str = "zh"):
        return {"id": demo.create(lang).id}

    @app.get("/api/exams/{eid}")
    def exam_state(eid: str):
        """整场考试的当前状态：评分标准、模板、试卷、名单、每个评分点的分数与来源。"""
        e = Exam(eid)
        st = merge.state(e)
        _, rubric_rev = e.get("rubric", with_rev=True)
        _, template_rev = e.get("template", with_rev=True)
        digest, snaps = merge.score_digest(st), e.snapshots()
        return st | {"id": eid, "rubric_rev": rubric_rev, "template_rev": template_rev, "job": queue.get(eid), "demo": demo.is_demo(e),
                     "problems": merge.finalize_problems(st), "snapshots": [s | {"current": s["digest"] == digest} for s in snaps]}

    @app.patch("/api/exams/{eid}")
    def rename(eid: str, body: ExamIn):
        e = Exam(eid)
        idle(eid)
        if not body.title.strip():
            raise ValueError("考试名称不能为空")
        e.put("info", e.get("info") | {"title": body.title.strip()[:80], "subject": body.subject.strip()[:40], "reads": body.reads} | ({"lang": body.lang} if body.lang else {}))
        return {"ok": True}

    @app.delete("/api/exams/{eid}")
    def remove(eid: str):
        e = Exam(eid)
        idle(eid)
        return {"moved_to": str(e.trash())}

    @app.get("/api/exams/{eid}/job")
    def job(eid: str):
        return {"job": queue.get(eid)}

    @app.delete("/api/exams/{eid}/job")
    def cancel(eid: str):
        queue.cancel(eid)
        return {"ok": True}

    # ---------- 评分标准 ----------
    @app.put("/api/exams/{eid}/rubric")
    def put_rubric(eid: str, body: RubricIn):
        e = Exam(eid)
        clean = rb.normalize(body.rubric)
        return {"rev": e.put("rubric", clean, body.rev), "rubric": clean, "total": rb.total(clean)}

    @app.post("/api/rubric/parse")
    async def parse_rubric(file: UploadFile = File(...)):
        """解析评分标准文件，只返回草稿，不保存。"""
        return {"rubric": rb.parse_file(file.filename or "", await file.read())}

    @app.get("/api/rubric/sample.xlsx")
    def sample(lang: str = "zh"):
        return download(report.sheet_bytes([(i18n.tr(lang, "评分标准"), rb.to_rows(rb.normalize(rb.SAMPLE if lang == "zh" else rb.SAMPLE_EN), lang))]), i18n.tr(lang, "评分标准模板") + ".xlsx",
                        exporters.XLSX)

    @app.get("/api/exams/{eid}/rubric.{fmt}")
    def export_rubric(eid: str, fmt: Literal["json", "xlsx"]):
        e = Exam(eid)
        data, lang = e.get("rubric"), i18n.of(e.get("info"))
        name = f"{safe_name(e.get('info')['title'])}_{i18n.tr(lang, '评分标准')}.{fmt}"
        if fmt == "json":
            return download(json.dumps(data, ensure_ascii=False, indent=2).encode(), name, "application/json")
        return download(report.sheet_bytes([(i18n.tr(lang, "评分标准"), rb.to_rows(data, lang))]), name,
                        exporters.XLSX)

    @app.post("/api/rubric/draft")
    def draft(profile_id: str = Form(...), text: str = Form(""), lang: str = Form("zh"), files: list[UploadFile] = File([])):
        """让 AI 从试卷或答案起草评分标准，只返回草稿。"""
        images = []
        for f in files:
            name, content = f.filename or "", f.file.read()
            if name.lower().endswith(".docx"):
                words, pages = word.read(name, content)
                text += f"\n\n【{name}】\n{words}"
            else:
                pages = [img for img, _ in imaging.pages_of(name, content)]
            images += [imaging.to_jpg(imaging.shrink(img, 2000)) for img in pages]
        if not images and not text.strip():
            raise ValueError("请上传试卷或答案，或者粘贴文字")
        if len(images) > 20:
            raise ValueError("一次最多 20 页，请只传答案页")
        rubric, usage, stated = drafting.draft_rubric(providers.profile(profile_id), text, images, lang)
        return {"rubric": rubric, "usage": usage, "stated": stated}

    # ---------- 答题卡模板 ----------
    @app.post("/api/exams/{eid}/template/pages")
    def template_pages(eid: str, files: list[UploadFile] = File(...)):
        e = Exam(eid)
        idle(eid)
        if e.papers():
            raise ValueError("已经导入试卷，不能再换模板。请新建一场考试，或先删除全部试卷")
        pages = []
        for f in files:
            for img, mm in imaging.pages_of(f.filename or "", f.file.read()):
                name = f"t{uuid.uuid4().hex[:10]}.jpg"
                imaging.save_jpg(img, e.dir / "template" / name, 90)
                pages.append({"file": name, "w": img.width, "h": img.height, "mm": mm})
        if not 1 <= len(pages) <= 20:
            raise ValueError("模板应为 1 到 20 页，就是一名学生的一整份答题卡")
        e.put("template", {"pages": pages, "regions": {}, "masks": [], "total": None, "number": None})
        return {"pages": pages}

    def boxes(items, count, what):
        out = []
        for b in items:
            try:
                box = {"page": int(b["page"]), **{k: round(float(b[k]), 5) for k in "xywh"}}
            except (KeyError, TypeError, ValueError):
                raise ValueError(f"{what}的框格式不对") from None
            if not (0 <= box["page"] < count and box["w"] >= 0.005 and box["h"] >= 0.005 and box["x"] >= 0 and box["y"] >= 0
                    and box["x"] + box["w"] <= 1.001 and box["y"] + box["h"] <= 1.001):
                raise ValueError(f"{what}的框太小或超出页面")
            out.append(box)
        return out

    @app.put("/api/exams/{eid}/template")
    def put_template(eid: str, body: TemplateIn):
        e = Exam(eid)
        t = e.get("template")
        n, known = len(t["pages"]), {q["id"] for q in e.get("rubric")["questions"]}
        regions = {q: boxes(b, n, f"第 {q} 题") for q, b in body.regions.items() if b and q in known}
        total = boxes([body.total], n, "总分位置")[0] if body.total else None
        number = None
        if body.number:
            kind, digits = body.number.get("kind"), body.number.get("digits")
            if kind not in ("bubble", "write") or not isinstance(digits, int) or not 1 <= digits <= 20:
                raise ValueError("考号区要选填涂或手写，位数为 1 到 20")
            number = boxes([body.number], n, "考号区")[0] | {"kind": kind, "digits": digits}
            before = t.get("number") or {}
            if kind == "bubble" and any(number[k] != before.get(k) for k in "page x y w h".split()):    # 新画的框，位数自动数
                number["digits"] = omr.digits(imaging.page_image(str(e.dir / "template" / t["pages"][number["page"]]["file"])), number) or digits
        return {"rev": e.put("template", t | {"regions": regions, "masks": boxes(body.masks, n, "姓名区"), "total": total, "number": number}, body.rev), "number": number}

    @app.post("/api/exams/{eid}/template/draft")
    def draft_regions(eid: str):
        """让一阅的 AI 在空白答题卡上找每道题的位置，只返回建议。"""
        e = Exam(eid)
        t, rubric = e.get("template"), e.get("rubric")
        if not t["pages"] or not rubric["questions"]:
            raise ValueError("先填好评分标准，再放空白答题卡")
        pages = []
        for p in t["pages"]:
            with Image.open(e.dir / "template" / p["file"]) as img:
                pages.append(img.convert("RGB"))
        who = providers.profile(providers.load_settings()["readers"]["A"])
        if who["kind"] == "plugin":
            raise ValueError("一阅用的是插件，不能帮忙圈题。请自己圈，或给一阅换一个 AI")
        return drafting.draft_regions(who, rubric, pages)

    @app.get("/api/exams/{eid}/template/{n}.jpg")
    def template_image(eid: str, n: int, w: int | None = None):
        e = Exam(eid)
        pages = e.get("template")["pages"]
        if not 0 <= n < len(pages):
            raise NotFound("没有这一页")
        path = e.dir / "template" / pages[n]["file"]
        return jpeg(imaging.shrink(imaging.page_image(path), max(80, min(w, 3000)))) if w else FileResponse(path, media_type="image/jpeg")

    # ---------- 名单与扫描件 ----------
    @app.post("/api/roster/parse")
    async def roster_parse(file: UploadFile = File(...)):
        return {"students": parse_roster(file.filename or "", await file.read())}

    @app.put("/api/exams/{eid}/students")
    def put_students(eid: str, body: Roster):
        e = Exam(eid)
        e.set_students(body.students)
        return {"students": e.students()}

    @app.post("/api/exams/{eid}/scans")
    def scans(eid: str, files: list[UploadFile] = File(...), order: Literal["sequential", "stacked", "stacked-reverse"] = Form("sequential")):
        """导入扫描件。order：sequential 一份接一份；stacked 先全部正面再全部反面；stacked-reverse 反面是倒序。"""
        e = Exam(eid)
        idle(eid)
        pages = e.get("template")["pages"]
        if not pages:
            raise ValueError("请先上传答题卡模板")
        if order != "sequential" and len(pages) != 2:
            raise ValueError("只有两页的答题卡才用得上正反面分开扫描")
        folder = e.dir / "originals" / uuid.uuid4().hex[:8]
        folder.mkdir(parents=True)
        saved = []
        for i, f in enumerate(files):
            target = folder / f"{i:03d}_{safe_name(Path(f.filename or 'scan').name)}"
            with target.open("wb") as out:
                shutil.copyfileobj(f.file, out)
            saved.append((f.filename or "scan", target))

        def work(job):
            n = len(pages)
            raw = []
            job.update(phase="读取页面")
            for name, path in saved:
                for img, _ in imaging.pages_of(name, path.read_bytes()):
                    if job.stop.is_set():
                        return None
                    tmp = folder / f"raw{len(raw):04d}.jpg"
                    imaging.save_jpg(img, tmp, 92)
                    raw.append(tmp)
                    job.update(total=len(raw))
            if not raw or len(raw) % n:
                raise ValueError(f"一共 {len(raw)} 页，不能按每份 {n} 页分完。请检查有没有漏扫或多扫，没有导入任何试卷")
            half = len(raw) // 2
            if order == "sequential":
                groups = [raw[i:i + n] for i in range(0, len(raw), n)]
            else:
                back = raw[half:][::-1] if order == "stacked-reverse" else raw[half:]
                groups = [list(x) for x in zip(raw[:half], back)]
            job.update(phase="摆正并对齐")

            def one(task):
                if job.stop.is_set():
                    return None
                done = imaging.place(e, pages[task[0]]["file"], task[1])
                job.tick()
                return done
            with ThreadPoolExecutor(imaging.workers()) as pool:
                flat = list(pool.map(one, [(i, path) for group in groups for i, path in enumerate(group)]))
            if job.stop.is_set():
                return None
            ready = [flat[i:i + n] for i in range(0, len(flat), n)]
            ids = e.add_papers(ready)
            return {"papers": len(ids), "check": sum(any(not g["ok"] for g in p) for p in ready)}
        return queue.start(eid, "scan", "导入扫描件", work)

    @app.post("/api/exams/{eid}/papers/{pid}/swap")
    def swap(eid: str, pid: str):
        """正反面扫反了：两页对调并重新对齐。"""
        e = Exam(eid)
        idle(eid)
        paper, pages = e.paper(pid), e.get("template")["pages"]
        if len(paper["pages"]) != 2:
            raise ValueError("只有两页的试卷能对调")
        raws = [e.dir / g["raw"] for g in paper["pages"]][::-1]
        e.update_pages(pid, [imaging.place(e, pages[i]["file"], raws[i]) for i in range(2)])
        return e.paper(pid)

    @app.post("/api/exams/{eid}/papers/{pid}/checked")
    def checked(eid: str, pid: str):
        """老师看过对齐效果，确认可用。"""
        e = Exam(eid)
        e.update_pages(pid, [g | {"checked": True} for g in e.paper(pid)["pages"]])
        return e.paper(pid)

    @app.delete("/api/exams/{eid}/papers/{pid}")
    def delete_paper(eid: str, pid: str):
        e = Exam(eid)
        idle(eid)
        e.paper(pid)
        e.delete_paper(pid)
        return {"ok": True}

    @app.post("/api/exams/{eid}/assign")
    def assign(eid: str, body: Assign):
        e = Exam(eid)
        e.assign(body.mapping)
        plugins.emit("papers.assigned", e, mapping=body.mapping)
        return {"ok": True}

    @app.post("/api/exams/{eid}/identify")
    def start_identify(eid: str, body: IdentifyIn):
        """识别试卷是谁的，结果放在后台任务的 result 里，只是建议；确认后用 assign 提交。"""
        e = Exam(eid)
        return queue.start(eid, "identify", "识别学生", identify.run(e, body.method, body.profile_id, body.everyone))

    @app.get("/api/exams/{eid}/identifiers")
    def identifiers(eid: str):
        return identify.options(Exam(eid))

    def jpeg(img, quality=86):
        return Response(imaging.to_jpg(img, quality), media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000, immutable"})

    @app.get("/api/exams/{eid}/papers/{pid}/page/{n}.jpg")
    def page(eid: str, pid: str, n: int, w: int | None = None):
        e = Exam(eid)
        pages = e.paper(pid)["pages"]
        if not 0 <= n < len(pages):
            raise NotFound("没有这一页")
        img = imaging.page_image(e.dir / "pages" / pages[n]["file"])
        return jpeg(imaging.shrink(img, max(80, min(w, 3000))) if w else img)

    @app.get("/api/exams/{eid}/papers/{pid}/crop.jpg")
    def crop(eid: str, pid: str, q: str, near: bool = False, name: bool = False, w: int | None = None):
        """题块图。near 多带一圈周围内容；name=true 时返回姓名区。"""
        e = Exam(eid)
        t, paper = e.get("template"), e.paper(pid)
        area = t["masks"] if name else t["regions"].get(q)
        if not area:
            raise NotFound("还没有画框")
        img = imaging.crop([e.dir / "pages" / g["file"] for g in paper["pages"]], area[:1] if name else area, pad=0.05 if near else 0.006)
        return jpeg(imaging.shrink(img, max(80, min(w, 3000))) if w else img)

    @app.get("/api/exams/{eid}/papers/{pid}/area.jpg")
    def area(eid: str, pid: str, page: int, x: float, y: float, w: float, h: float):
        """整页上任意一块，用来放大看某一处笔迹。坐标 0–1。"""
        e = Exam(eid)
        pages = e.paper(pid)["pages"]
        box = boxes([{"page": page, "x": x, "y": y, "w": w, "h": h}], len(pages), "范围")[0]
        return jpeg(imaging.shrink(imaging.crop([e.dir / "pages" / g["file"] for g in pages], [box], pad=0), 700))

    # ---------- AI 判读 ----------
    @app.post("/api/exams/{eid}/runs/plan")
    def plan(eid: str, body: RunIn):
        st = merge.state(Exam(eid))
        only = [p["id"] for p in st["papers"]][:body.sample] if body.sample else None
        missing = [q["id"] for q in st["rubric"]["questions"] if not st["template"]["regions"].get(q["id"])]
        filled = grading.bubbles(Exam(eid), st)
        team = grading.panel(providers.load_settings())
        return {"calls": {r: len(grading.plan(st, r, body.questions, only, body.force, without=filled)) if r != "C" or team else 0 for r in body.readers},
                "no_region": missing, "third": bool(team),
                "bubbles": sum(len(cells) for _, cells in filled.values()), "only_bubbles": all(q["id"] in filled for q in st["rubric"]["questions"]),
                "unread": sum(len(todo) for _, q, todo in grading.plan(st, "A", body.questions, only, body.force) if q["id"] in filled)}

    @app.get("/api/exams/{eid}/quality")
    def how_good(eid: str):
        """每道题 AI 判得靠不靠谱：两遍谈不拢几处、老师改了几处、要不要老师接手。"""
        return {"questions": quality.by_question(merge.state(Exam(eid)))}

    @app.get("/api/exams/{eid}/bubbles")
    def bubbles(eid: str):
        """答题卡上认出来的填涂格，给页面核对题号用。"""
        e = Exam(eid)
        return {"bubbles": {q: {"page": page, "cells": cells} for q, (page, cells) in grading.bubbles(e, merge.state(e)).items()}}

    @app.get("/api/exams/{eid}/progress")
    def progress(eid: str):
        """每份试卷一串字符，每个评分点一位：u 还没判，a AI 定了，w 等老师定，t 老师定过。"""
        st = merge.state(Exam(eid))
        points = [p["id"] for _, p in rb.iter_points(st["rubric"])]

        def code(c):
            return "t" if c["source"] == "teacher" else "u" if c["source"] in ("missing", "stale") else "w" if c["score"] is None else "a"
        return {p["id"]: "".join(code(st["cells"][f"{p['id']}/{i}"]) for i in points) for p in st["papers"]}

    @app.post("/api/exams/{eid}/runs")
    def run(eid: str, body: RunIn):
        """启动后台判读。已有有效判读和教师已定的评分点自动跳过，中断后再点一次就是续跑。"""
        e = Exam(eid)
        st = merge.state(e)
        if not st["papers"] or not st["rubric"]["questions"]:
            raise ValueError("先准备好评分标准和试卷")
        missing = [q["id"] for q in st["rubric"]["questions"] if not st["template"]["regions"].get(q["id"]) and (not body.questions or q["id"] in body.questions)]
        if missing:
            raise ValueError("这些题还没在答题卡上画框：" + "、".join(missing))
        only = [p["id"] for p in st["papers"]][:body.sample] if body.sample else None
        use_demo = demo.is_demo(e) and not any(providers.load_settings()["readers"].values())
        work = grading.run(e, body.readers, body.questions, only, body.force, demo.judge if use_demo else reading.judge)
        return queue.start(eid, "grade", "AI 阅卷", work)

    @app.get("/api/exams/{eid}/tasks.zip")
    def tasks(eid: str, reader: Literal["A", "B", "C"] = "A", q: str | None = None):
        """导出任务包，给没有接口的外部 Agent 判。"""
        e = Exam(eid)
        return download(exchange.export(e, reader, [q] if q else None), f"{safe_name(e.get('info')['title'])}_{reader}_{i18n.tr(i18n.of(e.get('info')), '任务包')}.zip", "application/zip")

    @app.post("/api/exams/{eid}/reads")
    async def import_reads(eid: str, request: Request, dry_run: bool = True):
        """导入外部判读。默认只预览，dry_run=false 才写入。"""
        e = Exam(eid)
        idle(eid)
        try:
            data = json.loads(await request.body())
        except (json.JSONDecodeError, UnicodeDecodeError) as exc:
            raise ValueError(f"不是有效的 JSON：{exc}") from None
        return exchange.import_reads(e, data, dry_run)

    # ---------- 教师给分 ----------
    @app.post("/api/exams/{eid}/decisions")
    def decide(eid: str, body: Decisions):
        """教师给分。整批要么全部保存，要么一处都不动；revision 对不上返回 409。"""
        e = Exam(eid)
        levels = {p["id"]: p["levels"] for _, p in rb.iter_points(e.get("rubric"))}
        saved = e.decide([i.model_dump() for i in body.items], levels)
        plugins.emit("decisions.saved", e, items=saved)
        return {"saved": saved}

    @app.post("/api/exams/{eid}/marks")
    def set_mark(eid: str, body: MarkIn):
        """老师重画批注圈的位置，只影响批注和套印，不影响分数。"""
        e = Exam(eid)
        t, paper = e.get("template"), e.paper(body.paper)
        if body.point not in {p["id"] for _, p in rb.iter_points(e.get("rubric"))}:
            raise NotFound("没有这个评分点")
        box = None
        if body.box:
            box = boxes([body.box], len(paper["pages"]), "批注")[0]
            files = [str(e.dir / "pages" / paper["pages"][box["page"]]["file"]), str(e.dir / "template" / t["pages"][box["page"]]["file"])]
            box |= {"ink": annotate.snap(annotate.handwriting(*files), box)["ink"], "key": paper["pages"][box["page"]]["key"]}
        e.set_mark(body.paper, body.point, box)
        return {"mark": merge.state(e)["cells"][f"{body.paper}/{body.point}"]["mark"]}

    @app.get("/api/exams/{eid}/papers/{pid}/marked/{n}.jpg")
    def marked(eid: str, pid: str, n: int, ticks: bool = False, overlay: bool = False):
        """带批注的整页预览。"""
        e = Exam(eid)
        pages = annotate.marked_pages(e, merge.state(e), e.paper(pid), overlay, ticks)
        if not 0 <= n < len(pages):
            raise NotFound("没有这一页")
        return Response(imaging.to_jpg(pages[n]), media_type="image/jpeg")

    @app.get("/api/exams/{eid}/history")
    def history(eid: str, paper: str, point: str):
        return Exam(eid).history(paper, point)

    # ---------- 成绩 ----------
    @app.get("/api/exams/{eid}/results")
    def results(eid: str):
        return report.results(merge.state(Exam(eid)))

    @app.post("/api/exams/{eid}/finalize")
    def finalize(eid: str):
        e = Exam(eid)
        idle(eid)
        st = merge.state(e)
        problems = merge.finalize_problems(st)
        if problems:
            raise HTTPException(409, "还不能定稿：" + "；".join(problems))
        digest = merge.score_digest(st)
        latest = e.snapshots()[:1]
        if latest and latest[0]["digest"] == digest:
            return {"version": latest[0]["version"]}
        version = e.add_snapshot(digest, {"rubric": st["rubric"], "results": report.results(st)})
        plugins.emit("exam.finalized", e, version=version)
        return {"version": version}

    @app.get("/api/exporters")
    def exporter_list():
        return [{k: x[k] for k in ("name", "title", "final", "owner")} for x in plugins.registry.all("exporter")]

    @app.get("/api/exams/{eid}/export/{kind}")
    def export(request: Request, eid: str, kind: str, papers: str = "", draft: bool = False, ticks: bool = False,
               dx: float = 0, dy: float = 0, dx2: float = 0, dy2: float = 0, inline: bool = False):
        """导出。inline=true 时在浏览器里预览 HTML。批注类遇到未定分的试卷会拒绝，除非 draft=true。dx/dy 为正面偏移毫米，dx2/dy2 为反面。"""
        e, x = Exam(eid), plugins.registry.get("exporter", kind)
        if not x:
            raise NotFound("没有这种导出")
        if max(map(abs, (dx, dy, dx2, dy2))) > 50:
            raise ValueError("偏移量最多 50 毫米")
        st = merge.state(e)
        lang = i18n.of(st)
        ids = {p for p in papers.split(",") if p}
        pending = [p["id"] for p in st["papers"] if (not ids or p["id"] in ids) and st["totals"][p["id"]]["pending"]]
        if x["final"] and pending and not draft:
            raise HTTPException(409, f"{len(pending)} 份试卷还有未定分：{'、'.join(pending[:8])}")
        digest = merge.score_digest(st)
        label = next((i18n.tr(lang, "定稿v{0}", s["version"]) for s in e.snapshots() if s["digest"] == digest), i18n.tr(lang, "草稿"))
        try:
            content = x["run"](api.Ctx(e, st, label=label, papers=ids, ticks=ticks, offsets=[[dx, dy], [dx2, dy2]], query=dict(request.query_params)))
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"「{x['title']}」导出失败：{type(exc).__name__}：{exc}") from exc
        content = content.encode("utf-8-sig") if isinstance(content, str) else content
        if inline and x["mime"].startswith("text/html"):  # 隔离预览：页面脚本碰不到 OpenGrade 的接口
            return Response(content, media_type=x["mime"], headers={"Content-Security-Policy": "default-src 'none'; img-src data:; style-src 'unsafe-inline'; "
                                                                    "script-src 'unsafe-inline'; frame-ancestors 'self'; sandbox allow-scripts"})
        return download(content, f"{safe_name(st['info']['title'])}_{label}_{i18n.tr(lang, x['title'])}.{kind.rsplit('.', 1)[-1]}", x["mime"])

    @app.post("/api/exams/{eid}/lesson")
    def write_lesson(eid: str, profile_id: str):
        """请 AI 写讲评语。只发汇总数据，不含姓名；写好存在考试里，导出讲评页时自动带上。"""
        return lesson.write(api.Ctx(Exam(eid)), providers.profile(profile_id))

    @app.get("/api/exams/{eid}/lesson")
    def lesson_material(eid: str):
        """写讲评要看的材料和要求，给外部 Agent 用。不含姓名。"""
        ctx = api.Ctx(Exam(eid))
        return {"guide": lesson.SYSTEM + i18n.ask_in(i18n.of(ctx.state)), "material": lesson.material(ctx), "notes": ctx.exam.get("lesson")}

    @app.put("/api/exams/{eid}/lesson")
    def put_lesson(eid: str, body: dict):
        """放回写好的讲评语，格式和 guide 里要求的一样。"""
        return {"points": lesson.save(api.Ctx(Exam(eid)), body)}

    app.mount("/", StaticFiles(directory=STATIC, html=True))
    return app
