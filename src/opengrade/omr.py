"""填涂选择题：在本机直接读，不用 AI，不花钱。

先在空白卡上找出一格一格的选项（[A] [B] [C] [D]），再看扫描件上哪几格被涂黑。
比较的是“比空白卡黑了多少”，格子里印的字母不会干扰。拿不准的不猜，交给老师。
"""
from functools import lru_cache

import cv2
import numpy as np

from . import imaging

WIDTH = 2000


def _runs(values, gap):
    """把一串坐标按间距切成几段，返回下标。"""
    order = np.argsort(values)
    out = [[int(order[0])]]
    for a, b in zip(order, order[1:], strict=False):
        if values[b] - values[a] > gap:
            out.append([])
        out[-1].append(int(b))
    return out


def _cells(ink, w):
    """大小差不多的一批小格子。格子可能是方框、椭圆或 [A] 这样的括号，逐级加粗把它们连成一块再挑。"""
    for thick in (1, 5, 9, 13):
        joined = cv2.morphologyEx(ink, cv2.MORPH_CLOSE, np.ones((5, thick), np.uint8)) if thick > 1 else ink
        # 只看外轮廓，格子里的字母不单独算
        boxes = np.array([cv2.boundingRect(c) for c in cv2.findContours(joined, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]], np.float32)
        if not len(boxes):
            continue
        ok = (boxes[:, 2] > w * 0.007) & (boxes[:, 2] < w * 0.04) & (boxes[:, 3] > w * 0.004) & (boxes[:, 3] < w * 0.025)
        boxes = boxes[ok]
        if not len(boxes):
            continue
        for slack in (0.07, 0.16):      # 先从严，免得把差不多大的题号也算进来
            near = [(np.abs(boxes[:, 2:] - b[2:]) <= np.maximum(2, b[2:] * slack)).all(axis=1) for b in boxes]
            yield boxes[max(near, key=lambda m: m.sum())]


