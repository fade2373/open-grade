"""课堂讲评页：离线、匿名、数字由程序算、学生内容不会变成代码。"""
import json
import re

import pytest
from test_app import use_fake

from opengrade import api, lesson
from opengrade import rubric as rb
from opengrade.store import Exam


@pytest.fixture
def done(client, demo_id):
    """全部定完分的演示考试，姓名换成好认的。"""
    client.put(f"/api/exams/{demo_id}/students", json={"students": [{"id": f"{i:02d}", "name": f"机密姓名{i:02d}"} for i in range(1, 13)]})
    e = Exam(demo_id)
    st = client.get(f"/api/exams/{demo_id}").json()
    e.decide([{"paper": k.split("/")[0], "point": k.split("/")[1], "revision": 0, "action": "score", "score": c["suggest"] or 0}
              for k, c in st["cells"].items() if c["score"] is None], {p["id"]: p["levels"] for _, p in rb.iter_points(st["rubric"])})
    return demo_id


def html(client, eid, **q):
    r = client.get(f"/api/exams/{eid}/export/lesson.html", params=q)
    assert r.status_code == 200, r.text
    return r.content.decode()


def data(text):
    return json.loads(re.search(r"const D = (\{.*?\}), tr = ", text, re.S)[1])


def test_class_version_is_anonymous_and_offline(client, done):
    text = html(client, done)
    assert "机密姓名" not in text and "P001" not in text
    assert not re.search(r"(src|href)=[\"']?https?:|@import|fetch\(", text)
    d = data(text)
    assert d["rows"] == [] and all("names" not in p for p in d["points"])
    assert any(g["img"] for p in d["points"] for g in p["groups"])
    assert not any(g["img"] for p in data(html(client, done, ink=False))["points"] for g in p["groups"])


def test_teacher_version_has_names_and_right_numbers(client, done):
    d = data(html(client, done, names=True))
    rates = {p["id"]: p for p in client.get(f"/api/exams/{done}/results").json()["points"]}
    assert len(d["rows"]) == 12
    for p in d["points"]:
        assert p["rate"] == rates[p["id"]]["rate"] < lesson.WEAK and p["lost"] == len(p["names"]) == 12 - rates[p["id"]]["full"]


def test_pending_scores_block_export(client, demo_id):
    assert client.get(f"/api/exams/{demo_id}/export/lesson.html").status_code == 409


def test_student_text_cannot_become_code(client, done):
    e = Exam(done)
    evil = "</script><script>alert(1)</script>"
    with e.db(write=True) as db:
        db.execute("UPDATE reads SET text=? || paper WHERE point='11.1'", (evil,))
    text = html(client, done)
    assert evil not in text and text.count("</script>") == 1
    assert any(g["text"].startswith(evil) for p in data(text)["points"] for g in p["groups"])
    r = client.get(f"/api/exams/{done}/export/lesson.html", params={"inline": True})
    assert "sandbox allow-scripts" in r.headers["content-security-policy"] and "allow-same-origin" not in r.headers["content-security-policy"]


def test_ai_gets_no_names_and_cannot_write_numbers(client, done, fake):
    use_fake(client, fake)
    weak = lesson.weak_points(api.Ctx(Exam(done)), ink=False)
    fake.default = (200, json.dumps({"overall": "分清液化和凝固。有 90% 的人错了。", "points": [
        {"id": weak[0]["id"], "why": "把两个概念弄混了。", "teach": "拿冰水杯让大家摸一摸。"}, {"id": "不存在", "why": "x", "teach": "y"}]}))
    r = client.post(f"/api/exams/{done}/lesson?profile_id=fake")
    assert r.status_code == 200 and r.json()["points"] == 1
    sent = json.dumps(fake.requests[0]["body"], ensure_ascii=False)
    assert "机密姓名" not in sent and "P00" not in sent and "image_url" not in sent
    d = data(html(client, done))
    assert d["overall"] == "分清液化和凝固。" and d["points"][0]["teach"].startswith("拿冰水杯")
    fake.default = (200, "我觉得都挺好")
    assert client.post(f"/api/exams/{done}/lesson?profile_id=fake").status_code == 400
    assert data(html(client, done))["overall"] == "分清液化和凝固。"                 # 失败不覆盖已有的


def test_agent_can_write_notes_without_a_key(client, done):
    got = client.get(f"/api/exams/{done}/lesson").json()
    assert "机密姓名" not in json.dumps(got, ensure_ascii=False) and "why" in got["guide"]
    pid = got["material"][0]["id"]
    assert client.put(f"/api/exams/{done}/lesson", json={"overall": "抓住关键词", "points": [{"id": pid, "why": "没看清题", "teach": "圈出关键词"}]}).json() == {"points": 1}
    assert data(html(client, done))["points"][0]["teach"] == "圈出关键词"
    assert client.put(f"/api/exams/{done}/lesson", json={"points": []}).status_code == 400


def test_score_bands_cover_everyone():
    for full in (1, 4, 10, 32, 37, 100, 120, 150, 1000):
        scores = [0, full / 2, full * .99, full]
        bands = lesson._bins(scores, full)
        assert len(bands) <= 10 and sum(b["n"] for b in bands) == 4 and bands[-1]["n"] >= 1
    assert [b["label"] for b in lesson._bins([], 100)][-1] == "90–100"
