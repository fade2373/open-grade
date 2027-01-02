"""判一份试卷的一道题：切图、提问、把模型的回答校验成一条条判读。"""
import json
import re
from concurrent.futures import ThreadPoolExecutor

from . import annotate, api, i18n, imaging, merge, plugins, providers
from . import rubric as rb
from .prompts import CLOSEUP, COPY, INK, MARK, SYSTEM, WORDS, copy_prompt, mark_prompt, question_prompt

MAX_IMAGE_SIDE = 2000
LONG = 120   # 抄下来比这更长的解答，判分时再带上原图，免得丢了排版和图


class BadAnswer(ValueError):
    pass


# ---------- 校验模型的回答 ----------

def spot_of(raw):
    """规整位置为 0–1 的 [左, 上, 右, 下]。位置只影响批注画在哪，写得不对就当没有，不影响判分。"""
    try:
        x0, y0, x1, y1 = (float(v) for v in raw)
    except (TypeError, ValueError):
        return None
    if max(x0, y0, x1, y1) > 1:
        x0, y0, x1, y1 = (v / 1000 for v in (x0, y0, x1, y1))
    ok = 0 <= x0 < x1 <= 1.02 and 0 <= y0 < y1 <= 1.02
    return [x0, y0, min(1, x1), min(1, y1)] if ok else None

def check_read(question, point, raw):
    """校验一条判读并规整；AI 返回和外部导入都走这里。"""
    pid = point["id"]
    if not isinstance(raw, dict):
        raise BadAnswer(f"{pid} 应为对象")
    status = raw.get("status")
    if status not in merge.STATUS:
        raise BadAnswer(f"{pid} 的 status 只能是 {'、'.join(merge.STATUS)}")
    out = {"point": pid, "status": status, "score": None, "box": spot_of(raw.get("box"))}
    for key in ("text", "reason", "doubt"):
        value = raw.get(key)
        out[key] = ("" if value is None else str(value)).strip()[:2000]
    if question["type"] == "choice" and status in ("ok", "blank"):
        out["status"], out["score"] = rb.score_choice(point, out["text"] if status == "ok" else "")
        if out["score"] is None:
            out["doubt"] = out["doubt"] or "选项读不成标准字母"
        return out
    if status == "blank":
        if out["text"]:
            raise BadAnswer(f"{pid} 标了空白却有识读内容")
        out["score"] = 0
    elif status == "ok":
        score = raw.get("score")
        if isinstance(score, str) and re.fullmatch(r"\s*\d+(\.\d+)?\s*", score):
            score = float(score)
        if isinstance(score, bool) or score not in point["levels"]:
            raise BadAnswer(f"{pid} 的分数 {score} 不在给分档 {point['levels']} 里")
        out["score"] = point["levels"][point["levels"].index(score)]
        if not out["reason"]:
            raise BadAnswer(f"{pid} 缺少给分理由")
        out["doubt"] = out["doubt"] or mismatch(point, out)
    elif not out["doubt"]:
        out["doubt"] = out["reason"] or merge.STATUS[status]
    return out


def same(text, answer):
    """不计空格和标点，和参考答案一字不差。"""
    a, b = (re.sub(r"[\s。，,;；、（）()]+", "", s).lower() for s in (text, answer))
    return bool(a) and a == b


def mismatch(point, read):
    """分数和识读、理由自相矛盾的，不能悄悄放过，交给三阅或老师。"""
    if read["score"] < point["levels"][-1] and same(read["text"], point["answer"]):
        return "写的和答案一样，却没给满分"
    if read["score"] > 0 and re.search(r"(不得分|不给分|得\s*0\s*分)[。.！!]?$", read["reason"]):
        return "理由说不得分，却给了分"
    return ""


def parse_json(text):
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise BadAnswer("没有返回 JSON")
    try:
        return json.loads(text[start:end + 1])
    except json.JSONDecodeError as exc:
        raise BadAnswer(f"JSON 语法错误：{exc.msg}") from None


def parse_answer(question, points, text):
    data = parse_json(text)
    return check_rows(question, points, data.get("points") if isinstance(data, dict) else None)


def rows_of(text, ids):
    """取出 points 列表并按编号排好；少一个、多一个都不收。"""
    data = parse_json(text)
    rows = data.get("points") if isinstance(data, dict) else None
    by_id = {str(r.get("id")): r for r in rows or [] if isinstance(r, dict)}
    if not isinstance(rows, list) or len(by_id) != len(rows) or set(by_id) != set(ids):
        raise BadAnswer(f"points 要正好是 {list(ids)}，实际返回 {list(by_id)}")
    return [by_id[i] for i in ids]


def parse_copy(points, text):
    out = []
    for row in rows_of(text, [p["id"] for p in points]):
        words = str(row.get("text") or "").strip()
        status = row.get("status")
        if status not in ("ok", "blank", "unclear", "image"):
            raise BadAnswer(f"{row['id']} 的 status 只能是 ok、blank、unclear、image")
        status = "blank" if status == "ok" and not words else status
        out.append({"id": str(row["id"]), "status": status, "text": "" if status == "blank" else words, "score": None,
                    "reason": "", "doubt": str(row.get("doubt") or "").strip(), "box": row.get("box")})
    return out


