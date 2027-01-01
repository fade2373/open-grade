"""给插件用的稳定接口。插件只应依赖这个模块和传入的 ctx、og，其余模块随时可能调整。"""
from . import annotate, imaging, merge, report
from . import rubric as rb
from .plugins import API, EVENTS


class Ctx:
    """插件拿到的上下文。

    state    整场考试的当前状态（合分规则的结果），结构见 docs/插件开发.md
    options  页面或调用方传来的选项
    """

    def __init__(self, exam, state=None, **options):
        self.exam, self.options = exam, options
        self._state = state

    @property
    def state(self):
        if self._state is None:
            self._state = merge.state(self.exam)
        return self._state

    def results(self):
        """成绩总表、逐点分析和汇总。pending 不为 0 的试卷还没定完，low 不是最终分。"""
        return report.results(self.state)

    def student(self, paper):
        """试卷对应的学生 {"id", "name", "class_name"}，没对上时为 None。"""
        return next((s for s in self.state["students"] if s["id"] == paper["student_id"]), None)

    def cell(self, paper, point_id):
        """一个评分点的当前分数和来源。score 为 None 表示未定，不要当成零分。"""
        return self.state["cells"][f"{paper['id']}/{point_id}"]

    def page(self, paper, number=0):
        """对齐后的整页图（PIL）。含姓名，外发前请先处理。"""
        return imaging.page_image(self.exam.dir / "pages" / paper["pages"][number]["file"]).copy()

    def blank(self, number=0):
        """空白答题卡的一页（PIL），和 page() 对齐。"""
        return imaging.page_image(self.exam.dir / "template" / self.state["template"]["pages"][number]["file"]).copy()

    def area(self, paper, box, pad=0.006):
        """整页上的一块（PIL）。box 是 {page, x, y, w, h}，0–1。"""
        return imaging.crop([self.exam.dir / "pages" / g["file"] for g in paper["pages"]], [box], pad=pad)

    def question_image(self, paper, question):
        """一道题的作答图（PIL），姓名区和考号区已涂掉。"""
        from .grading import question_image
        return question_image(self.exam, self.state["template"], paper, question)

    def marked_pages(self, paper, overlay=False, ticks=False):
        """画好批注的各页（PIL）。"""
        return annotate.marked_pages(self.exam, self.state, paper, overlay, ticks)


total = rb.total
iter_points = rb.iter_points
handwriting = annotate.handwriting
to_jpg = imaging.to_jpg
SOURCES = merge.SOURCES
STATUS = merge.STATUS

__all__ = ["API", "EVENTS", "Ctx", "SOURCES", "STATUS", "handwriting", "iter_points", "to_jpg", "total"]
