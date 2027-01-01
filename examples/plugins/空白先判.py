"""空白先判：在本机看一眼有没有笔迹，没写字的直接判空白，写了字的标成需要人看。

演示怎样写判读器。把它设成一阅，可以先不花钱筛出整题没作答的试卷。
"""
import numpy as np

from opengrade.api import handwriting

PLUGIN = {"name": "空白先判", "version": "1.0.0", "api": 1, "about": "不联网。整题没有笔迹就判空白，其余留给老师或二阅"}


def setup(og):
    @og.judge("blank-first", "空白先判", "只判空白，不判对错")
    def judge(ctx, paper, question, points, image):
        ink = 0
        for box in ctx.state["template"]["regions"][question["id"]]:
            page, blank = paper["pages"][box["page"]], ctx.state["template"]["pages"][box["page"]]
            mask = handwriting(str(ctx.exam.dir / "pages" / page["file"]), str(ctx.exam.dir / "template" / blank["file"]))
            h, w = mask.shape
            ink += int(np.count_nonzero(mask[int(box["y"] * h):int((box["y"] + box["h"]) * h), int(box["x"] * w):int((box["x"] + box["w"]) * w)]))
        if ink < 60:
            return [{"id": p["id"], "status": "blank", "text": "", "score": 0, "reason": "没有笔迹", "doubt": "", "box": None} for p in points]
        return [{"id": p["id"], "status": "unclear", "text": "", "score": None, "reason": "", "doubt": "有作答，这个插件不判对错", "box": None} for p in points]
