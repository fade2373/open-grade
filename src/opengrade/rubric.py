"""评分标准：校验、规整、表格导入导出，以及选择题的本地判分。

结构：
{"instruction": "全卷统一说明",
 "questions": [{"id": "1", "title": "", "type": "fill", "stem": "", "review": "auto",
                "points": [{"id": "1", "label": "", "max": 2, "levels": [0, 1, 2],
                            "criterion": "判据", "answer": "参考答案"}]}]}
"""
import csv
import io
import json
import math
import re

from . import i18n

TYPES = {"choice": "选择", "fill": "填空", "open": "解答", "drawing": "作图"}
TYPE_BY_NAME = {v: k for k, v in TYPES.items()} | {"选择题": "choice", "填空题": "fill", "简答": "open",
                                                   "解答题": "open", "计算": "open", "作文": "open",
                                                   "作图题": "drawing", "判断": "fill"}
COLUMNS = ["题号", "题型", "评分点", "满分", "给分档", "参考答案", "判据", "必须教师过目"]
MAX_LEVELS = 201


class RubricError(ValueError):
    """带中文说明、可直接给老师看的错误。"""


def _num(value, where):
    try:
        n = float(value)
    except (TypeError, ValueError):
        raise RubricError(f"{where}应为数字，现在是「{value}」") from None
    if not math.isfinite(n):
        raise RubricError(f"{where}应为有限数字")
    return int(n) if n == int(n) else round(n, 4)


def _ident(value, where):
    text = str(value if value is not None else "").strip()
    if not re.fullmatch(r"[\w.\-()（）①-⑳]{1,40}", text):
        raise RubricError(f"{where}「{text}」不可用：只能含文字、数字、点、短横线和括号，最多 40 字")
    return text


def _levels(point, full, where):
    raw = point.get("levels")
    if raw:
        levels = sorted({_num(x, where + "给分档") for x in raw})
    else:
        step = _num(point.get("step") or 1, where + "步长")
        if step <= 0 or full / step > MAX_LEVELS - 1:
            raise RubricError(f"{where}步长不合适")
        levels = [_num(i * step, where) for i in range(int(full / step + 1e-9) + 1)]
        if levels[-1] != full:
            levels.append(full)
    if levels[0] != 0 or levels[-1] != full or len(levels) > MAX_LEVELS:
        raise RubricError(f"{where}给分档要从 0 开始、以满分 {full} 结束")
    return levels


def normalize(data):
    """返回规整后的评分标准；有问题就抛 RubricError。"""
    if not isinstance(data, dict) or not isinstance(data.get("questions"), list):
        raise RubricError("评分标准缺少 questions 列表")
    questions, qids, pids = [], set(), set()
    for raw in data["questions"]:
        qid = _ident(raw.get("id"), "题号")
        if qid in qids:
            raise RubricError(f"题号 {qid} 重复")
        qids.add(qid)
        kind = TYPE_BY_NAME.get(raw.get("type"), raw.get("type") or "open")
        if kind not in TYPES:
            raise RubricError(f"第 {qid} 题题型「{kind}」不认识，可用：{'、'.join(TYPES.values())}")
        review = raw.get("review") or ("always" if kind == "drawing" else "auto")
        if review not in ("auto", "always"):
            raise RubricError(f"第 {qid} 题 review 只能是 auto 或 always")
        points = []
        for p in raw.get("points") or []:
            pid = _ident(p.get("id"), f"第 {qid} 题评分点")
            where = f"评分点 {pid} "
            if pid in pids:
                raise RubricError(f"评分点 {pid} 重复，整张卷子里要唯一")
            pids.add(pid)
            full = _num(p.get("max"), where + "满分")
            if full <= 0:
                raise RubricError(f"{where}满分要大于 0")
            answer = str(p.get("answer") or "").strip()
            criterion = str(p.get("criterion") or "").strip()
            if kind == "choice":
                answer = "".join(sorted(set(re.findall(r"[A-Z]", answer.upper()))))
                if not answer:
                    raise RubricError(f"{where}是选择题，参考答案要填选项字母")
                levels = _levels(p if p.get("levels") else {"levels": [0, full]}, full, where)
                if len(levels) > 3:
                    raise RubricError(f"{where}选择题最多三档：0、漏选分、满分")
            else:
                if not answer and not criterion:
                    raise RubricError(f"{where}至少要写参考答案或判据")
                levels = _levels(p, full, where)
            points.append({"id": pid, "label": str(p.get("label") or "").strip(), "max": full,
                           "levels": levels, "criterion": criterion, "answer": answer})
        if not points:
            raise RubricError(f"第 {qid} 题还没有评分点")
        questions.append({"id": qid, "title": str(raw.get("title") or "").strip(), "type": kind,
                          "stem": str(raw.get("stem") or "").strip(), "review": review, "points": points})
    return {"instruction": str(data.get("instruction") or "").strip(), "questions": questions}


