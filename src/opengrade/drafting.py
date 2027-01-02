"""让 AI 先起个草稿，老师过一遍：整理评分标准、在空白答题卡上圈题。"""
from . import i18n, imaging, layout, omr, providers
from . import rubric as rb
from .prompts import DRAFT, REGIONS
from .reading import BadAnswer, parse_json


def draft_rubric(profile, text, images, lang="zh"):
    """返回 (评分标准, 用量, 和材料对不上的分数)。标准是整场的地基、又只做一次，所以这一步让模型想透，不图快。"""
    ask = "【老师提供的材料】\n" + (text.strip() or "见图片")
    used = {"input": 0, "output": 0}
    best = None
    for _ in range(2):
        answer, usage = providers.chat(profile, DRAFT + i18n.ask_in(lang), ask, images, careful=True)
        used = {k: used[k] + usage[k] for k in used}
        try:
            raw = parse_json(answer)
            draft = rb.normalize(raw)
        except ValueError as exc:
            if best:
                break
            error, problem = exc, str(exc)
        else:
            stated = rb.stated_scores(raw, draft)
            if not best or len(stated) < len(best[1]):
                best = draft, stated
            if not stated:
                break
            problem = "；".join(f"第 {q} 题材料上写 {n} 分，你的评分点加起来不是" for q, n in stated.items())
        ask = f"{ask}\n\n你上一次整理的有问题：{problem}。请重新核对每个空和分值，完整地再输出一遍。"
    if not best:
        raise error
    return rb.group_choices(best[0], i18n.tr(lang, "选择题")), used, best[1]


def spread(boxes, sides, most=0.025):
    """把每个框往空白处撑开一点，最多撑到和邻框的正中间；左右没有别的题就撑到版心边缘。学生写出格时不会被切掉。

    sides 是 {页: (版心左边, 版心右边)}。
    """
    def over(a, b, at, size):
        return min(a[at] + a[size], b[at] + b[size]) - max(a[at], b[at]) > 0.005

    out = []
    for a in boxes:
        box = dict(a)
        for at, size, cross, span in (("x", "w", "y", "h"), ("y", "h", "x", "w")):
            near = [b for b in boxes if b is not a and b["page"] == a["page"] and over(a, b, cross, span)]
            start, end = a[at], a[at] + a[size]
            before = [start - b[at] - b[size] for b in near if b[at] + b[size] / 2 < start + a[size] / 2]
            after = [b[at] - end for b in near if b[at] + b[size] / 2 >= start + a[size] / 2]
            if at == "x":
                lo, hi = min(start, sides[a["page"]][0]) - 2 * most, max(end, sides[a["page"]][1]) + 2 * most
            else:
                lo, hi = start - most, end + most
            lo = max([0, lo, *(start - max(0, g) / 2 for g in before)])
            hi = min([1, hi, *(end + max(0, g) / 2 for g in after)])
            box |= {at: round(lo, 4), size: round(hi - lo, 4)}
        out.append(box)
    return out


def draft_regions(profile, rubric, pages):
    """pages 是空白答题卡各页的图像。返回 {"regions", "masks"}，只是建议，老师会再看。"""
    ids, asks = {"T0": "@mask"}, ["T0：写班级、姓名、考号的那几行"]
    if any(q["type"] == "choice" for q in rubric["questions"]):
        ids["T999"] = "@number"
        asks.append("T999：填涂考号（准考证号）的那一片格子，每列 0 到 9，把每一列、每一格都写上；没有就写空列表，手写的考号不算")
    for n, q in enumerate(rubric["questions"], 1):
        first, last = q["points"][0]["id"], q["points"][-1]["id"]
        ids[f"T{n}"] = q["id"]
        asks.append(f"T{n}：" + (f"选择题 {first} 到 {last}" if q["type"] == "choice" and first != last else
                                f"第 {q['id']} 题（{rb.TYPES[q['type']]}，{len(q['points'])} 处作答）"))
    marks = [layout.blocks(p) for p in pages]
    answer, usage = providers.chat(profile, REGIONS, "【要找的题】\n" + "\n".join(asks),
                                   [imaging.to_jpg(layout.tagged(p, m), 92) for p, m in zip(pages, marks, strict=True)])
    found, used = [], {}
    for r in parse_json(answer).get("regions") or []:
        qid, page = ids.get(str(r.get("id")).strip()), r.get("page")
        if not qid or page not in range(len(pages)):
            continue
        names = {str(m).strip() for m in r.get("marks") or []} & marks[page].keys()
        for name in names:
            used.setdefault((page, name), set()).add(qid)
        found.append((qid, page, names))
    def cell(page, names):
        """这道题独占的方格：它的内容都在里面，别的题都不在里面。"""
        inside = lambda a, b: b[0] - .01 <= a[0] and b[1] - .01 <= a[1] and a[2] <= b[2] + .01 and a[3] <= b[3] + .01  # noqa: E731
        for name, c in marks[page].items():
            if name.isalpha() and all(inside(marks[page][n], c) for n in names) and \
                    not any(p == page and not (ns <= names) and any(inside(marks[page][n], c) for n in ns) for _, p, ns in found):
                return {name}
        return names

    boxes = {}
    for qid, page, names in found:
        # 两道题都说是自己的那块，多半是把整个大方格也写上了，去掉它
        names = {n for n in names if len(used[page, n]) == 1} or names
        if names:
            names = cell(page, names)
            x0, y0, x1, y1 = (f(v) for f, v in zip((min, min, max, max), zip(*(marks[page][n] for n in names), strict=True), strict=True))
            boxes.setdefault(qid, []).append({"page": page, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0})
    if not boxes.keys() - {"@mask", "@number"}:
        raise BadAnswer("AI 没认出题目的位置，请自己圈")
    sides = {n: (min(b[0] for b in m.values()), max(b[2] for b in m.values())) for n, m in enumerate(marks) if m}
    grown = iter(spread([b for bs in boxes.values() for b in bs], sides))
    out = {q: [next(grown) for _ in bs] for q, bs in boxes.items()}
    return {"regions": {q: bs for q, bs in out.items() if q[0] != "@"}, "masks": out.get("@mask", []), "number": id_area(pages, boxes.get("@number")), "usage": usage}


def id_area(pages, found):
    """填涂考号区。AI 说的那一片里真能数出一列列 0 到 9 才算，位数也由程序数。"""
    for box in found or []:
        area = box | {"x": max(0, box["x"] - .008), "y": max(0, box["y"] - .005), "w": box["w"] + .016, "h": box["h"] + .01}
        n = omr.digits(pages[box["page"]], area)
        if n:
            return {k: round(v, 4) if k != "page" else v for k, v in area.items()} | {"kind": "bubble", "digits": n}
    return None
