"""AI 帮忙起草的几步：读 Word 答案、整理评分标准、在答题卡上圈题。"""
import io
import json
import zipfile

import pytest
from PIL import Image

from opengrade import drafting, imaging, layout, providers, reading, word
from opengrade import rubric as rb
from opengrade.demo import DATA

NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math" '
      'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"')


def docx(body, image=b""):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document {NS}><w:body>{body}</w:body></w:document>')
        z.writestr("word/_rels/document.xml.rels", '<Relationships><Relationship Id="p1" Target="media/a.png"/></Relationships>')
        z.writestr("word/media/a.png", image)
    return buf.getvalue()


def test_word_text_tables_formulas_and_pictures():
    png = io.BytesIO()
    Image.new("RGBA", (40, 20), (255, 0, 0, 128)).save(png, "PNG")
    run = "<w:r><w:t>{}</w:t></w:r>"
    text, images = word.read("答案.docx", docx(
        f"<w:p>{run.format('13. 液化')}<w:del>{run.format('汽化')}</w:del></w:p>"
        f"<w:tbl><w:tr><w:tc><w:p>{run.format('1')}</w:p></w:tc><w:tc><w:p>{run.format('C')}</w:p></w:tc></w:tr></w:tbl>"
        "<w:p><m:oMath><m:r><m:t>v=</m:t></m:r><m:f><m:num><m:r><m:t>s</m:t></m:r></m:num><m:den><m:r><m:t>t</m:t></m:r></m:den></m:f></m:oMath></w:p>"
        '<w:p><w:r><w:drawing><a:blip r:embed="p1"/></w:drawing></w:r></w:p>', png.getvalue()))
    assert text.splitlines() == ["13. 液化", "1 | C", "v=(s)/(t)", "[图1]"]
    assert images[0].size == (40, 20) and images[0].mode == "RGB"
    with pytest.raises(word.WordError):
        word.read("坏的.docx", b"not a zip")


def test_word_answer_upload(client, fake):
    from test_app import use_fake
    use_fake(client, fake)
    fake.default = (200, json.dumps({"questions": [{"id": "1", "type": "fill", "full": 4, "points": [{"id": "1.1", "max": 1, "answer": "液化"}]}]}))
    r = client.post("/api/rubric/draft", data={"profile_id": "fake"}, files={"files": ("答案.docx", docx("<w:p><w:r><w:t>1. 液化</w:t></w:r></w:p>"))})
    assert r.json()["stated"] == {"1": 4}                    # 材料写 4 分，AI 只凑出 1 分，要提醒老师
    assert "1. 液化" in json.dumps(fake.requests[0]["body"], ensure_ascii=False)
    with pytest.raises(imaging.ImageError, match="Word"):
        list(imaging.pages_of("扫描.docx", b""))


def test_choices_drafted_one_by_one_become_one_group():
    def q(i, kind="choice", answer="A"):
        return {"id": str(i), "type": kind, "points": [{"id": f"{i}.1", "max": 2, "answer": answer}]}
    out = rb.group_choices(rb.normalize({"questions": [q(1), q(2, answer="BD"), q(3, "fill"), q(4)]}), "选择题")
    rich = rb.group_choices(rb.normalize({"questions": [q(1) | {"stem": "光源是哪个"}, q(2)]}), "选择题")["questions"][0]["points"][0]
    assert "光源是哪个" in rich["criterion"]                  # 合成一组后题干还在，讲评才有东西可讲
    assert [(x["id"], [p["id"] for p in x["points"]]) for x in out["questions"]] == [("选择题", ["1", "2"]), ("3", ["3.1"]), ("4", ["4"])]


def test_boxes_come_from_page_layout_not_from_ai_coordinates(monkeypatch):
    """AI 只报编号，位置由版面分析算：框要包住那一行，也不能盖到上下题。"""
    demo = json.loads((DATA / "demo.json").read_text("utf-8"))
    pages = [img for img, _ in imaging.pages_of("卡.pdf", (DATA / "template.pdf").read_bytes())]
    marks = [layout.blocks(p) for p in pages]

    def inside(mark, box):
        cx, cy = (mark[0] + mark[2]) / 2, (mark[1] + mark[3]) / 2
        return box["x"] <= cx <= box["x"] + box["w"] and box["y"] <= cy <= box["y"] + box["h"]

    answer = []
    for n, q in enumerate(demo["rubric"]["questions"], 1):
        for box in demo["regions"][q["id"]]:
            answer.append({"id": f"T{n}", "page": box["page"], "marks": [k for k, m in marks[box["page"]].items() if inside(m, box)]})
    assert all(r["marks"] for r in answer)
    monkeypatch.setattr(providers, "chat", lambda *a, **k: (json.dumps({"regions": answer + [{"id": "T99", "page": 0, "marks": ["1"]}]}), {"input": 1, "output": 1}))
    got = drafting.draft_regions({}, demo["rubric"], pages)["regions"]
    assert set(got) == set(demo["regions"])
    for qid, want in demo["regions"].items():
        for a, b in zip(got[qid], want, strict=True):
            top, bottom = max(a["y"], b["y"]), min(a["y"] + a["h"], b["y"] + b["h"])
            assert bottom - top > 0.6 * min(a["h"], b["h"]), (qid, a, b)
    boxes = [b for bs in got.values() for b in bs]
    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a["page"] == b["page"]:
                assert min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]) < .005 or min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]) < .005


@pytest.mark.parametrize("text,score,reason,doubt", [
    ("液化", 0, "不对", "写的和答案一样，却没给满分"), ("25", 1, "与答案不符，不得分。", "理由说不得分，却给了分"), ("25", 0, "与答案不符，不得分", "")])
def test_contradictions_go_to_the_teacher(text, score, reason, doubt):
    q = {"id": "1", "type": "fill"}
    p = {"id": "1", "max": 1, "levels": [0, 1], "answer": "液化"}
    assert reading.check_read(q, p, {"status": "ok", "text": text, "score": score, "reason": reason})["doubt"] == doubt


def test_blanks_are_counted_on_the_sheet_not_guessed():
    """第几个空就是第几条横线（第几个答案格）；数目对不上时不硬凑。"""
    demo = json.loads((DATA / "demo.json").read_text("utf-8"))
    pages = [img for img, _ in imaging.pages_of("卡.pdf", (DATA / "template.pdf").read_bytes())]
    for q in demo["rubric"]["questions"]:
        zones = demo["regions"][q["id"]]
        found = layout.slots(pages[zones[0]["page"]], zones, len(q["points"]))
        if q["type"] in ("choice", "fill"):
            assert len(found) == len(q["points"])
            z = zones[0]
            assert all(z["x"] - .01 <= b[0] < b[2] <= z["x"] + z["w"] + .01 for b in found)
            assert found == sorted(found, key=lambda b: (round(b[3] * 50), b[0]))
        elif q["type"] == "open":
            assert found is None
