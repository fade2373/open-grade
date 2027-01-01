"""批注定位：圈要落在学生笔迹上，找不到就不乱圈。"""
import json

import numpy as np
import pytest
from PIL import Image, ImageDraw

from opengrade import annotate, grading, imaging
from opengrade import rubric as rb

SIZE = (1200, 1600)


@pytest.fixture
def pair(tmp_path):
    """空白卡上有一行印刷字；学生在 (500–620, 800–850) 写了答案，在 (900, 805) 另有一处。"""
    blank = Image.new("RGB", SIZE, "white")
    ImageDraw.Draw(blank).rectangle((100, 800, 400, 840), fill="black")
    page = Image.new("RGB", SIZE, "white")
    d = ImageDraw.Draw(page)
    d.rectangle((101, 801, 401, 841), fill="black")
    for x in range(500, 620, 24):
        d.line((x, 800, x + 14, 850), fill=(30, 40, 110), width=5)
    d.ellipse((900, 805, 940, 845), outline=(30, 40, 110), width=5)
    for name, img in (("t.png", blank), ("p.png", page)):
        img.save(tmp_path / name)
    return annotate.handwriting(str(tmp_path / "p.png"), str(tmp_path / "t.png"))


def spot(x0, y0, x1, y1):
    return {"page": 0, "x": x0 / SIZE[0], "y": y0 / SIZE[1], "w": (x1 - x0) / SIZE[0], "h": (y1 - y0) / SIZE[1]}


def test_handwriting_ignores_print(pair):
    assert pair[790:860, 90:410].sum() == 0
    assert pair[790:860, 490:640].sum() > 500


@pytest.mark.parametrize("rough", [(470, 780, 650, 870), (515, 790, 640, 845), (480, 805, 600, 880)])
def test_snap_tightens_rough_box(pair, rough):
    got = annotate.snap(pair, spot(*rough))
    px = [got["x"] * 1200, got["y"] * 1600, (got["x"] + got["w"]) * 1200, (got["y"] + got["h"]) * 1600]
    assert got["ink"] and np.allclose(px, [498, 798, 613, 852], atol=8)


def test_snap_finds_nothing_on_print_or_blank(pair):
    assert not annotate.snap(pair, spot(150, 790, 350, 850))["ink"]
    assert not annotate.snap(pair, spot(500, 1200, 620, 1260))["ink"]


def test_to_page_matches_crop(tmp_path):
    """题图坐标换回整页，要和 imaging.crop 切出来的像素一致，包括两块拼接的题。"""
    img = Image.new("RGB", SIZE, "white")
    img.paste("black", (300, 1000, 340, 1030))
    img.save(tmp_path / "p.png")
    boxes = [spot(100, 200, 900, 400), spot(200, 900, 800, 1100)]
    sheet = np.asarray(imaging.crop([tmp_path / "p.png"], boxes).convert("L"))
    ys, xs = np.where(sheet < 100)
    h, w = sheet.shape
    got = annotate.to_page(boxes, [SIZE], [xs.min() / w, ys.min() / h, (xs.max() + 1) / w, (ys.max() + 1) / h])
    assert np.allclose([got["x"] * 1200, got["y"] * 1600, got["w"] * 1200, got["h"] * 1600], [300, 1000, 40, 30], atol=1)


@pytest.mark.parametrize("raw,expected", [
    ([100, 200, 300, 400], [0.1, 0.2, 0.3, 0.4]), ([0.1, 0.2, 0.3, 0.4], [0.1, 0.2, 0.3, 0.4]),
    ([300, 200, 100, 400], None), ("x", None), (None, None), ([1, 2, 3], None), ([0, 0, 5000, 10], None)])
def test_bad_position_never_fails_grading(raw, expected):
    q = rb.normalize({"questions": [{"id": "1", "points": [{"id": "1", "max": 2, "answer": "x"}]}]})["questions"][0]
    row = grading.check_read(q, q["points"][0], {"id": "1", "status": "ok", "text": "x", "score": 2, "reason": "对", "box": raw})
    assert row["score"] == 2 and row["box"] == expected


def test_demo_marks(client, demo_id):
    st = client.get(f"/api/exams/{demo_id}").json()
    cells = {k: c for k, c in st["cells"].items() if c["reads"]["A"]["text"] and not k.split("/")[1].startswith("9")}
    assert all(c["mark"] and c["mark"]["ink"] for c in cells.values())                # 写了字的都定位到了笔迹
    assert "演示" not in json.dumps([c["mark"] for c in st["cells"].values()], ensure_ascii=False)
    box = {"page": 0, "x": 0.2, "y": 0.5, "w": 0.1, "h": 0.05}
    mark = client.post(f"/api/exams/{demo_id}/marks", json={"paper": "P001", "point": "7.1", "box": box}).json()["mark"]
    assert mark["by"] == "teacher" and mark["x"] == 0.2
    assert client.post(f"/api/exams/{demo_id}/marks", json={"paper": "P001", "point": "7.1", "box": None}).json()["mark"]["by"] == "ai"
    assert client.post(f"/api/exams/{demo_id}/marks", json={"paper": "P001", "point": "7.1", "box": box | {"x": 2}}).status_code == 400
    assert client.get(f"/api/exams/{demo_id}/papers/P001/marked/0.jpg").headers["content-type"] == "image/jpeg"


def test_exporter_plugin(client, demo_id):
    from opengrade.exporters import EXPORTERS, exporter
    try:
        @exporter("count.txt", "份数", "text/plain")
        def count(exam, st, opt):
            return str(len(st["papers"])).encode()
        assert "count.txt" in [x["name"] for x in client.get("/api/exporters").json()]
        assert client.get(f"/api/exams/{demo_id}/export/count.txt").content == b"12"
    finally:
        EXPORTERS.pop("count.txt")
    assert client.get(f"/api/exams/{demo_id}/export/nope").status_code == 404