def stated_scores(raw, rubric):
    """材料上写的分和评分点加起来对不上的题：{题号: 材料上的分}。AI 起草时偶尔会漏看“每空 2 分”。"""
    out = {}
    for said, q in zip(raw["questions"], rubric["questions"], strict=True):
        full = said.get("full")
        if isinstance(full, (int, float)) and full > 0 and abs(full - sum(p["max"] for p in q["points"])) > 1e-6:
            out[q["id"]] = full
    return out


def group_choices(rubric, name):
    """AI 常把选择题一题一题分开写。连着的并成一组：答题卡上它们本来就是一格一格挨着的，只用画一个框、判一次。"""
    out, used = [], {q["id"] for q in rubric["questions"]}
    for q in rubric["questions"]:
        if q["type"] != "choice" or len(q["points"]) > 1:
            out.append(q)
            continue
        if not (out and out[-1].get("_group")):
            n = 1
            while (gid := name if n == 1 else f"{name}{n}") in used:
                n += 1
            used.add(gid)
            out.append({**q, "id": gid, "title": "", "stem": "", "points": [], "_group": True})
        p = q["points"][0]
        about = "\n".join(x for x in (q["title"] or q["stem"], p["criterion"]) if x)     # 题干和解析留着，讲评要用
        out[-1]["points"].append({**p, "id": q["id"], "label": "", "criterion": about})
        if q["review"] == "always":
            out[-1]["review"] = "always"
    for q in out:
        if q.pop("_group", None) and len(q["points"]) == 1:   # 只有孤零零一道，不用改名
            q["id"] = q["points"][0]["id"]
    return normalize({**rubric, "questions": out})


def point_name(question, point):
    """小问怎么称呼：有小问号用小问号；没有就用“(第几空)”，不把 17.2 这种内部编号给人看。"""
    if point["label"] or point["id"] == question["id"] or question["type"] == "choice":
        return point["label"] or point["id"]
    tail = point["id"].removeprefix(question["id"] + ".")
    return f"({tail})" if tail != point["id"] and tail.isdigit() else point["id"]


def total(rubric):
    return _num(sum(p["max"] for q in rubric["questions"] for p in q["points"]), "总分")


def iter_points(rubric):
    for q in rubric["questions"]:
        for p in q["points"]:
            yield q, p


def choice_letters(text):
    """从识读文本里取选项；出现选项以外的字母或两处作答时返回 None，交给人看。"""
    compact = re.sub(r"[\s,，、;；.。()（）\[\]【】]+", "", str(text).upper())
    if not compact:
        return ""
    if not re.fullmatch(r"[A-Z]+", compact) or len(set(compact)) != len(compact):
        return None
    return "".join(sorted(compact))


def score_choice(point, text):
    """选择题由程序按标准答案判分，模型只负责认字母。返回 (状态, 分数)。"""
    got = choice_letters(text)
    if got is None:
        return "unclear", None
    if got == "":
        return "blank", 0
    if got == point["answer"]:
        return "ok", point["max"]
    partial = point["levels"][1] if len(point["levels"]) == 3 else 0
    return "ok", partial if set(got) < set(point["answer"]) else 0


# ---------- 表格 ----------

