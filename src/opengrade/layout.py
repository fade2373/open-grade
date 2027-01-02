"""空白答题卡的版面分析：把页面切成一块块内容并编号，AI 只用说“第 13 题是 5 号”，位置由这里算，不靠 AI 估坐标。"""
import string

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

WIDTH = 1400


def _ink(img):
    gray = np.asarray(img.convert("L").resize((WIDTH, round(img.height * WIDTH / img.width)), Image.LANCZOS))
    return (gray < 190).astype(np.uint8)


def _groups(hits, gap=6):
    """连着的行号（列号）并成一条线，返回每条线的 (起, 止)。"""
    out = []
    for i in np.flatnonzero(hits):
        if out and i - out[-1][1] <= gap:
            out[-1][1] = int(i)
        else:
            out.append([int(i), int(i)])
    return out


def _frames(ink):
    """印着边框的作答区。返回 (方格 [(x0, y0, x1, y1)], 只有边框线的图)。"""
    h, w = ink.shape
    tall = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((round(h * 0.035), 1), np.uint8))
    wide = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, round(w * 0.12)), np.uint8))
    lines = cv2.dilate(tall | wide, np.ones((5, 5), np.uint8))
    count, labels, stats, _ = cv2.connectedComponentsWithStats(lines)
    cells, border = [], np.zeros_like(ink)
    for i in range(1, count):
        x, y, bw, bh, _ = stats[i]
        part = labels[y:y + bh, x:x + bw] == i
        if bw < w * 0.15 or bh < h * 0.035 or (part.sum(axis=0) > bh * 0.8).sum() < 2:   # 没有竖边的是答题横线
            continue
        border[y:y + bh, x:x + bw][part] = 1
        rows, table = _groups(part.sum(axis=1) > bw * 0.8), False
        for (_, top), (bottom, _) in zip(rows, rows[1:], strict=False):
            if bottom - top < h * 0.012:
                continue
            cols = _groups(part[top:bottom].sum(axis=0) > (bottom - top) * 0.9)
            spans = [(a, b) for (_, a), (b, _) in zip(cols, cols[1:], strict=False)]
            if not spans or min(b - a for a, b in spans) < w * 0.14:    # 窄格子是选择题那种表格，整张算一块
                if table:
                    cells[-1] = (*cells[-1][:3], y + bottom)
                else:
                    cells.append((x, y + top, x + bw, y + bottom))
                table = True
                border[cells[-1][1]:cells[-1][3], x:x + bw] = 1     # 表格里的小字不用再编号
            else:
                cells += [(x + a, y + top, x + b, y + bottom) for a, b in spans]
                table = False
    return cells, border


