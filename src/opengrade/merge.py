"""把两阅、三阅、教师决定合成每个评分点的当前状态。这里是全系统唯一的合分规则。

优先级：教师给分 > 两阅一致 > 三阅定的。其余一律待核，绝不把缺分当零分。
三阅自己说了不算：它是几家 AI 一致的意见，还得和前两遍中的一遍对得上，才定分。
"""
import hashlib
import json
import re

from . import rubric as rb

GRADED = ("ok", "blank")
STATUS = {"ok": "可判分", "blank": "确实空白", "unclear": "识别不清", "image": "图像或切题有问题", "dispute": "评分标准有争议"}
SOURCES = {"teacher": "教师已定", "held": "暂留", "agreed": "两阅一致", "single": "单阅建议", "arbitrated": "三阅定的",
           "conflict": "两阅分歧", "uneven": "同样的答案给了不同的分", "doubt": "AI 拿不准", "always": "须教师过目", "missing": "还没判", "stale": "标准或图像已变"}
PENDING = ("held", "conflict", "uneven", "doubt", "always", "missing", "stale")


def fingerprint(rubric, question, point, template, paper):
    """判读依据的指纹。标准、题框或图片任何一项变了，旧判读自动作废。"""
    boxes = template["regions"].get(question["id"], [])
    pages = [paper["pages"][b["page"]]["key"] if b["page"] < len(paper["pages"]) else None for b in boxes]
    basis = [rubric["instruction"], question["type"], question["stem"], point["max"], point["levels"],
             point["criterion"], point["answer"], boxes, pages]
    return hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:20]


def tidy(n):
    """数据库里的分数是浮点，整数分还原成整数，免得表格里出现 2.0。"""
    return int(n) if n is not None and n == int(n) else n if n is None else round(n, 4)


def usable(read):
    return read["status"] in GRADED and read["score"] is not None and not read["doubt"]


def _agree(a, b, choice):
    """两个意见算不算一致。选择题还要认成同一个字母：一个看成 D、一个看成 B，虽然都是 0 分，说明至少有一个认错了。"""
    return usable(a) and usable(b) and a["score"] == b["score"] and not (choice and rb.choice_letters(a["text"]) != rb.choice_letters(b["text"]))


def _from_reads(reads, fp, mode, choice=False):
    """返回 (来源, 建议分, 定没定)。"""
    fresh = {k: r for k, r in reads.items() if r["fingerprint"] == fp}
    wanted, c = ["A"] if mode == 1 else ["A", "B"], fresh.get("C")
    have = [fresh[k] for k in wanted if k in fresh]
    if len(have) < len(wanted):
        return ("stale" if reads and not have else "missing"), None, False
    if mode == 1 and usable(have[0]):
        return "single", have[0]["score"], True
    if mode == 2 and _agree(*have, choice):
        return "agreed", have[0]["score"], True
    if c and usable(c):
        settled = any(r["score"] == c["score"] and (not choice or rb.choice_letters(r["text"]) == rb.choice_letters(c["text"])) for r in have)
        return ("arbitrated" if settled else "conflict"), c["score"], settled
    return ("conflict" if all(usable(r) for r in have) else "doubt"), None, False


def cell(question, point, reads, decision, fp, mode):
    source, suggest, settled = _from_reads(reads, fp, mode, question["type"] == "choice")
    out = {"source": source, "score": suggest if settled else None, "suggest": suggest, "revision": decision["revision"] if decision else 0}
    if decision and decision["action"] == "score":
        if decision["score"] in point["levels"]:
            return out | {"source": "teacher", "score": decision["score"]}
        return out | {"source": "stale", "score": None}
    if decision and decision["action"] == "hold":
        return out | {"source": "held", "score": None}
    if question["review"] == "always" and suggest is not None:
        return out | {"source": "always", "score": None}
    return out


def even_out(cells):
    """同一个空写得一字不差，分数就该一样。不一样时，AI 定的都退回给老师；老师给过分的，拿老师的分当建议。"""
    groups = {}
    for c in cells:
        texts = {re.sub(r"[\s，,。.;；、]+", "", r["text"]).lower() for k, r in c["reads"].items() if r["fresh"] and k in "AB"}
        words = texts.pop() if len(texts) == 1 else ""
        if words and c["score"] is not None:
            groups.setdefault(words, []).append(c)
    for same in groups.values():
        given = {c["score"] for c in same if c["source"] == "teacher"}
        if len({c["score"] for c in same}) < 2 or len(given) > 1:      # 老师自己就给了两种分，那是有意的
            continue
        for c in same:
            if c["source"] != "teacher" and c["score"] not in given:
                c.update(source="uneven", score=None, suggest=next(iter(given), None))