def parse_marks(question, todo, text):
    """只取判分的部分；识读以照抄那一步为准，不许它改。"""
    out = []
    for (p, copied), row in zip(todo, rows_of(text, [p["id"] for p, _ in todo]), strict=True):
        status = row.get("status") if row.get("status") in ("ok", "dispute") else "ok"
        doubt = "；".join(d for d in (copied["doubt"], str(row.get("doubt") or "").strip()) if d)
        mark = {"status": status, "score": row.get("score"), "reason": str(row.get("reason") or "").strip(), "doubt": doubt}
        check_read(question, p, copied | mark)     # 分数不在档里、没写理由，当场让它重来
        out.append(mark)
    return out


def check_rows(question, points, rows):
    """模型和插件判读器的结果都从这里过，格式和分档一样严。"""
    if not isinstance(rows, list):
        raise BadAnswer("缺少 points 列表")
    by_id = {str(r.get("id")): r for r in rows if isinstance(r, dict)}
    if len(by_id) != len(rows) or set(by_id) != {p["id"] for p in points}:
        raise BadAnswer(f"评分点要正好是 {[p['id'] for p in points]}，实际返回 {list(by_id)}")
    return [check_read(question, p, by_id[p["id"]]) for p in points]


# ---------- 判一题 ----------

def question_image(exam, template, paper, question, ink=False):
    """一道题的作答图，姓名区已涂掉。ink=True 时把学生的笔迹标成红色，印刷的变灰。"""
    boxes = template["regions"].get(question["id"])
    if not boxes:
        raise imaging.ImageError(f"第 {question['id']} 题还没有在答题卡上画框")
    paths = [exam.dir / "pages" / g["file"] for g in paper["pages"]]
    hide = imaging.private_areas(template)
    return annotate.inked(exam, template, paper, boxes, hide) if ink else imaging.crop(paths, boxes, hide)


def closeup(exam, template, paper, question, pid):
    """把一个空单独放大。卡上数不出这个空在哪时，还是用整道题的图。"""
    place = annotate.slot(exam, template, question, pid)
    if not place:
        return question_image(exam, template, paper, question, ink=question["type"] == "drawing")
    box = {"page": place["page"], "x": max(0, place["x"] - .012), "y": max(0, place["y"] - .006), "w": place["w"] + .03, "h": place["h"] + .009}
    img = imaging.crop([exam.dir / "pages" / g["file"] for g in paper["pages"]], [box], imaging.private_areas(template), pad=0)
    scale = max(1, 260 / img.height)
    return img.resize((round(img.width * scale), round(img.height * scale)))


class Asker:
    """对着一个模型提问。格式不合格就带着原因再问一次，顺便记用量。"""

    def __init__(self, profile, lang, client=None, stop=None):
        self.profile, self.lang, self.client, self.stop = profile, lang, client, stop
        self.used = {"input": 0, "output": 0}

    def ask(self, system, prompt, images, check):
        error = None
        for _ in range(2):
            again = f"\n\n你上一次的返回不合格：{error}。请严格按格式重新返回。" if error else ""
            text, usage = providers.chat(self.profile, system + self.lang, prompt + again, images, client=self.client, stop=self.stop)
            self.used = {k: self.used[k] + usage[k] for k in self.used}
            try:
                return check(text)
            except BadAnswer as exc:
                error = exc
        raise BadAnswer(f"模型两次返回都不合格：{error}")


def look_open(asker, rubric, question, points, img):
    """看着标准直接判。选择题不给答案，只认字母。"""
    prompt = question_prompt(rubric, question, points) + (INK if question["type"] == "drawing" else "")
    return asker.ask(SYSTEM, prompt, [img], lambda text: parse_answer(question, points, text))


def look_blind(asker, rubric, question, points, img, words, note=""):
    """先盲抄，再拿抄下来的字对答案。"""
    copied = asker.ask(COPY, copy_prompt(question, points, words) + note, [img], lambda text: parse_copy(points, text))
    todo = []
    for p, row in zip(points, copied, strict=True):
        if row["status"] == "ok":
            if same(row["text"], p["answer"]):
                row |= {"score": p["levels"][-1], "reason": "和答案一样"}
            else:
                todo.append((p, row))
    if todo:
        images = [img] if max(len(row["text"]) for _, row in todo) > LONG else []
        marks = asker.ask(MARK, mark_prompt(rubric, question, todo), images, lambda text: parse_marks(question, todo, text))
        for (_, row), mark in zip(todo, marks, strict=True):
            row |= mark
    return check_rows(question, points, copied)