def blocks(img):
    """返回 {编号: (x0, y0, x1, y1)}，坐标是 0–1。字母是方格，数字是文字行或图。"""
    ink = _ink(img)
    h, w = ink.shape
    cells, border = _frames(ink)
    text = ink & (1 - cv2.dilate(border, np.ones((3, 3), np.uint8)))
    joined = cv2.dilate(text, np.ones((round(h * 0.004) | 1, round(w * 0.036) | 1), np.uint8))
    for x0, y0, x1, y1 in cells:      # 不让隔壁方格里的内容连起来
        cv2.rectangle(joined, (x0, y0), (x1, y1), 0, 3)
    count, labels = cv2.connectedComponents(joined)
    found = []
    for i in range(1, count):
        ys, xs = np.nonzero((labels == i) & (text == 1))
        if len(xs) > 25 and (np.ptp(xs) > w * 0.008 or np.ptp(ys) > h * 0.006):
            found.append((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    found.sort(key=lambda b: (round(b[1] / h * 90), b[0]))
    names = list(string.ascii_uppercase) + [a + b for a in string.ascii_uppercase for b in string.ascii_uppercase]
    named = dict(zip(names, cells, strict=False)) | {str(i + 1): b for i, b in enumerate(found[:400])}
    return {k: (float(b[0] / w), float(b[1] / h), float(b[2] / w), float(b[3] / h)) for k, b in named.items()}


def tagged(img, marks, side=1700):
    """把编号画到图上给 AI 看。"""
    img = img.convert("RGB")
    img.thumbnail((side, side), Image.LANCZOS)
    draw, font = ImageDraw.Draw(img), ImageFont.load_default(size=max(13, round(img.height / 95)))
    for name, (x0, y0, x1, y1) in marks.items():
        cell = name.isalpha()
        color, box = (20, 80, 230) if cell else (220, 30, 20), [v * s for v, s in zip((x0, y0, x1, y1), img.size * 2, strict=True)]
        draw.rectangle(box, outline=color, width=2 if cell else 1)
        tw, th = draw.textbbox((0, 0), name, font=font)[2:]
        at = (box[2] - tw - 6, box[1] + 1) if cell else (max(0, box[0] - tw - 5), box[1])
        draw.rectangle([at[0] - 1, at[1], at[0] + tw + 2, at[1] + th + 2], fill=color)
        draw.text(at, name, fill="white", font=font)
    return img


def _tables(ink, zone):
    """题框里的答案表：返回每个答案格，按题号顺序。表格是“题号一行、答案一行”，可以叠几组。"""
    x0, y0, x1, y1 = zone
    part = ink[y0:y1, x0:x1]
    h, w = part.shape
    wide = cv2.morphologyEx(part, cv2.MORPH_OPEN, np.ones((1, max(20, w // 3)), np.uint8))
    rows = _groups(wide.sum(axis=1) > w * 0.35)
    out = []
    for i in range(1, len(rows) - 1, 2):       # 第 1、3、5… 条线下面是答案行
        top, bottom = rows[i][1], rows[i + 1][0]
        cols = _groups(part[top + 2:bottom - 1].sum(axis=0) > (bottom - top) * 0.85) if bottom - top > 12 else []
        out.append([(x0 + a, y0 + top, x0 + b, y0 + bottom) for (_, a), (b, _) in zip(cols, cols[1:], strict=False) if b - a > 12])
    return out


def _lines(ink, zone):
    """题框里的答题横线，从上到下、从左到右。"""
    x0, y0, x1, y1 = zone
    h, w = ink.shape
    wide = cv2.morphologyEx(ink, cv2.MORPH_OPEN, np.ones((1, round(w * 0.02)), np.uint8))
    count, _, stats, _ = cv2.connectedComponentsWithStats(cv2.dilate(wide, np.ones((3, 5), np.uint8)))
    found = [(x, y, x + bw, y + bh) for x, y, bw, bh, _ in stats[1:count]
             if bh < h * 0.008 and bw > w * 0.025 and x0 <= x + bw / 2 <= x1 and y0 <= y + bh / 2 <= y1]
    rows = []
    for b in sorted(found, key=lambda b: b[1]):
        if rows and b[1] - rows[-1][0][1] < h * 0.011:
            rows[-1].append(b)
        else:
            rows.append([b])
    return [b for row in rows for b in sorted(row)]


def slots(img, zones, count):
    """一道题的每个空在哪里。zones 是这一页上的题框（0–1），count 是有几个空。

    横线或答案格的数目正好对得上才返回 [(x0, y0, x1, y1)]，对不上返回 None，那就只能听 AI 估的。
    """
    ink = _ink(img)
    h, w = ink.shape
    boxes = [(int(z["x"] * w), int(z["y"] * h), int((z["x"] + z["w"]) * w), int((z["y"] + z["h"]) * h)) for z in zones]
    cells = [row for b in boxes for row in _tables(ink, b)]
    for skip in (1, 0):        # 每行第一格通常印着“答案”
        flat = [c for row in cells for c in row[skip:]]
        if len(flat) == count:
            return [(a / w, b / h, c / w, d / h) for a, b, c, d in flat]
    _, border = _frames(ink)
    lines = [x for b in boxes for x in _lines(ink & (1 - border), b)]
    if len(lines) != count:
        return None
    out = []
    for x0, y0, x1, y1 in lines:       # 字写在横线上面；上一行的横线以上就不是它的了
        above = [b[3] for b in lines if b[3] < y0 - h * 0.008 and min(b[2], x1) > max(b[0], x0)]
        top = max([y0 - h * 0.03, *above])
        out.append((x0 / w, top / h, x1 / w, min(1, (y1 + h * 0.004) / h)))
    return out
