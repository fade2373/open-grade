"""把两阅、仲裁、教师决定合成每个评分点的当前状态。这里是全系统唯一的合分规则。

优先级：教师给分 > 两阅一致建议。其余一律待核，绝不把缺分当零分。
仲裁只给建议分，仍由老师确认：剩下的都是最难认的字，真卷子上 AI 仲裁三处里会错一处，不能让它说了算。
"""
import hashlib
import json

from . import rubric as rb

GRADED = ("ok", "blank")
STATUS = {"ok": "可判分", "blank": "确实空白", "unclear": "识别不清", "image": "图像或切题有问题", "dispute": "评分标准有争议"}
SOURCES = {"teacher": "教师已定", "held": "暂留", "agreed": "两阅一致", "single": "单阅建议", "arbitrated": "仲裁建议",
           "conflict": "两阅分歧", "doubt": "AI 拿不准", "always": "须教师过目", "missing": "还没判", "stale": "标准或图像已变"}
PENDING = ("held", "conflict", "doubt", "arbitrated", "always", "missing", "stale")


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


def _usable(read):
    return read["status"] in GRADED and read["score"] is not None and not read["doubt"]


def _from_reads(reads, fp, mode, choice=False):
    """返回 (来源, 建议分)。"""
    fresh = {k: r for k, r in reads.items() if r["fingerprint"] == fp}
    a, b, c = (fresh.get(k) for k in "ABC")
    if c and _usable(c):
        return "arbitrated", c["score"]
    wanted = [a] if mode == 1 else [a, b]
    have = [r for r in wanted if r]
    if len(have) < len(wanted):
        return ("stale" if reads and not have else "missing"), None
    if any(not _usable(r) for r in have):
        return "doubt", None
    if mode == 1:
        return "single", a["score"]
    # 选择题还要认成同一个字母：一个看成 D、一个看成 B，虽然都是 0 分，说明至少有一个认错了
    same = a["score"] == b["score"] and not (choice and rb.choice_letters(a["text"]) != rb.choice_letters(b["text"]))
    return ("agreed", a["score"]) if same else ("conflict", None)


def cell(question, point, reads, decision, fp, mode):
    source, suggest = _from_reads(reads, fp, mode, question["type"] == "choice")
    out = {"source": source, "score": suggest, "suggest": suggest, "revision": decision["revision"] if decision else 0}
    if decision and decision["action"] == "score":
        if decision["score"] in point["levels"]:
            return out | {"source": "teacher", "score": decision["score"]}
        return out | {"source": "stale", "score": None}
    if decision and decision["action"] == "hold":
        return out | {"source": "held", "score": None}
    if question["review"] == "always" and suggest is not None:
        return out | {"source": "always", "score": None}
    if source == "arbitrated":
        return out | {"score": None}
    return out


def mark_of(c, reads, fp, drawn, pages):
    """批注圈在哪里。老师画的优先，其次取与最终分相同的那一阅，并优先有笔迹的。"""
    if drawn and drawn["page"] < len(pages) and drawn["key"] == pages[drawn["page"]]["key"]:
        return drawn | {"by": "teacher"}
    spots = [(r["box"]["ink"], r["score"] == c["score"], k == "C", r["box"]) for k, r in reads.items() if r["fingerprint"] == fp and r["box"]]
    return max(spots, key=lambda s: s[:3])[3] | {"by": "ai"} if spots else None


def state(exam):
    """整场考试的当前状态，复核、统计、导出都从这里取数。"""
    rubric, template, info = exam.get("rubric"), exam.get("template"), exam.get("info")
    reads, decisions, papers, drawn = exam.latest_reads(), exam.latest_decisions(), exam.papers(), exam.latest_marks()
    cells, totals = {}, {}
    for paper in papers:
        pid = paper["id"]
        t = {"low": 0, "high": 0, "pending": 0, "questions": {}}
        for q, p in rb.iter_points(rubric):
            fp = fingerprint(rubric, q, p, template, paper)
            mine = {r: reads[pid, p["id"], r] for r in "ABC" if (pid, p["id"], r) in reads}
            c = cell(q, p, mine, decisions.get((pid, p["id"])), fp, info["reads"])
            c["score"], c["suggest"] = tidy(c["score"]), tidy(c["suggest"])
            c["fingerprint"] = fp
            c["mark"] = mark_of(c, mine, fp, drawn.get((pid, p["id"])), paper["pages"])
            c["reads"] = {k: {f: r[f] for f in ("status", "text", "reason", "doubt", "model")} | {"score": tidy(r["score"]), "fresh": r["fingerprint"] == fp}
                          for k, r in mine.items()}
            cells[f"{pid}/{p['id']}"] = c
            for bucket in (t, t["questions"].setdefault(q["id"], {"low": 0, "high": 0, "pending": 0})):
                bucket["low"] += c["score"] or 0
                bucket["high"] += p["max"] if c["score"] is None else c["score"]
                bucket["pending"] += c["score"] is None
        for bucket in (t, *t["questions"].values()):
            bucket["low"], bucket["high"] = tidy(bucket["low"]), tidy(bucket["high"])
        totals[pid] = t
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