def mark_of(c, reads, fp, drawn, pages):
    """批注圈在哪里。老师画的优先，其次取与最终分相同的那一阅，并优先有笔迹的。"""
    if drawn and drawn["page"] < len(pages) and drawn["key"] == pages[drawn["page"]]["key"]:
        return drawn | {"by": "teacher"}
    spots = [(r["box"]["ink"], r["score"] == c["score"], k == "C", r["box"]) for k, r in reads.items() if r["fingerprint"] == fp and r["box"]]
    return max(spots, key=lambda s: s[:3])[3] | {"by": "ai"} if spots else None


def total_of(rubric, pid, cells):
    """一份试卷的得分区间：low 是已定的分，high 是没定的都按满分算。"""
    t = {"low": 0, "high": 0, "pending": 0, "questions": {}}
    for q, p in rb.iter_points(rubric):
        score = cells[f"{pid}/{p['id']}"]["score"]
        for bucket in (t, t["questions"].setdefault(q["id"], {"low": 0, "high": 0, "pending": 0})):
            bucket["low"] = tidy(bucket["low"] + (score or 0))
            bucket["high"] = tidy(bucket["high"] + (p["max"] if score is None else score))
            bucket["pending"] += score is None
    return t


def state(exam):
    """整场考试的当前状态，复核、统计、导出都从这里取数。"""
    rubric, template, info = exam.get("rubric"), exam.get("template"), exam.get("info")
    reads, decisions, papers, drawn = exam.latest_reads(), exam.latest_decisions(), exam.papers(), exam.latest_marks()
    cells = {}
    for q, p in rb.iter_points(rubric):
        row = []
        for paper in papers:
            key, fp = (paper["id"], p["id"]), fingerprint(rubric, q, p, template, paper)
            mine = {r: reads[key + (r,)] for r in "ABC" if key + (r,) in reads}
            c = cell(q, p, mine, decisions.get(key), fp, info["reads"])
            c |= {"score": tidy(c["score"]), "suggest": tidy(c["suggest"]), "fingerprint": fp}
            c["reads"] = {k: {f: r[f] for f in ("status", "text", "reason", "doubt", "model")} | {"score": tidy(r["score"]), "fresh": r["fingerprint"] == fp}
                          for k, r in mine.items()}
            cells[f"{key[0]}/{key[1]}"] = c
            row.append((c, mine, fp, key, paper))
        if q["type"] in ("fill", "open"):
            even_out([c for c, *_ in row])
        for c, mine, fp, key, paper in row:
            c["mark"] = mark_of(c, mine, fp, drawn.get(key), paper["pages"])
    totals = {paper["id"]: total_of(rubric, paper["id"], cells) for paper in papers}
    return {"info": info, "rubric": rubric, "template": template, "papers": papers, "students": exam.students(),
            "cells": cells, "totals": totals}


def score_digest(st):
    basis = [st["rubric"], {k: c["score"] for k, c in st["cells"].items()}, {p["id"]: p["student_id"] for p in st["papers"]}]
    return hashlib.sha256(json.dumps(basis, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def finalize_problems(st):
    """定稿前检查，返回还没解决的问题；空列表才允许定稿。"""
    problems = []
    if not st["papers"]:
        return ["还没有试卷"]
    if not st["rubric"]["questions"]:
        return ["还没有评分标准"]
    pending = sum(c["score"] is None for c in st["cells"].values())
    if pending:
        problems.append(f"还有 {pending} 处没有定分")
    nobody = [p["id"] for p in st["papers"] if not p["student_id"]]
    if nobody:
        problems.append(f"{len(nobody)} 份试卷还没对上学生：{'、'.join(nobody[:6])}{'…' if len(nobody) > 6 else ''}")
    bad = [p["id"] for p in st["papers"] if any(not g["ok"] and not g.get("checked") for g in p["pages"])]
    if bad:
        problems.append(f"{len(bad)} 份试卷的页面没对准，需要看一眼：{'、'.join(bad[:6])}{'…' if len(bad) > 6 else ''}")
    return problems
