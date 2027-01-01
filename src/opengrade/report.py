"""成绩统计与导出：Excel、CSV。"""
import csv
import functools
import io
import statistics

import openpyxl
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from . import i18n, merge
from . import rubric as rb

def results(st):
    """成绩总表和题目分析。未定分的只给区间，不参与平均。"""
    students = {s["id"]: s for s in st["students"]}
    full = rb.total(st["rubric"]) if st["rubric"]["questions"] else 0
    rows = []
    for paper in st["papers"]:
        t, who = st["totals"][paper["id"]], students.get(paper["student_id"])
        rows.append({"paper": paper["id"], "student_id": paper["student_id"], "name": who["name"] if who else "", "class_name": who["class_name"] if who else "",
                     "low": t["low"], "high": t["high"], "pending": t["pending"], "questions": t["questions"]})
    done = sorted((r for r in rows if not r["pending"]), key=lambda r: -r["low"])
    for r in done:
        r["rank"] = 1 + sum(x["low"] > r["low"] for x in done)
    points = []
    for q, p in rb.iter_points(st["rubric"]):
        cells = [st["cells"][f"{x['id']}/{p['id']}"] for x in st["papers"]]
        scores = [c["score"] for c in cells if c["score"] is not None]
        wrong = {}
        for c in cells:
            read = next((c["reads"][k] for k in "CBA" if k in c["reads"] and c["reads"][k]["fresh"]), None)
            if c["score"] is not None and c["score"] < p["max"] and read:
                key = "（空白）" if read["status"] == "blank" else read["text"]
                if key:
                    wrong[key] = wrong.get(key, 0) + 1
        points.append({"question": q["id"], "type": q["type"], "id": p["id"], "label": p["label"], "max": p["max"], "answer": p["answer"], "n": len(scores),
                       "pending": len(cells) - len(scores), "mean": round(statistics.fmean(scores), 2) if scores else None,
                       "rate": round(statistics.fmean(scores) / p["max"], 4) if scores else None, "full": sum(s == p["max"] for s in scores),
                       "zero": sum(s == 0 for s in scores), "wrong": sorted(wrong.items(), key=lambda x: -x[1])[:5]})
    totals = [r["low"] for r in done]
    summary = {"papers": len(rows), "complete": len(done), "full": full,
               "mean": round(statistics.fmean(totals), 1) if totals else None, "median": statistics.median(totals) if totals else None,
               "max": max(totals, default=None), "min": min(totals, default=None),
               "pass": sum(t >= 0.6 * full for t in totals), "excellent": sum(t >= 0.85 * full for t in totals)}
    return {"summary": summary, "rows": rows, "points": points}


def _safe(value):
    """防止以 = + - @ 开头的作答在 Excel 里被当成公式。"""
    return "'" + value if isinstance(value, str) and value[:1] in "=+-@\t\r" and value else value


def table(st, res):
    t = functools.partial(i18n.tr, i18n.of(st))
    head = [t(x) for x in ("试卷", "学号", "姓名", "班级", "总分", "名次", "状态")] + [t("第{0}题", q["id"]) if q["id"][:1].isdigit() else q["id"] for q in st["rubric"]["questions"]]
    body = []
    for r in res["rows"]:
        body.append([r["paper"], r["student_id"] or "", r["name"], r["class_name"], r["low"] if not r["pending"] else "", r.get("rank", ""),
                     t("已定") if not r["pending"] else t("{0} 处未定（{1}–{2}）", r["pending"], r["low"], r["high"])]
                    + [x["low"] if not x["pending"] else "" for x in (r["questions"][q["id"]] for q in st["rubric"]["questions"])])
    return [head] + [[_safe(c) for c in row] for row in body]


def to_csv(st):
    buf = io.StringIO()
    csv.writer(buf).writerows(table(st, results(st)))
    return buf.getvalue().encode("utf-8-sig")


def sheet_bytes(sheets):
    book = openpyxl.Workbook()
    book.remove(book.active)
    for title, rows in sheets:
        ws = book.create_sheet(title)
        for row in rows:
            ws.append(row)
        for c in ws[1]:
            c.font, c.fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="1B2230")
            c.alignment = Alignment(horizontal="center")
        ws.freeze_panes = "A2"
        for i, col in enumerate(zip(*rows), 1):
            width = max(sum(2 if ord(ch) > 255 else 1 for ch in str(c if c is not None else "")) for c in col)
            ws.column_dimensions[get_column_letter(i)].width = min(46, max(8, width + 2))
    buf = io.BytesIO()
    book.save(buf)
    return buf.getvalue()


def to_xlsx(st, label):
    res, t = results(st), functools.partial(i18n.tr, i18n.of(st))
    students = {s["id"]: s["name"] for s in st["students"]}
    points = [[t(x) for x in ("题号", "评分点", "题型", "满分", "平均分", "得分率", "满分人数", "零分人数", "未定", "常见失分作答")]]
    for p in res["points"]:
        points.append([p["question"], p["id"], t(rb.TYPES[p["type"]]), p["max"], p["mean"], p["rate"], p["full"], p["zero"], p["pending"],
                       _safe("；".join(f"{t(w[:30])} ×{n}" for w, n in p["wrong"]))])
    detail = [[t(x) for x in ("试卷", "姓名", "评分点", "满分", "得分", "来源", "一阅", "二阅", "仲裁", "识读", "理由")]]
    for paper in st["papers"]:
        for _, p in rb.iter_points(st["rubric"]):
            c = st["cells"][f"{paper['id']}/{p['id']}"]
            reads = {k: r for k, r in c["reads"].items() if r["fresh"]}
            best = reads.get("C") or reads.get("A") or {}
            detail.append([paper["id"], _safe(students.get(paper["student_id"], "")), p["id"], p["max"], c["score"], t(merge.SOURCES[c["source"]]),
                           *[reads[k]["score"] if k in reads else None for k in "ABC"], _safe(best.get("text", "")), _safe(best.get("reason", ""))])
    s = res["summary"]
    info = [["项目", "内容"], ["考试", _safe(st["info"]["title"])], ["版本", label], ["试卷数", s["papers"]], ["已全部定分", s["complete"]], ["满分", s["full"]],
            ["平均分", s["mean"]], ["中位数", s["median"]], ["最高", s["max"]], ["最低", s["min"]], ["说明", "平均分等只统计已全部定分的试卷"]]
    info = [[t(k), t(v) if i in (0, len(info) - 1) else v] for i, (k, v) in enumerate(info)]
    return sheet_bytes([(t("成绩"), table(st, res)), (t("题目分析"), points), (t("逐点明细"), detail), (t("说明"), info)])