def _layout(boxes, options, across):
    """按“每题 options 个选项、选项横排（或竖排）”把格子分到题。对不上就返回 None。

    返回 [[(x, y, w, h), …按 A B C D]…]，按题号顺序。
    """
    cx, cy = boxes[:, 0] + boxes[:, 2] / 2, boxes[:, 1] + boxes[:, 3] / 2
    bw, bh = np.median(boxes[:, 2]), np.median(boxes[:, 3])
    line, along = (cy, cx) if across else (cx, cy)
    groups = []
    for row in _runs(line, (bh if across else bw) * 0.5):
        if len(row) % options:
            return None
        values = along[row]
        steps = np.diff(np.sort(values))
        inner = np.sort(steps)[:len(row) - len(row) // options]      # 同一题里的间距都是小的，题和题之间的大
        parts = _runs(values, inner.max() * 1.35) if len(inner) else []
        if any(len(p) != options for p in parts) or not parts:
            return None
        groups += [[row[i] for i in p] for p in parts]
    x, y = np.array([cx[g].mean() for g in groups]), np.array([cy[g].mean() for g in groups])
    order = []
    if across:      # 一块 5 题，块从左到右，块里从上到下；上下隔得开的是下一排块
        steps = np.diff(sorted(y[r].mean() for r in _runs(y, bh * 0.5)))
        for band in _runs(y, np.median(steps) * 1.5 if len(steps) else bh):
            for col in _runs(x[band], bw * 1.5):
                order += sorted((band[i] for i in col), key=lambda i: y[i])
    else:           # 选项竖着排时，题号从左到右
        for band in _runs(y, bh * options * 0.6):
            order += sorted(band, key=lambda i: x[i])
    return [[tuple(float(v) for v in boxes[i]) for i in groups[g]] for g in order]


def _questions(boxes, count, least, options=None):
    """试各种排法，返回 [(像不像, 分好的题)]，越小越像。卡上印的题比这次用的多也可以（通用卡），取前 count 题。"""
    found = []
    for k in (options,) if options else range(max(2, least), 8):
        for across in (True, False):
            got = _layout(boxes, k, across) if len(boxes) >= k * count else None
            if got and len(got) >= count:
                found.append(((len(got) != count, abs(k - 4), not across), got[:count]))
    return found


def find(blank, zones, count, least=2, options=None):
    """在空白卡上找填涂格。

    zones 是这一页的题框（0–1），count 是题数，least 是标准答案里用到的最大选项（D 就是 4）。
    知道每题几个选项时用 options 直接说，比如考号每位 10 个。
    返回每题各选项的框（0–1），不是填涂卡就返回 None。
    """
    img = blank.convert("L")
    scale = WIDTH / img.width
    gray = cv2.resize(np.asarray(img), None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC)
    h, w = gray.shape
    mask = np.zeros_like(gray, np.uint8)
    for z in zones:
        mask[int(z["y"] * h):int((z["y"] + z["h"]) * h), int(z["x"] * w):int((z["x"] + z["w"]) * w)] = 1
    ink = (gray < 200).astype(np.uint8) * mask
    found = [f for boxes in _cells(ink, w) for f in _questions(boxes, count, least, options)]
    if not found:
        return None
    return [[(x / w, y / h, bw / w, bh / h) for x, y, bw, bh in q] for q in min(found, key=lambda f: f[0])[1]]


def digits(blank, box):
    """填涂考号有几位。数不出来返回 None。"""
    return next((n for n in range(20, 0, -1) if (got := find(blank, [box], n, options=10)) and len(got) == n), None)


@lru_cache(maxsize=64)
def _find(path, zones, count, least):
    return find(imaging.page_image(path), [dict(z) for z in zones], count, least)


def sheet(exam, template, question):
    """这道选择题是不是填涂的。返回 (页码, 每题各选项的框) 或 None。"""
    boxes = template["regions"].get(question["id"])
    if question["type"] != "choice" or not boxes or len({b["page"] for b in boxes}) > 1:
        return None
    page, least = boxes[0]["page"], max(ord(c) - 64 for p in question["points"] for c in p["answer"])
    found = _find(str(exam.dir / "template" / template["pages"][page]["file"]), tuple(tuple(b.items()) for b in boxes), len(question["points"]), least)
    return (page, found) if found else None


def _settle(page, blank, boxes):
    """整页对齐后，每一小块仍会差几个像素。拿印好的格子就地再对一次，返回和空白卡对准了的这一小块。

    返回 (扫描件这一块, 空白卡这一块, 这一块的左上角)。
    """
    h, w = page.shape
    tall, reach = max(b[3] for b in boxes) * h, max(3, round(w / 180))
    x0, y0 = int(min(b[0] for b in boxes) * w - tall), int(min(b[1] for b in boxes) * h - tall)
    x1, y1 = int(max(b[0] + b[2] for b in boxes) * w + tall), int(max(b[1] + b[3] for b in boxes) * h + tall)
    x0, y0, x1, y1 = max(reach, x0), max(reach, y0), min(w - reach, x1), min(h - reach, y1)
    print_ = blank[y0:y1, x0:x1]
    around = page[y0 - reach:y1 + reach, x0 - reach:x1 + reach]
    _, _, _, (dx, dy) = cv2.minMaxLoc(cv2.matchTemplate(around, print_, cv2.TM_CCOEFF_NORMED))
    return around[dy:dy + y1 - y0, dx:dx + x1 - x0], print_, (x0, y0)


def _dark(page, blank, white, box):
    """(这一格比空白卡黑了多少, 旁边的纸比空白卡黑了多少)，0 到 1。

    只比空白卡上本来是白的地方，所以印的字母和边框都不算。旁边的纸用来抵消复印机的灰条纹和阴影。
    """
    x, y, bw, bh = box

    def gain(x0, y0, x1, y1):
        area = slice(max(0, round(y0)), max(1, round(y1))), slice(max(0, round(x0)), max(1, round(x1)))
        keep = white[area] > 0
        return float((blank[area][keep] - page[area][keep]).mean()) / 255 if keep.sum() > 6 else 0.0

    gap = bh * .35
    around = [gain(x, y - gap - bh * .5, x + bw, y - gap), gain(x, y + bh + gap, x + bw, y + bh + gap + bh * .5),
              gain(x - gap - bw * .3, y, x - gap, y + bh), gain(x + bw + gap, y, x + bw + gap + bw * .3, y + bh)]
    return gain(x + bw * .15, y + bh * .15, x + bw * .85, y + bh * .85), float(np.median(around))


def read(page, blank, questions, multiple):
    """返回每题 {"text", "status", "doubt", "box"}。multiple 是每题能不能多选。

    只有涂得清清楚楚的才算数。太浅、没擦干净、单选涂了两个、灰纹太重，都不猜，交给老师。
    同一名学生涂的深浅差不多，所以拿这张卡自己最黑的几格做尺子，铅笔轻的也读得准。
    """
    sheet = np.asarray(page.convert("L"), np.float32)
    clean = np.asarray(blank.convert("L").resize(page.size), np.float32)
    h, w = sheet.shape
    raw = []
    for q in questions:
        part, base, (x0, y0) = _settle(sheet, clean, q)
        white = cv2.erode((base > 200).astype(np.uint8), np.ones((3, 3), np.uint8))
        raw.append([_dark(part, base, white, (b[0] * w - x0, b[1] * h - y0, b[2] * w, b[3] * h)) for b in q])
    dark = [[max(0.0, inside - max(0.0, near)) for inside, near in q] for q in raw]
    flat = np.array([v for q in dark for v in q])
    strong = max(0.14, float(np.median(flat[flat >= flat.max() * 0.5])))
    out = []
    for values, cells, boxes, many in zip(dark, raw, questions, multiple, strict=True):
        full = [i for i, v in enumerate(values) if v >= strong * 0.5]
        faint = [i for i, v in enumerate(values) if max(0.06, strong * 0.15) <= v < strong * 0.5]
        text, doubt = "".join(chr(65 + i) for i in full), ""
        if max(near for _, near in cells) > 0.5:
            doubt = "这一块灰纹太重，看不准"
        elif faint:
            doubt = f"{'、'.join(chr(65 + i) for i in faint)} 有淡淡的痕迹，可能没擦干净，也可能涂得太轻"
        elif len(full) > 1 and not many:
            doubt = f"涂了 {len(full)} 个：{'、'.join(text)}"
        marked = [boxes[i] for i in full] or boxes
        x0, y0 = min(b[0] for b in marked), min(b[1] for b in marked)
        x1, y1 = max(b[0] + b[2] for b in marked), max(b[1] + b[3] for b in marked)
        out.append({"text": text, "status": "unclear" if doubt else "ok" if full else "blank", "doubt": doubt,
                    "box": {"x": round(x0, 5), "y": round(y0, 5), "w": round(x1 - x0, 5), "h": round(y1 - y0, 5), "ink": bool(full)}})
    return out
