"""内置的几种导出。写法和第三方插件完全一样，可以当范例。"""
from . import annotate, report
from .plugins import builtin

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@builtin.exporter("scores.xlsx", "成绩表", XLSX)
def scores_xlsx(ctx):
    return report.to_xlsx(ctx.state, ctx.options.get("label", ""))


@builtin.exporter("scores.csv", "成绩表（CSV）", "text/csv; charset=utf-8")
def scores_csv(ctx):
    return report.to_csv(ctx.state)


@builtin.exporter("marked.pdf", "批注卷", "application/pdf", final=True)
def marked_pdf(ctx):
    return annotate.to_pdf(ctx.exam, ctx.state, ctx.options.get("papers"), ticks=ctx.options.get("ticks", False))


@builtin.exporter("overlay.pdf", "套印", "application/pdf", final=True)
def overlay_pdf(ctx):
    o = ctx.options
    return annotate.to_pdf(ctx.exam, ctx.state, o.get("papers"), overlay=True, ticks=o.get("ticks", False), offsets=o.get("offsets"))