def judge(exam, st, profile, paper, question, points, reader, client=None, stop=None):
    """判一份试卷的一道题。返回 (判读列表, 用量)。

    一阅看着标准判，二阅先盲抄再判（见 prompts.py 里的说明）。profile 是 panel 时走三阅。
    """
    if profile["kind"] == "panel":
        return third(exam, st, profile["members"], paper, question, points, client, stop)
    if profile["kind"] == "plugin":
        shot = question_image(exam, st["template"], paper, question)
        rows = plugins.registry.get("judge", profile["plugin"])["run"](api.Ctx(exam, st, reader=reader), paper, question, points, shot)
        return check_rows(question, points, rows), {"input": 0, "output": 0}
    img = imaging.to_jpg(imaging.shrink(question_image(exam, st["template"], paper, question, ink=question["type"] == "drawing"), MAX_IMAGE_SIDE))
    asker = Asker(profile, i18n.ask_in(i18n.of(st)), client, stop)
    if question["type"] in ("fill", "open") and (reader == "B" or st["info"]["reads"] == 1):
        return look_blind(asker, st["rubric"], question, points, img, exam.cache("words")), asker.used
    return look_open(asker, st["rubric"], question, points, img), asker.used


def third(exam, st, members, paper, question, points, clients=None, stop=None):
    """三阅：前两遍谈不拢的，把那一个空单独放大，几家各看一眼，都说一样才算。

    每家都不知道前两遍怎么判、也不知道哪个是答案。要和前两遍中的一遍也对得上才定分，那是 merge.py 的事。
    """
    askers = [Asker(m, i18n.ask_in(i18n.of(st)), c, stop) for m, c in zip(members, clients or [None] * len(members), strict=True)]
    words, rows = exam.cache("words"), []
    for p in points:
        img = imaging.to_jpg(imaging.shrink(closeup(exam, st["template"], paper, question, p["id"]), MAX_IMAGE_SIDE), 92)
        alone = bool(annotate.slot(exam, st["template"], question, p["id"]))
        looks = [look_blind(a, st["rubric"], question, [p], img, words, CLOSEUP if alone else "") if question["type"] in ("fill", "open")
                 else look_open(a, st["rubric"], question, [p], img) for a in askers]
        rows.append(together([x[0] for x in looks], question["type"] == "choice") | {"box": None if alone else looks[0][0]["box"]})
    return rows, {k: sum(a.used[k] for a in askers) for k in ("input", "output")}


def together(looks, letters=False):
    """几家都有把握、而且给的分一样，才算一个意见；否则写明各自看到什么，留给老师。"""
    sure = [r for r in looks if merge.usable(r)]
    if len(sure) == len(looks) and len({r["score"] for r in sure}) == 1 and (not letters or len({rb.choice_letters(r["text"]) for r in sure}) == 1):
        return sure[0]
    seen = " / ".join(dict.fromkeys(r["text"] or merge.STATUS[r["status"]] for r in looks))
    return looks[0] | {"status": "unclear" if not sure else "dispute", "score": None, "text": seen[:2000], "doubt": f"放大后几家看法仍不一样：{seen}"[:2000]}


def finish(exam, st, paper, question, rows, **info):
    """把校验过的判读补上笔迹位置、指纹和来源，变成可以入库的行。"""
    out = []
    for r in rows:
        box = annotate.locate(exam, st["template"], paper, question, r["box"], r["point"])
        if box and r["status"] == "blank":
            box["ink"] = False      # 没写的空不画圈；旁边可能有上一空写出格的字
        out.append(r | info | {"paper": paper["id"], "box": box, "fingerprint": st["cells"][f"{paper['id']}/{r['point']}"]["fingerprint"]})
    return out


# ---------- 候选词 ----------

def prepare_words(exam, st, profile, client=None, stop=None):
    """给填空的每个答案备好“学生可能写的词”，一场考试只问一次，答案改了才补。没备成也不影响判卷。返回用量。"""
    known, used = exam.cache("words"), {"input": 0, "output": 0}
    short = lambda p: 0 < len(p["answer"]) <= 20 and p["answer"] not in known  # noqa: E731
    asks = [(q, [p for p in q["points"] if short(p)]) for q in st["rubric"]["questions"] if q["type"] in ("fill", "open")]

    def one(ask):
        q, points = ask
        prompt = json.dumps({"题目": q["stem"], "空": [{"id": p["id"], "答案": p["answer"]} for p in points]}, ensure_ascii=False)
        try:
            text, usage = providers.chat(profile, WORDS, prompt, [], client=client, stop=stop, retries=1)
            rows = {str(r["id"]): [str(w).strip() for w in r["words"]][:8] for r in parse_json(text)["points"]}
        except (providers.ProviderError, BadAnswer, KeyError, TypeError, AttributeError):
            return {}, {"input": 0, "output": 0}
        return {p["answer"]: rows[p["id"]] for p in points if any(same(w, p["answer"]) for w in rows.get(p["id"], []))}, usage

    with ThreadPoolExecutor(6) as pool:
        for found, usage in pool.map(one, [a for a in asks if a[1]]):
            known |= found
            used = {k: used[k] + usage[k] for k in used}
    exam.save_cache("words", known)
    return used
