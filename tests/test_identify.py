"""把试卷对到学生：匹配规则、填涂识别，以及哪些东西会发出去。"""
import json

import pytest
from PIL import Image, ImageDraw
from test_app import state, use_fake, wait

from opengrade import identify

ROSTER = [{"id": "0101", "name": "林小满"}, {"id": "0102", "name": "林小曼"}, {"id": "0113", "name": "周一帆"}, {"id": "0114", "name": "陈思"}, {"id": "0115", "name": "陈思"}]


@pytest.mark.parametrize("text,sid,level", [
    ("0101", "0101", "sure"), ("101", "0101", "sure"), ("01 13", "0113", "sure"), ("?113", "0113", "maybe"),
    ("01?1", "0101", "maybe"), ("011?", None, "none"), ("9999", None, "none"), ("????", None, "none"), ("", None, "none")])
def test_match_number(text, sid, level):
    assert identify.match_number(text, ROSTER)[:2] == (sid, level)


@pytest.mark.parametrize("text,sid,level", [
    ("周一帆", "0113", "sure"), ("周 一 帆", "0113", "sure"), ("周一凡", "0113", "maybe"), ("林小满", "0101", "sure"),
    ("林小？".replace("？", "?"), None, "none"), ("陈思", None, "none"), ("王大力", None, "none"), ("", None, "none")])
def test_match_name(text, sid, level):
    assert identify.match_name(text, ROSTER)[:2] == (sid, level)


def test_same_student_twice_is_left_to_teacher():
    papers = [{"id": p, "student_id": s} for p, s in (("P1", None), ("P2", None), ("P3", "0113"), ("P4", "0114"))]
    found = [{"paper": p, "student_id": s, "level": "sure", "note": ""} for p, s in (("P1", "0101"), ("P2", "0101"), ("P4", "0114"))]
    got = {f["paper"]: f for f in identify.settle(found, papers)}
    assert got["P1"]["level"] == got["P2"]["level"] == "maybe" and got["P4"]["same"]
    clash = identify.settle([{"paper": "P1", "student_id": "0113", "level": "sure", "note": ""}], papers)
    assert clash[0]["level"] == "maybe" and "P3" in clash[0]["note"]


def test_bubbles_blank_double_and_pencil():
    size = (400, 1000)
    blank = Image.new("L", size, 255)
    d = ImageDraw.Draw(blank)
    for c in range(4):
        for r in range(10):
            d.rectangle((c * 100 + 15, r * 100 + 25, c * 100 + 85, r * 100 + 75), outline=60, width=4)
            d.text((c * 100 + 45, r * 100 + 42), str(r), fill=60)
    page = blank.copy()
    d = ImageDraw.Draw(page)
    for c, r, tone in ((0, 7, 40), (1, 3, 130), (2, 1, 50), (2, 5, 60)):   # 第 2 位是浅铅笔，第 3 位涂了两个，第 4 位没涂
        d.rectangle((c * 100 + 18, r * 100 + 28, c * 100 + 82, r * 100 + 72), fill=tone)
    assert identify.read_bubbles(page, blank, {"page": 0, "x": 0, "y": 0, "w": 1, "h": 1}, 4) == "73??"


def test_bubble_flow_is_only_a_suggestion(client, demo_id):
    client.post(f"/api/exams/{demo_id}/assign", json={"mapping": {"P001": "02", "P002": "01"}})  # 故意对反
    r = client.post(f"/api/exams/{demo_id}/identify", json={"method": "bubble", "everyone": True})
    assert r.status_code == 200, r.text
    found = {f["paper"]: f for f in wait(client, demo_id)["result"]["found"]}
    assert [f["student_id"] for f in found.values()] == [f"{i:02d}" for i in range(1, 13)]
    assert not found["P001"]["same"] and found["P003"]["same"]                 # 能查出对错的
    assert state(client, demo_id)["papers"][0]["student_id"] == "02"            # 没确认前不改
    assert client.post(f"/api/exams/{demo_id}/identify", json={"method": "bubble"}).status_code == 400


def test_name_reading_never_sends_roster(client, demo_id, fake):
    use_fake(client, fake)
    client.put(f"/api/exams/{demo_id}/students", json={"students": [{"id": f"{i:02d}", "name": f"机密姓名{i:02d}"} for i in range(1, 13)]})
    client.post(f"/api/exams/{demo_id}/assign", json={"mapping": {"P001": None}})
    fake.default = (200, '{"text":"机密姓名01"}')
    assert client.post(f"/api/exams/{demo_id}/identify", json={"method": "name", "profile_id": "fake"}).status_code == 200
    job = wait(client, demo_id)
    assert job["result"]["found"][0]["student_id"] == "01" and len(fake.requests) == 1
    sent = json.dumps(fake.requests[0]["body"], ensure_ascii=False)
    assert "机密姓名" not in sent and len(sent) < 120_000                       # 只有一小块图，没有名单


def test_number_area_masked_when_grading(client, demo_id):
    from opengrade import grading, merge
    from opengrade.store import Exam
    e = Exam(demo_id)
    st = merge.state(e)
    t = st["template"] | {"number": {"page": 0, "x": 0.1, "y": 0.52, "w": 0.3, "h": 0.05, "kind": "write", "digits": 4}}
    img = grading.question_image(e, t, st["papers"][0], st["rubric"]["questions"][1])
    assert img.getpixel((img.width // 4, img.height // 2)) == (225, 225, 225)
