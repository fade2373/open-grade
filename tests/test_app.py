"""从接口走完整流程，包括冲突、续跑、导入导出和安全边界。"""
import io
import json
import os
import time
import zipfile

import openpyxl
import pypdfium2 as pdfium
import pytest

from opengrade.demo import DATA

DEMO = json.loads((DATA / "demo.json").read_text("utf-8"))


def state(client, eid):
    return client.get(f"/api/exams/{eid}").json()


def wait(client, eid, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        job = client.get(f"/api/exams/{eid}/job").json()["job"]
        if job["state"] != "running":
            return job
        time.sleep(0.05)
    raise AssertionError("任务超时")


def perfect(body):
    """假模型：让它照抄就抄成 A，让它判就给满分。"""
    content = body["messages"][-1]["content"]
    text = next(c["text"] for c in content if c["type"] == "text")
    points = [json.loads(line) for line in text.splitlines() if line.startswith('{"id"')]
    return 200, json.dumps({"points": [{"id": p["id"], "status": "ok", "text": "A", "score": p.get("levels", [None])[-1], "reason": "对", "doubt": ""} for p in points]})


def use_fake(client, fake, readers=("A", "B"), kind="openai"):
    body = {"profiles": [{"id": "fake", "name": "假", "kind": kind, "base_url": fake.url, "model": "m", "api_key": "sk-secret"}],
            "readers": {r: "fake" if r in readers else None for r in "ABC"}, "concurrency": 4}
    r = client.put("/api/settings", json=body)
    assert r.status_code == 200, r.text
    return r


def decide(client, eid, **kw):
    return client.post(f"/api/exams/{eid}/decisions", json={"items": [{"action": "score", "revision": 0, **kw}]})


@pytest.fixture
def scratch(client):
    """不用内置演示入口，按老师的真实步骤从零建一场考试。"""
    eid = client.post("/api/exams", json={"title": "单元检测"}).json()["id"]
    assert client.put(f"/api/exams/{eid}/rubric", json={"rev": 0, "rubric": DEMO["rubric"]}).status_code == 200
    r = client.post(f"/api/exams/{eid}/template/pages", files={"files": ("卡.pdf", (DATA / "template.pdf").read_bytes())})
    assert len(r.json()["pages"]) == 2
    r = client.put(f"/api/exams/{eid}/template", json={"rev": state(client, eid)["template_rev"], "regions": DEMO["regions"], "masks": DEMO["masks"], "total": DEMO["total"]})
    assert r.status_code == 200, r.text
    src, small = pdfium.PdfDocument((DATA / "scans.pdf").read_bytes()), pdfium.PdfDocument.new()
    small.import_pages(src, list(range(4)))
    buf = io.BytesIO()
    small.save(buf)
    client.post(f"/api/exams/{eid}/scans", files={"files": ("扫描.pdf", buf.getvalue())})
    job = wait(client, eid)
    assert job["state"] == "done" and job["result"] == {"papers": 2, "check": 0}, job
    client.put(f"/api/exams/{eid}/students", json={"students": [{"id": "1", "name": "甲"}, {"id": "2", "name": "乙"}]})
    assert client.post(f"/api/exams/{eid}/assign", json={"mapping": {"P001": "1", "P002": "2"}}).status_code == 200
    return eid


def test_full_flow_with_model(client, scratch, fake):
    eid = scratch
    use_fake(client, fake)
    fake.default = perfect
    assert client.post(f"/api/exams/{eid}/runs/plan", json={"readers": ["A", "B", "C"]}).json()["calls"] == {"A": 12, "B": 12, "C": 0}
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A", "B"]})
    job = wait(client, eid)
    assert (job["state"], job["done"], job["failed"], job["input"]) == ("done", 24, 0, 10 * len(fake.requests))
    first = fake.requests[0]
    assert first["headers"]["Authorization"] == "Bearer sk-secret"
    assert any(c["type"] == "image_url" for c in first["body"]["messages"][-1]["content"])
    assert "甲" not in json.dumps(first["body"], ensure_ascii=False)
    st = state(client, eid)
    assert {c["source"] for k, c in st["cells"].items() if k.split("/")[1].startswith("9")} == {"always"}
    # 选择题模型一律答 A，由程序判分：第 3 题对，第 6 题漏选得 1 分
    assert [st["cells"][f"P001/{i}"]["score"] for i in range(1, 7)] == [0, 0, 2, 0, 0, 1]
    # 再跑一次不重复花钱
    assert client.post(f"/api/exams/{eid}/runs/plan", json={"readers": ["A", "B"]}).json()["calls"] == {"A": 0, "B": 0}
    assert client.post(f"/api/exams/{eid}/finalize").status_code == 409
    for paper in ("P001", "P002"):
        for point, score in (("9.1", 1), ("9.2", 1)):
            assert decide(client, eid, paper=paper, point=point, score=score).status_code == 200
    assert client.post(f"/api/exams/{eid}/finalize").json() == {"version": 1}
    assert client.post(f"/api/exams/{eid}/finalize").json() == {"version": 1}
    assert state(client, eid)["snapshots"][0]["current"]
    decide(client, eid, paper="P001", point="9.1", score=2, revision=1)
    assert not state(client, eid)["snapshots"][0]["current"]                  # 改分后旧定稿失效


def test_second_reading_never_sees_the_answer(client, scratch, fake):
    """一阅看着答案判，二阅先盲抄：模型把“升高”脑补成标准答案时，两边对不上，才轮得到老师来看。"""
    eid, asks = scratch, []
    use_fake(client, fake)
    q = next(q for q in state(client, eid)["rubric"]["questions"] if q["type"] == "fill")
    key = q["points"][0]["answer"]

    def model(body):
        content = body["messages"][-1]["content"]
        text, images = content[0]["text"], len(content) - 1
        asks.append((text, images))
        rows = [json.loads(x) for x in text.splitlines() if x.startswith('{"id"')]
        if "题目" in text and not images and not rows:
            points = json.loads(text)["空"]
            return 200, json.dumps({"points": [{"id": p["id"], "words": ["错的", p["答案"]]} for p in points]})
        seen = "levels" in text and images                 # 看着答案：脑补成标准答案，给满分
        return 200, json.dumps({"points": [{"id": r["id"], "status": "ok", "text": r.get("answer", "x") if seen else "写错的词", "reason": "因为",
                                            "score": r.get("levels", [0])[-1 if seen else 0], "doubt": ""} for r in rows]})
    fake.default = model
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A", "B"], "questions": [q["id"]], "papers": ["P001"]})
    assert wait(client, eid)["failed"] == 0
    c = state(client, eid)["cells"][f"P001/{q['points'][0]['id']}"]
    assert (c["source"], c["score"]) == ("conflict", None)
    assert (c["reads"]["A"]["text"], c["reads"]["B"]["text"]) == (key, "写错的词")
    copying = next(t for t, n in asks if n and "levels" not in t)
    assert f"错的、{key}" in copying and "criterion" not in copying          # 候选词有对有错，不说哪个是答案
    assert any("学生作答" in t and not n for t, n in asks)                    # 判分那步只看抄下来的字


def test_changed_rubric_invalidates_only_that_question(client, scratch, fake):
    eid = scratch
    use_fake(client, fake)
    fake.default = perfect
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A", "B"]})
    wait(client, eid)
    decide(client, eid, paper="P001", point="7.1", score=0)
    st = state(client, eid)
    st["rubric"]["questions"][1]["points"][0]["criterion"] = "新口径"
    client.put(f"/api/exams/{eid}/rubric", json={"rev": st["rubric_rev"], "rubric": st["rubric"]})
    cells = state(client, eid)["cells"]
    assert cells["P002/7.1"]["source"] == "stale" and cells["P002/7.1"]["score"] is None
    assert cells["P001/7.1"]["source"] == "teacher"                           # 教师分不受影响
    assert cells["P002/7.2"]["source"] == "agreed"
    assert client.put(f"/api/exams/{eid}/rubric", json={"rev": st["rubric_rev"], "rubric": st["rubric"]}).status_code == 409


def test_retry_bad_format_and_resume(client, scratch, fake):
    eid = scratch
    use_fake(client, fake)
    bad = (200, "我觉得这题可以给满分")
    fake.script = [(429, "慢一点"), (503, "忙")]
    fake.default = perfect
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A"], "questions": ["7"]})
    assert wait(client, eid)["failed"] == 0                                   # 限流和临时故障自动重试
    fake.default = bad
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A"], "questions": ["8"]})
    job = wait(client, eid)
    assert (job["state"], job["failed"]) == ("done", 2)
    assert "不合格" in fake.requests[-1]["body"]["messages"][-1]["content"][0]["text"]
    assert state(client, eid)["cells"]["P001/8.1"]["score"] is None           # 失败绝不记零分
    fake.default = perfect
    n = len(fake.requests)
    client.post(f"/api/exams/{eid}/runs", json={"readers": ["A"], "questions": ["7", "8"]})
    wait(client, eid)
    assert len(fake.requests) - n == 2                                        # 只补失败的


def test_fatal_error_stops_run(client, scratch, fake):
    use_fake(client, fake)
    fake.default = (401, "bad key")
    client.post(f"/api/exams/{scratch}/runs", json={"readers": ["A", "B"]})
    job = wait(client, scratch)
    assert job["state"] == "error" and "密钥不对" in job["errors"][-1]
    assert len(fake.requests) <= 8


def test_anthropic_protocol(client, scratch, fake):
    use_fake(client, fake, kind="anthropic")
    fake.default = perfect
    client.post(f"/api/exams/{scratch}/runs", json={"readers": ["A"], "questions": ["7"]})
    assert wait(client, scratch)["failed"] == 0
    r = fake.requests[0]
    assert r["path"] == "/v1/messages" and {k.lower(): v for k, v in r["headers"].items()}["x-api-key"] == "sk-secret"
    assert r["body"]["messages"][0]["content"][1]["source"]["media_type"] == "image/jpeg"


def test_key_never_returned_nor_sent_elsewhere(client, fake):
    r = use_fake(client, fake)
    assert "sk-secret" not in r.text and r.json()["profiles"][0]["has_key"]
    p = r.json()["profiles"][0]
    client.put("/api/settings", json={"profiles": [p], "readers": {"A": "fake"}, "concurrency": 4})
    from opengrade import providers
    assert providers.load_settings()["profiles"][0]["api_key"] == "sk-secret"  # 留空等于不改
    assert providers.clean_profile(p | {"base_url": "https://evil.example/v1"}, providers.load_settings()["profiles"][0])["api_key"] == ""
    if os.name == "posix":  # Windows 靠用户目录自身的权限
        assert (providers.home() / "settings.json").stat().st_mode & 0o077 == 0
    assert client.post("/api/settings/models", json={"profile": p}).json() == {"models": ["vision-a", "vision-b"]}


def test_decision_conflict_is_atomic(client, demo_id):
    ok = decide(client, demo_id, paper="P001", point="9.1", score=2)
    assert ok.json()["saved"][0]["revision"] == 1
    assert decide(client, demo_id, paper="P001", point="9.1", score=1).status_code == 409
    batch = {"items": [{"paper": "P002", "point": "9.1", "revision": 0, "action": "score", "score": 1}, {"paper": "P001", "point": "9.1", "revision": 0, "action": "score", "score": 1}]}
    assert client.post(f"/api/exams/{demo_id}/decisions", json=batch).status_code == 409
    assert state(client, demo_id)["cells"]["P002/9.1"]["revision"] == 0        # 一处冲突，整批不写
    for bad in ({"score": 1.5}, {"score": None}, {"point": "nope", "score": 0}, {"action": "zero"}):
        assert decide(client, demo_id, **{"paper": "P003", "point": "9.1", **bad}).status_code == 400
    assert decide(client, demo_id, paper="P001", point="9.1", action="clear", revision=1).status_code == 200
    h = client.get(f"/api/exams/{demo_id}/history", params={"paper": "P001", "point": "9.1"}).json()
    assert [d["action"] for d in h["decisions"]] == ["clear", "score"]


def test_exchange_round_trip(client, demo_id):
    z = zipfile.ZipFile(io.BytesIO(client.get(f"/api/exams/{demo_id}/tasks.zip", params={"reader": "C"}).content))
    tasks = json.loads(z.read("tasks.json"))
    assert {"说明.md", "tasks.json"} < set(z.namelist()) and len(tasks["items"]) == 18
    assert "演示01" not in z.read("tasks.json").decode()
    items = [{"paper": i["paper"], "id": p, "fingerprint": fp, "status": "unclear", "text": "", "score": None, "reason": "", "doubt": "看不清"} for i in tasks["items"] for p, fp in i["fingerprints"].items()]
    items[0] |= {"status": "ok", "text": "x", "score": 2, "reason": "r", "doubt": ""}
    items[1] |= {"fingerprint": "old"}
    body = {"schema": "opengrade-reads-v1", "exam": demo_id, "reader": "C", "model": "agent", "items": items}
    dry = client.post(f"/api/exams/{demo_id}/reads", json=body).json()
    assert (dry["accepted"], dry["rejected"], dry["saved"]) == (len(items) - 1, 1, False)
    key = f"{items[0]['paper']}/{items[0]['id']}"
    assert state(client, demo_id)["cells"][key]["source"] == "conflict"
    client.post(f"/api/exams/{demo_id}/reads?dry_run=false", json=body)
    c = state(client, demo_id)["cells"][key]
    assert (c["source"], c["score"], c["suggest"]) == ("arbitrated", None, 2)     # 仲裁只是建议，仍要老师点头
    assert client.post(f"/api/exams/{demo_id}/reads", json=body | {"exam": "other"}).status_code == 400


def test_exports(client, demo_id):
    r = client.get(f"/api/exams/{demo_id}/export/scores.xlsx")
    book = openpyxl.load_workbook(io.BytesIO(r.content))
    assert book.sheetnames == ["成绩", "题目分析", "逐点明细", "说明"]
    assert book["成绩"]["E2"].value is None and "未定" in book["成绩"]["G2"].value   # 没定完不给总分
    assert client.get(f"/api/exams/{demo_id}/export/overlay.pdf").status_code == 409
    r = client.get(f"/api/exams/{demo_id}/export/overlay.pdf", params={"draft": True, "papers": "P001,P002", "dx": 2})
    doc = pdfium.PdfDocument(r.content)
    assert len(doc) == 4 and [round(x) for x in doc[0].get_size()] == [595, 842]
    assert client.get(f"/api/exams/{demo_id}/export/marked.pdf", params={"draft": True, "papers": "P001"}).status_code == 200


def test_scan_page_count_mismatch_imports_nothing(client, scratch):
    one = (DATA / "template.pdf").read_bytes()
    doc = pdfium.PdfDocument(one)
    doc.del_page(1)
    buf = io.BytesIO()
    doc.save(buf)
    client.post(f"/api/exams/{scratch}/scans", files={"files": ("x.pdf", buf.getvalue())})
    job = wait(client, scratch)
    assert job["state"] == "error" and "每份 2 页" in job["errors"][0]
    assert len(state(client, scratch)["papers"]) == 2


def test_assign_rejects_duplicates(client, scratch):
    assert client.post(f"/api/exams/{scratch}/assign", json={"mapping": {"P001": "2"}}).status_code == 400
    assert client.post(f"/api/exams/{scratch}/assign", json={"mapping": {"P001": "2", "P002": "1"}}).status_code == 200


def test_delete_goes_to_trash(client, demo_id):
    from opengrade.store import home
    client.delete(f"/api/exams/{demo_id}")
    assert client.get(f"/api/exams/{demo_id}").status_code == 404
    assert any(p.name.startswith(demo_id) for p in (home() / "trash").iterdir())


def test_local_only_and_same_origin(client):
    assert client.get("/api/exams", headers={"Host": "evil.example"}).status_code == 403
    assert client.post("/api/demo", headers={"Origin": "https://evil.example"}).status_code == 403
    assert client.get("/api/exams/..%2f..%2fetc").status_code == 404
    assert "default-src 'self'" in client.get("/").headers["content-security-policy"]


def test_lan_mode_needs_token(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from opengrade.app import create_app
    monkeypatch.setenv("OPENGRADE_HOME", str(tmp_path))
    c = TestClient(create_app("s3cret"), base_url="http://192.168.1.5:8765")
    assert c.get("/api/exams").status_code == 401
    assert c.get("/api/exams", headers={"Authorization": "Bearer s3cret"}).status_code == 200
    assert c.get("/?token=s3cret").status_code == 200 and c.get("/api/exams").status_code == 200


def test_annotations_avoid_handwriting(client, demo_id):
    """批注落点不能压住学生的字：落笔处的墨迹占比要接近零。"""
    import numpy as np

    from opengrade import annotate, imaging, merge
    from opengrade.store import Exam
    e = Exam(demo_id)
    st = merge.state(e)
    for paper in st["papers"][:4]:
        images = [imaging.page_image(e.dir / "pages" / g["file"]) for g in paper["pages"]]
        for m in annotate.marks(st, paper, images, ticks=True):
            if m["kind"] in ("text", "cross", "tick"):
                patch = np.asarray(images[m["page"]].convert("L").crop([int(v) for v in m["box"]]))
                assert (patch < 165).mean() < 0.03, (paper["id"], m)
