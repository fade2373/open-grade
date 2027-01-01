"""成绩条：每人一行，写明总分和每题得分，打印后裁开发给学生。"""
import csv
import io

PLUGIN = {"name": "成绩条", "version": "1.0.0", "api": 1, "about": "每人一条，含每题得分。用 Excel 打开后打印、裁开"}


def setup(og):
    @og.exporter("slips.csv", "成绩条", "text/csv", final=True)
    def slips(ctx):
        questions = ctx.state["rubric"]["questions"]
        head = ["姓名", "总分"] + [q["title"] or q["id"] for q in questions]
        out = io.StringIO()
        write = csv.writer(out).writerow
        for row in ctx.results()["rows"]:
            write(head)
            write([row["name"] or row["paper"], row["low"] if not row["pending"] else "未定"]
                  + [t["low"] if not t["pending"] else "未定" for t in (row["questions"][q["id"]] for q in questions)])
            write([])
        return out.getvalue()
