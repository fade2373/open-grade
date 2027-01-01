"""导出插口。要加一种导出，在这里写一个带 @exporter 的函数就行，页面上会自动出现。

函数收到 (exam, st, opt)：exam 是考试，st 是 merge.state() 的结果，opt 是页面传来的选项。返回 bytes。
"""
from . import annotate, report

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
EXPORTERS = {}


def exporter(name, title, mime, final=False):
    """final=True 表示遇到未定分的试卷要先提醒老师。"""
    def add(fn):
        EXPORTERS[name] = {"name": name, "title": title, "mime": mime, "final": final, "run": fn}
        return fn
    return add


@exporter("scores.xlsx", "成绩表", XLSX)
def scores_xlsx(exam, st, opt):
    return report.to_xlsx(st, opt["label"])


@exporter("scores.csv", "成绩表（CSV）", "text/csv; charset=utf-8")
def scores_csv(exam, st, opt):
    return report.to_csv(st)


@exporter("marked.pdf", "批注卷", "application/pdf", final=True)
def marked_pdf(exam, st, opt):
    return annotate.to_pdf(exam, st, opt["papers"], ticks=opt["ticks"])


@exporter("overlay.pdf", "套印", "application/pdf", final=True)
def overlay_pdf(exam, st, opt):
    return annotate.to_pdf(exam, st, opt["papers"], overlay=True, ticks=opt["ticks"], offsets=opt["offsets"])