def from_rows(rows, instruction=""):
    """每行一个评分点；题号留空表示沿用上一行的题。"""
    rows = [[("" if c is None else str(c)).strip() for c in row] for row in rows]
    rows = [r for r in rows if any(r)]
    alias = i18n.aliases(COLUMNS)
    if rows:
        rows[0] = [alias.get(c.lower(), c) for c in rows[0]]
    if not rows or "题号" not in rows[0] or "满分" not in rows[0]:
        raise RubricError("表格第一行要有表头，至少包含「题号」和「满分」。可以先下载模板。")
    head = {name: i for i, name in enumerate(rows[0])}
    questions, last = {}, None
    for n, row in enumerate(rows[1:], 2):
        def cell(name, row=row):
            i = head.get(name)
            return row[i] if i is not None and i < len(row) else ""
        qid = re.sub(r"\.0$", "", cell("题号")) or last
        if not qid:
            raise RubricError(f"第 {n} 行没有题号")
        last = qid
        q = questions.setdefault(qid, {"id": qid, "type": i18n.aliases(TYPES.values()).get(cell("题型").lower(), cell("题型")) or "解答", "points": []})
        if cell("必须教师过目") .lower() in {"1", "true", "√", *i18n.aliases(["是"])}:
            q["review"] = "always"
        levels = [x for x in re.split(r"[\s,，、/]+", cell("给分档")) if x]
        q["points"].append({"id": re.sub(r"\.0$", "", cell("评分点")), "max": cell("满分"), "levels": levels or None,
                            "answer": cell("参考答案"), "criterion": cell("判据")})
    for q in questions.values():
        for i, p in enumerate(q["points"], 1):
            p["id"] = p["id"] or (q["id"] if len(q["points"]) == 1 else f"{q['id']}.{i}")
    return normalize({"instruction": instruction, "questions": list(questions.values())})


def parse_file(name, content):
    suffix = name.rsplit(".", 1)[-1].lower()
    try:
        if suffix == "json":
            return normalize(json.loads(content.decode("utf-8-sig")))
        if suffix in ("csv", "tsv"):
            return from_rows(csv.reader(io.StringIO(decode(content)), delimiter="\t" if suffix == "tsv" else ","))
        if suffix == "xlsx":
            return from_rows(xlsx_rows(content))
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise RubricError(f"文件读不了：{exc}") from None
    raise RubricError("支持 .xlsx、.csv、.json 三种评分标准文件")


def decode(content):
    """Excel 在中文 Windows 上另存的 CSV 常是 GBK。"""
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("gb18030")


def xlsx_rows(content):
    import zipfile

    import openpyxl
    from openpyxl.utils.exceptions import InvalidFileException
    try:
        book = openpyxl.load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    except (InvalidFileException, zipfile.BadZipFile, KeyError, OSError):
        raise RubricError("这个 Excel 文件打不开，请另存为 .xlsx 后再试") from None
    return list(book.worksheets[0].iter_rows(values_only=True))


def to_rows(rubric, lang="zh"):
    rows = [[i18n.tr(lang, c) for c in COLUMNS]]
    for q, p in iter_points(rubric):
        rows.append([q["id"], i18n.tr(lang, TYPES[q["type"]]), p["id"], p["max"], "/".join(map(str, p["levels"])),
                     p["answer"], p["criterion"], i18n.tr(lang, "是") if q["review"] == "always" else ""])
    return rows


SAMPLE = {"instruction": "", "questions": [
    {"id": "1", "type": "choice", "points": [{"id": "1", "max": 3, "answer": "B"}]},
    {"id": "2", "type": "choice", "points": [{"id": "2", "max": 3, "levels": [0, 1, 3], "answer": "ACD"}]},
    {"id": "3", "type": "fill", "points": [{"id": "3.1", "max": 2, "levels": [0, 2], "answer": "凝固"},
                                           {"id": "3.2", "max": 2, "levels": [0, 2], "answer": "放热"}]},
    {"id": "4", "type": "open", "points": [
        {"id": "4.1", "max": 3, "answer": "", "criterion": "写出公式 1 分，代入 1 分，结果带单位 1 分"}]},
    {"id": "5", "type": "drawing", "points": [{"id": "5.1", "max": 2, "criterion": "光线过焦点 1 分，箭头正确 1 分"}]}]}

SAMPLE_EN = {"instruction": "", "questions": [
    {"id": "1", "type": "choice", "points": [{"id": "1", "max": 3, "answer": "B"}]},
    {"id": "2", "type": "choice", "points": [{"id": "2", "max": 3, "levels": [0, 1, 3], "answer": "ACD"}]},
    {"id": "3", "type": "fill", "points": [{"id": "3.1", "max": 2, "levels": [0, 2], "answer": "condensation"},
                                           {"id": "3.2", "max": 2, "levels": [0, 2], "answer": "releases"}]},
    {"id": "4", "type": "open", "points": [
        {"id": "4.1", "max": 3, "answer": "", "criterion": "Formula 1, substitution 1, result with unit 1"}]},
    {"id": "5", "type": "drawing", "points": [{"id": "5.1", "max": 2, "criterion": "Ray passes through the focus 1, arrow correct 1"}]}]}
