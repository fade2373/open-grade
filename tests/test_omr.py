"""填涂识别：几种常见的卡，涂得轻重不一、歪一点、有擦痕。"""
import random

import numpy as np
import pytest
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from opengrade import omr

W, H = 1654, 2339
ZONE = [{"page": 0, "x": .05, "y": .1, "w": .9, "h": .3}]


def card(kind, count, options=4):
    """画一张空白卡，返回 (图, 每题每格的像素框)。"""
    img = Image.new("RGB", (W, H), "white")
    d, font, cells = ImageDraw.Draw(img), ImageFont.load_default(size=20), []
    for n in range(count):
        if kind == "down":       # 题号在上，选项竖排
            x, y = 200 + n * 62, 330
            d.text((x + 6, y - 40), str(n + 1), fill="black", font=font)
            boxes = [(x, y + k * 42, x + 40, y + k * 42 + 24) for k in range(options)]
        else:                    # 一块 5 题，从左到右排
            x, y = 180 + n // 5 % 4 * 350, 300 + n // 20 * 300 + n % 5 * 46
            d.text((x - 46, y), f"{n + 1}", fill="black", font=font)
            boxes = [(x + k * 62, y, x + k * 62 + 40, y + 24) for k in range(options)]
        for k, b in enumerate(boxes):
            if kind == "bracket":
                d.text((b[0], b[1] - 4), f"[ {chr(65 + k)} ]", fill="black", font=ImageFont.load_default(size=22))
            else:
                (d.ellipse if kind == "oval" else d.rectangle)(b, outline="black", width=2)
                d.text((b[0] + 13, b[1]), chr(65 + k), fill="black", font=font)
        cells.append(boxes)
    return img, cells


def fill(img, box, level, rng):
    """铅笔是叠在印刷字上的：只会更黑，不会把字盖没。"""
    x0, y0, x1, y1 = box
    area = (x0 + rng.randint(-2, 4), y0 + rng.randint(0, 3), x1 + rng.randint(-4, 2), y1 + rng.randint(-3, 1))
    img.paste(ImageChops.multiply(img.crop(area), Image.new("RGB", (area[2] - area[0], area[3] - area[1]), (round(255 * (1 - level)),) * 3)), area)


def scan(img, rng):
    shift = Image.new("RGB", img.size, "white")
    shift.paste(img, (rng.randint(-3, 3), rng.randint(-3, 3)))
    a = np.asarray(shift.filter(ImageFilter.GaussianBlur(.8)), np.float32) * .96 + np.random.default_rng(rng.randint(0, 999)).normal(0, 7, (H, W, 1))
    return Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))


@pytest.mark.parametrize("kind,count,options", [("rect", 20, 4), ("rect", 35, 4), ("oval", 12, 4), ("bracket", 15, 4), ("down", 20, 4), ("rect", 10, 3), ("rect", 15, 7)])
def test_reads_common_cards(kind, count, options):
    blank, cells = card(kind, count, options) if options < 6 else card(kind, 5, options)
    count = len(cells)
    found = omr.find(blank, ZONE, count)
    assert found and [len(q) for q in found] == [options] * count
    rng = random.Random(7)
    for level in (.95, .45):                     # 涂得重的和涂得轻的学生
        img, want = blank.copy(), []
        for q in cells:
            picks = rng.sample(range(options), rng.choice([0, 1, 1, 1, 2]))
            want.append("".join(chr(65 + k) for k in sorted(picks)))
            for k in picks:
                fill(img, q[k], level * rng.uniform(.85, 1), rng)
        got = omr.read(scan(img, rng), blank, found, [True] * count)
        assert [g["text"] for g in got] == want, (kind, level)
        assert all(not g["doubt"] for g in got)


def test_universal_card_with_spare_questions():
    """通用卡印了 20 题，这次只用 12 题。"""
    blank, cells = card("down", 20)
    found = omr.find(blank, ZONE, 12, least=4)
    assert len(found) == 12 and abs(found[11][0][0] * W - cells[11][0][0]) < 3


def test_toner_stripes_are_not_pencil():
    blank, cells = card("rect", 20)
    rng, img = random.Random(5), blank.copy()
    for q in cells:
        fill(img, q[2], .8, rng)
    a = np.asarray(img, np.float32)
    a[330:420] *= .62                                # 复印机的灰条纹横着压过几题
    got = omr.read(scan(Image.fromarray(a.astype(np.uint8)), rng), blank, omr.find(blank, ZONE, 20), [False] * 20)
    assert [g["text"] for g in got] == ["C"] * 20


def test_erasures_and_double_marks_go_to_the_teacher():
    blank, cells = card("rect", 20)
    rng, img = random.Random(3), blank.copy()
    for q in cells:
        fill(img, q[1], .9, rng)
    fill(img, cells[4][3], .32, rng)             # 没擦干净
    fill(img, cells[9][0], .9, rng)              # 单选涂了两个
    got = omr.read(scan(img, rng), blank, omr.find(blank, ZONE, 20), [False] * 20)
    assert [i for i, g in enumerate(got) if g["doubt"]] == [4, 9]
    assert got[9]["status"] == "unclear" and got[0]["text"] == "B" and got[0]["box"]["ink"]


def test_written_answer_table_is_not_a_bubble_card():
    import json

    from opengrade import imaging
    from opengrade.demo import DATA
    demo = json.loads((DATA / "demo.json").read_text("utf-8"))
    page = next(imaging.pages_of("卡.pdf", (DATA / "template.pdf").read_bytes()))[0]
    assert omr.find(page, demo["regions"]["选择题"], 6) is None
