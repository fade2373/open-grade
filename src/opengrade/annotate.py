"""批注和套印：找到每个学生写错的地方，圈出来、打叉、写扣分。

位置的来源分两步。模型判分时顺带给出作答的大致位置；本机再用“扫描页减去空白答题卡”
得到真实笔迹，把框收紧到笔迹上。框里找不到笔迹就不圈，改写在题目旁边，避免圈错地方。
"""
import io
import math
import random
import re
from functools import lru_cache

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import imaging, layout, omr

RED = (216, 56, 42)
DARK = 165
A4 = [210.0, 297.0]


# ---------- 定位 ----------

@lru_cache(maxsize=24)
def handwriting(page_path, template_path):
    """学生笔迹的掩膜：扫描页上有、空白卡上没有的墨迹。"""
    page = np.asarray(imaging.page_image(page_path).convert("L"))
    blank = np.asarray(imaging.page_image(template_path).convert("L").resize(page.shape[::-1]))
    near = max(3, round(page.shape[1] / 330)) | 1  # 容忍一两个像素的对齐误差
    printed = cv2.dilate((blank < 190).astype(np.uint8), np.ones((near, near), np.uint8))
    ink = ((page < DARK) & (printed == 0)).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(ink, connectivity=8)
    keep = stats[:, cv2.CC_STAT_AREA] >= max(6, page.shape[1] // 180)
    keep[0] = False
    return keep[labels].astype(np.uint8)


def to_page(boxes, sizes, spot, pad=0.006):
    """把题图上的框（0–1）换算到整页坐标。题图可能由几块竖着拼成，规则同 imaging.crop。"""
    parts = [imaging.pixels(b, sizes[b["page"]], pad) for b in boxes]
    width, height = max(p[2] - p[0] for p in parts), sum(p[3] - p[1] for p in parts) + 12 * (len(parts) - 1)
    x0, y0, x1, y1 = spot[0] * width, spot[1] * height, spot[2] * width, spot[3] * height
    top, best = 0, None
    for b, (px0, py0, px1, py1) in zip(boxes, parts):
        ph = py1 - py0
        cover = min(y1, top + ph) - max(y0, top)
        if cover > 0 and (best is None or cover > best[0]):
            w, h = sizes[b["page"]]
            a, c = px0 + min(x0, px1 - px0), px0 + min(x1, px1 - px0)
            d, e = py0 + max(0, y0 - top), py0 + min(ph, y1 - top)
            best = (cover, {"page": b["page"], "x": a / w, "y": d / h, "w": (c - a) / w, "h": (e - d) / h})
        top += ph + 12
    return best[1] if best and best[1]["w"] > 0 and best[1]["h"] > 0 else None


def snap(mask, spot):
    """把框收紧到笔迹上。返回 (框, 是否有笔迹)。"""
    h, w = mask.shape
    grow = w / 90
    x0, y0 = max(0, int(spot["x"] * w - grow)), max(0, int(spot["y"] * h - grow))
    x1, y1 = min(w, int((spot["x"] + spot["w"]) * w + grow)), min(h, int((spot["y"] + spot["h"]) * h + grow))
    reach = int(w / 14)  # 多看一圈，字的一半在框外时也能圈全
    ox, oy = max(0, x0 - reach), max(0, y0 - reach)
    n, _, stats, _ = cv2.connectedComponentsWithStats(mask[oy:min(h, y1 + reach), ox:min(w, x1 + reach)], connectivity=8)
    found, area = [], 0
    for x, y, cw, ch, count in stats[1:]:
        x, y = x + ox, y + oy
        ix0, iy0, ix1, iy1 = max(x, x0), max(y, y0), min(x + cw, x1), min(y + ch, y1)
        if ix1 <= ix0 or iy1 <= iy0:
            continue
        share = (ix1 - ix0) * (iy1 - iy0) / (cw * ch)
        if share >= 0.5:
            found.append((x, y, x + cw, y + ch))
        elif share >= 0.15:  # 长线条只取框内的一段
            found.append((ix0, iy0, ix1, iy1))
        else:
            continue
        area += count
    if area < w / 40:
        return spot | {"ink": False}
    a, b = min(f[0] for f in found), min(f[1] for f in found)
    c, d = max(f[2] for f in found), max(f[3] for f in found)
    return {"page": spot["page"], "x": round(a / w, 5), "y": round(b / h, 5), "w": round((c - a) / w, 5), "h": round((d - b) / h, 5), "ink": True}


@lru_cache(maxsize=256)
def _slots(path, zones, count):
    return layout.slots(imaging.page_image(path), [dict(z) for z in zones], count)


def slot(exam, template, question, pid):
    """第几个空就是空白卡上第几条横线、第几个答案格、第几排填涂格。数目对不上、作图题、跨页的题返回 None。"""
    filled = omr.sheet(exam, template, question)
    if filled:
        cells = filled[1][[p["id"] for p in question["points"]].index(pid)]
        x0, y0 = min(c[0] for c in cells), min(c[1] for c in cells)
        return {"page": filled[0], "x": x0, "y": y0, "w": max(c[0] + c[2] for c in cells) - x0, "h": max(c[1] + c[3] for c in cells) - y0}
    boxes = template["regions"].get(question["id"])
    if question["type"] == "drawing" or not boxes or len({b["page"] for b in boxes}) > 1:
        return None
    page, ids = boxes[0]["page"], [p["id"] for p in question["points"]]
    found = _slots(str(exam.dir / "template" / template["pages"][page]["file"]), tuple(tuple(b.items()) for b in boxes), len(ids))
    if not found:
        return None
    x0, y0, x1, y1 = found[ids.index(pid)]
    return {"page": page, "x": x0, "y": y0, "w": x1 - x0, "h": y1 - y0}


def locate(exam, template, paper, question, spot, pid=None):
    """一处作答在整页上的位置，贴合笔迹。能从空白卡上数出来就用数的，数不出来才用模型估的坐标。"""
    boxes = template["regions"].get(question["id"])
    if not boxes:
        return None
    files = [exam.dir / "pages" / g["file"] for g in paper["pages"]]
    found = slot(exam, template, question, pid) if pid else None
    if not found and spot:
        found = to_page(boxes, [imaging.page_image(f).size for f in files], spot)
    if not found:
        return None
    page = found["page"]
    return snap(handwriting(str(files[page]), str(exam.dir / "template" / template["pages"][page]["file"])), found)


def inked(exam, template, paper, boxes, hide=()):
    """题图，但学生的笔迹是红的、印刷的是灰的。给 AI 看作图题用，它才分得清哪条线是学生画的。"""
    pages = [exam.dir / "pages" / g["file"] for g in paper["pages"]]
    for n in {b["page"] for b in boxes if b["page"] < len(paper["pages"])}:
        file = str(exam.dir / "pages" / paper["pages"][n]["file"])
        gray = np.asarray(imaging.page_image(file).convert("L"), np.float32)
        mask = cv2.dilate(handwriting(file, str(exam.dir / "template" / template["pages"][n]["file"])), np.ones((3, 3), np.uint8)) > 0
        out = np.repeat((gray * .55 + 110).clip(0, 255)[..., None], 3, axis=2).astype(np.uint8)
        out[mask & (gray < 200)] = (215, 20, 20)
        pages[n] = Image.fromarray(out)
    return imaging.crop(pages, boxes, hide)


# ---------- 排版 ----------

def fmt(n):
    return str(int(n)) if n == int(n) else str(round(n, 2))


def _short(point):
    """批注里只用得上小问号；字体不含中文，取不出就留空。"""
    label = point["label"] if point["label"].isascii() and point["label"] else point["id"]
    tail = re.sub(r"^.*?[._-](?=[^._-]+$)", "", label)
    return tail if tail.isascii() else ""


class Blank:
    """一页上哪里有墨迹。给批注找空白处，不压住学生的字。"""

    def __init__(self, img):
        self.w, self.h = img.size
        self.ink = (np.asarray(img.convert("L")) < DARK).astype(np.uint8)

    def best(self, spots, w, h):
        """spots: [(代价, x, y)]，选墨迹最少、代价最低的位置并占住。"""
        total = cv2.integral(self.ink)
        best = None
        for cost, x, y in spots:
            if x < 4 or y < 4 or x + w > self.w - 4 or y + h > self.h - 4:
                continue
            a, b, c, d = int(x), int(y), int(x + w), int(y + h)
            dark = float(total[d, c] - total[b, c] - total[d, a] + total[b, a]) / (w * h)
            if best is None or cost + dark * 60 < best[0]:
                best = (cost + dark * 60, x, y)
        if best is None:
            best = (0, min(max(4, spots[0][1]), self.w - w - 4), min(max(4, spots[0][2]), self.h - h - 4))
        self.cover(best[1], best[2], w, h)
        return best[1], best[2]

    def cover(self, x, y, w, h):
        self.ink[int(max(0, y)):int(y + h), int(max(0, x)):int(x + w)] = 1

    def beside(self, box, w, h, unit):
        """圈的四周，优先右侧，其次上方。"""
        x0, y0, x1, y1 = box
        mid, spots = (y0 + y1 - h) / 2, []
        for step in range(7):
            gap = unit * (0.15 + 0.45 * step)
            for dy in (0, -0.7, 0.7, -1.4, 1.4):
                spots.append((step * 0.5 + abs(dy) * 0.4, x1 + gap, mid + dy * unit))
                spots.append((step * 0.5 + abs(dy) * 0.4 + 1.2, x0 - w - gap, mid + dy * unit))
            for dx in (0, 0.5, 1):
                x = x0 + (x1 - x0 - w) * (1 - dx)
                spots += [(step * 0.5 + dx * 0.3 + 0.5, x, y0 - h - gap), (step * 0.5 + dx * 0.3 + 0.8, x, y1 + gap)]
        return self.best(spots, w, h)

    def corner(self, box, w, h, unit):
        """题框内（允许高出框顶一行），优先右上角。"""
        x0, y0 = box["x"] * self.w, box["y"] * self.h
        x1, y1 = x0 + box["w"] * self.w, y0 + box["h"] * self.h
        spots = [((x1 - w - x) / self.w * 3 + abs(y - y0) / self.h * 3, x, y)
                 for y in np.arange(max(0, y0 - h - unit * 0.2), max(y0, y1 - h) + 1, unit / 3)
                 for x in np.arange(x1 - w - unit * 0.3, x0 - 1, -unit / 2)]
        return self.best(spots or [(0, x1 - w, y0)], w, h)


def marks(st, paper, images, ticks=False):
    """算出每一页要画的批注。kind: ring 圈、cross 叉、tick 勾、text 扣分、total 总分。"""
    out, template = [], st["template"]
    blank = [Blank(i) for i in images]
    later = []  # 先把所有圈占好位置，再摆扣分，免得扣分压到别的圈
    for q in st["rubric"]["questions"]:
        boxes = template["regions"].get(q["id"])
        if not boxes or boxes[0]["page"] >= len(images):
            continue
        rest, right = [], True
        for p in q["points"]:
            c = st["cells"][f"{paper['id']}/{p['id']}"]
            if c["score"] is None:
                rest.append((_short(p), "?"))
                right = False
                continue
            lost = p["max"] - c["score"]
            right = right and not lost
            spot = c.get("mark")
            if spot and spot["page"] < len(images) and (spot["ink"] or c["score"] == 0):
                page = spot["page"]
                w, h = images[page].size
                unit = w / 52
                x0, y0, x1, y1 = spot["x"] * w, spot["y"] * h, (spot["x"] + spot["w"]) * w, (spot["y"] + spot["h"]) * h
                if lost:
                    if spot["ink"]:
                        pad = unit * 0.35
                        x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
                        out.append({"page": page, "kind": "ring", "box": (x0, y0, x1, y1)})
                        blank[page].cover(x0, y0, x1 - x0, y1 - y0)
                    later.append((page, (x0, y0, x1, y1), unit, c["score"] == 0, f"-{fmt(lost)}"))
                elif ticks:
                    later.append((page, (x0, y0, x1, y1), unit, None, ""))
            elif lost:
                rest.append((_short(p), f"-{fmt(lost)}"))
        page, unit = boxes[0]["page"], images[boxes[0]["page"]].width / 52
        size = unit * 1.15
        if rest:
            font = ImageFont.load_default(size=round(size))
            lines = [f"{n}  {d}" if n and len(q["points"]) > 1 else d for n, d in rest]
            if len(lines) > 4:
                lines = ["  ".join(lines[i:i + 4]) for i in range(0, len(lines), 4)]
            w, step = max(font.getlength(x) for x in lines), size * 1.25
            x, y = blank[page].corner(boxes[0], w, step * len(lines), unit)
            out += [{"page": page, "kind": "text", "box": (x, y + step * i, x + w, y + step * (i + 1)), "size": size, "text": t} for i, t in enumerate(lines)]
        elif right and ticks and not any(c.get("mark") for c in (st["cells"][f"{paper['id']}/{p['id']}"] for p in q["points"])):
            x, y = blank[page].corner(boxes[0], unit * 1.7, unit * 1.7, unit)
            out.append({"page": page, "kind": "tick", "box": (x, y, x + unit * 1.7, y + unit * 1.7)})
    for page, box, unit, zero, text in later:
        size = unit * 1.15
        if zero is None:
            x, y = blank[page].beside(box, size, size, unit)
            out.append({"page": page, "kind": "tick", "box": (x, y, x + size, y + size)})
            continue
        sign = size * 1.15 if zero else 0  # 一分没得才打叉；得了部分分只圈出来写扣几分
        w = sign + ImageFont.load_default(size=round(size)).getlength(text)
        x, y = blank[page].beside(box, w, size * 1.1, unit)
        if zero:
            out.append({"page": page, "kind": "cross", "box": (x, y + size * 0.12, x + size * 0.85, y + size * 0.97)})
        out.append({"page": page, "kind": "text", "box": (x + sign, y, x + w, y + size), "size": size, "text": text})
    total = template.get("total") or {"page": 0, "x": 0.8, "y": 0.03, "w": 0.15, "h": 0.05}
    if total["page"] < len(images):
        w, h = images[total["page"]].size
        t = st["totals"][paper["id"]]
        out.append({"page": total["page"], "kind": "total", "text": "?" if t["pending"] else fmt(t["low"]), "size": min(total["h"] * h * 0.85, total["w"] * w * 0.42),
                    "box": (total["x"] * w, total["y"] * h, (total["x"] + total["w"]) * w, (total["y"] + total["h"]) * h)})
    return out


# ---------- 绘制 ----------

def draw_marks(images, items):
    for m in items:
        img = images[m["page"]]
        draw, (x0, y0, x1, y1) = ImageDraw.Draw(img), m["box"]
        pen = max(2, round(img.width / 520))
        if m["kind"] == "ring":
            draw.line(ring(x0, y0, x1, y1), fill=RED, width=pen, joint="curve")
        elif m["kind"] == "cross":
            draw.line([(x0, y0), (x1, y1)], fill=RED, width=pen + 1)
            draw.line([(x1, y0), (x0, y1)], fill=RED, width=pen + 1)
        elif m["kind"] == "tick":
            s = x1 - x0
            draw.line([(x0, y0 + s * 0.55), (x0 + s * 0.36, y0 + s * 0.9), (x1, y0 + s * 0.08)], fill=RED, width=pen + 1, joint="curve")
        else:
            font = ImageFont.load_default(size=max(10, round(m["size"])))
            b = draw.textbbox((0, 0), m["text"], font=font)
            at = ((x0 + x1 - b[2] - b[0]) / 2, (y0 + y1 - b[3] - b[1]) / 2) if m["kind"] == "total" else (x0, y0 - b[1] * 0.45)
            draw.text(at, m["text"], fill=RED, font=font, stroke_width=max(1, round(m["size"] / 30)), stroke_fill=RED)


def ring(x0, y0, x1, y1):
    """像手画的一圈：略扁的方圆，收笔处稍微错开。"""
    rng = random.Random(int(x0 * 7 + y0 * 13))
    cx, cy, a, b = (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2
    tilt, start = rng.uniform(-0.03, 0.03), rng.uniform(3.6, 4.2)
    out = []
    for i in range(75):
        t = start + i / 72 * 2 * math.pi
        grow = 1.02 + 0.05 * i / 72
        x = math.copysign(abs(math.cos(t)) ** 0.78, math.cos(t)) * a * grow
        y = math.copysign(abs(math.sin(t)) ** 0.78, math.sin(t)) * b * grow
        out.append((cx + x - y * tilt, cy + y + x * tilt))
    return out


def marked_pages(exam, st, paper, overlay=False, ticks=False):
    """overlay=True 时底是白纸，只有红字。"""
    images = [imaging.page_image(exam.dir / "pages" / g["file"]).copy() for g in paper["pages"]]
    items = marks(st, paper, images, ticks)
    if overlay:
        images = [Image.new("RGB", i.size, "white") for i in images]
    draw_marks(images, items)
    return images


def to_pdf(exam, st, paper_ids=None, overlay=False, ticks=False, offsets=None):
    """逐份写页并拼成一个 PDF。

    offsets: [[右移毫米, 下移毫米], ...]，按页循环，用来补偿打印机进纸偏差。
    """
    import pypdfium2 as pdfium
    chosen = [p for p in st["papers"] if not paper_ids or p["id"] in paper_ids]
    if not chosen:
        raise ValueError("没有可导出的试卷")
    pages = st["template"]["pages"]
    book = pdfium.PdfDocument.new()
    try:
        for paper in chosen:
            for n, img in enumerate(marked_pages(exam, st, paper, overlay, ticks)):
                mm = (pages[n].get("mm") if n < len(pages) else None) or _guess(img.size)
                if offsets and any(offsets[n % len(offsets)]):
                    dx, dy = offsets[n % len(offsets)]
                    moved = Image.new("RGB", img.size, "white")
                    moved.paste(img, (round(dx / mm[0] * img.width), round(dy / mm[1] * img.height)))
                    img = moved
                pic = pdfium.PdfImage.new(book)
                pic.load_jpeg(io.BytesIO(imaging.to_jpg(img, 82)), inline=True)
                w, h = mm[0] / 25.4 * 72, mm[1] / 25.4 * 72
                pic.set_matrix(pdfium.PdfMatrix().scale(w, h))
                page = book.new_page(w, h)
                page.insert_obj(pic)
                page.gen_content()
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()
    finally:
        book.close()


def _guess(size):
    """照片没有物理尺寸，按 A4 宽（横版按 A4 长）估算。"""
    w, h = size
    side = A4[0] if h >= w else A4[1]
    return [side, round(side * h / w, 2)]
