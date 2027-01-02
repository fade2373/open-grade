"""内置演示考试。题目、学生、笔迹全部合成；判读结果预先写好，不联网、不花钱。"""
import json
import uuid
from concurrent.futures import ThreadPoolExecutor
from importlib.resources import files

from . import grading, i18n, imaging, merge, reading
from . import rubric as rb
from .store import Exam

DATA = files("opengrade") / "demo_data"


def _folder(lang):
    """演示素材。没有这种语言的就用中文的。"""
    return DATA / lang if (DATA / lang / "demo.json").is_file() else DATA


def _data(lang="zh"):
    return json.loads((_folder(lang) / "demo.json").read_text("utf-8"))


def is_demo(exam):
    return bool(exam.get("info").get("demo"))


def create(lang="zh"):
    """建好模板、名单、试卷，并预置两阅结果；三阅和教师复核留给使用者体验。"""
    d, folder = _data(lang), _folder(lang)
    exam = Exam.create(d["title"], d["subject"], 2, lang=lang)
    exam.put("info", exam.get("info") | {"demo": True})
    exam.put("rubric", rb.normalize(d["rubric"]))
    pages = []
    for img, mm in imaging.pages_of("t.pdf", (folder / "template.pdf").read_bytes()):
        name = f"t{uuid.uuid4().hex[:10]}.jpg"
        imaging.save_jpg(img, exam.dir / "template" / name, 90)
        pages.append({"file": name, "w": img.width, "h": img.height, "mm": mm})
    exam.put("template", {"pages": pages, "regions": d["regions"], "masks": d["masks"], "total": d["total"], "number": d["number"]})
    exam.set_students(d["students"])
    raws = []
    for i, (img, _) in enumerate(imaging.pages_of("s.pdf", (folder / "scans.pdf").read_bytes())):
        raws.append(exam.dir / "originals" / f"demo{i:03d}.jpg")
        imaging.save_jpg(img, raws[-1])
    with ThreadPoolExecutor(imaging.workers()) as pool:
        done = list(pool.map(lambda x: imaging.place(exam, pages[x[0] % 2]["file"], x[1]), enumerate(raws)))
    ids = exam.add_papers([done[i:i + 2] for i in range(0, len(done), 2)])
    exam.assign({pid: s["id"] for pid, s in zip(ids, d["students"])})
    for reader in "AB":
        st = merge.state(exam)
        rows = []
        for task in grading.plan(st, reader):
            rows += reading.finish(exam, st, task[0], task[1], _rows(d, task, reader), reader=reader, model=i18n.tr(lang, "内置演示结果"), batch=f"{reader}-demo")
        exam.add_reads(rows)
    return exam


def _rows(d, task, reader):
    paper, question, points = task
    mine = d["reads"].get(paper["id"], {})
    return [reading.check_read(question, p, mine[p["id"]][reader]) for p in points if p["id"] in mine]


def judge(exam, st, profile, paper, question, points, reader, client=None, stop=None):
    """演示用判读：稍等一下再返回预置结果，让进度条走得像真的一样。"""
    if stop is not None:
        stop.wait(0.25)
    return _rows(_data(i18n.of(st)), (paper, question, points), reader), {"input": 0, "output": 0}
