"""插件：装载、替换、撤回、隔离错误，以及示例插件都能用。"""
import sqlite3
from pathlib import Path

import pytest
from test_app import decide, state, wait

from opengrade import plugin_cli, plugins
from opengrade.store import Exam

EXAMPLES = sorted((Path(__file__).parents[1] / "examples/plugins").glob("*.py"))
HEAD = 'PLUGIN = {"name": "测试", "version": "1", "api": 1}\n'


def install(code, name="t", client=None):
    (plugins.folder() / f"{name}.py").write_text(code, "utf-8")
    return client.put(f"/api/plugins/file:{name}", json={"enabled": True})


def exporters(client):
    return {x["name"]: x["owner"] for x in client.get("/api/exporters").json()}


@pytest.mark.parametrize("path", EXAMPLES, ids=lambda p: p.stem)
def test_examples_pass_check(path, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("OPENGRADE_BACKUP", str(tmp_path / "backup"))
    assert plugin_cli.check(path) == 0, capsys.readouterr().out


def test_scaffold_passes_check(client, capsys):
    plugin_cli.new("我的导出")
    assert plugin_cli.check(plugins.folder() / "我的导出.py") == 0, capsys.readouterr().out


def test_not_run_until_enabled_and_survives_restart(client, demo_id):
    from fastapi.testclient import TestClient

    from opengrade.app import create_app
    (plugins.folder() / "t.py").write_text(HEAD + 'def setup(og):\n    og.exporter("n.txt", "份数")(lambda ctx: str(len(ctx.state["papers"])))\n', "utf-8")
    assert client.get("/api/plugins").json()["plugins"][0]["enabled"] is False and "n.txt" not in exporters(client)
    assert client.put("/api/plugins/file:t", json={"enabled": True}).status_code == 200
    assert client.get(f"/api/exams/{demo_id}/export/n.txt").content.decode("utf-8-sig") == "12"
    plugins.disable("file:t")
    with TestClient(create_app(), base_url="http://127.0.0.1:8765") as again:
        assert "n.txt" in exporters(again)
        again.put("/api/plugins/file:t", json={"enabled": False})
        assert "n.txt" not in exporters(again)


def test_replace_builtin_and_restore(client, demo_id):
    clash = HEAD + 'def setup(og):\n    og.exporter("scores.csv", "新", "text/csv")(lambda ctx: "mine")\n'
    r = install(clash, client=client)
    assert r.status_code == 400 and "replace=True" in r.json()["error"]         # 不能悄悄顶掉内置功能
    assert install(clash.replace('"text/csv")', '"text/csv", replace=True)'), client=client).status_code == 200
    assert client.get(f"/api/exams/{demo_id}/export/scores.csv").text.endswith("mine")
    client.put("/api/plugins/file:t", json={"enabled": False})
    assert exporters(client)["scores.csv"] == "内置" and "试卷" in client.get(f"/api/exams/{demo_id}/export/scores.csv").text


@pytest.mark.parametrize("code,word", [
    ("1/0", "ZeroDivisionError"), ("x = 1", "setup"), (HEAD.replace('"api": 1', '"api": 99') + "def setup(og): pass", "接口 99"),
    (HEAD + 'def setup(og):\n    og.exporter("a.txt", "A")(lambda c: "")\n    raise RuntimeError("半路坏了")', "半路坏了")])
def test_broken_plugin_leaves_nothing_behind(client, code, word):
    r = install(code, client=client)
    assert r.status_code == 400 and word in r.json()["error"]
    assert "a.txt" not in exporters(client) and client.get("/api/health").status_code == 200
    assert client.get("/api/plugins").json()["plugins"][0]["enabled"] is False


def test_plugin_judge_goes_through_same_checks(client, demo_id):
    code = HEAD + '''
def setup(og):
    @og.judge("j", "判读器")
    def judge(ctx, paper, question, points, image):
        score = 99 if paper["id"] == "P002" else points[0]["max"]
        return [{"id": p["id"], "status": "ok", "text": "x", "score": score, "reason": "r"} for p in points]
'''
    install(code, client=client)
    s = client.get("/api/settings").json()
    assert s["judges"][0]["id"] == "plugin:j"
    client.put("/api/settings", json={"profiles": [], "readers": {"A": "plugin:j"}, "concurrency": 2})
    client.post(f"/api/exams/{demo_id}/runs", json={"readers": ["A"], "questions": ["11"], "sample": 2, "force": True})
    job = wait(client, demo_id)
    assert job["failed"] == 1 and "给分档" in job["errors"][0]                   # 插件给出非法分数一样被拦
    assert state(client, demo_id)["cells"]["P001/11.1"]["reads"]["A"]["model"] == "判读器"


def test_plugin_identifier(client, demo_id):
    install(HEAD + 'def setup(og):\n    og.identifier("qr", "扫码")(lambda ctx, paper: f"{paper[\'seq\']:02d}")\n', client=client)
    assert "qr" in [x["name"] for x in client.get(f"/api/exams/{demo_id}/identifiers").json()]
    client.post(f"/api/exams/{demo_id}/identify", json={"method": "qr", "everyone": True})
    assert all(f["same"] for f in wait(client, demo_id)["result"]["found"])


def test_event_error_never_breaks_grading(client, demo_id):
    install(HEAD + 'def setup(og):\n    @og.on("decisions.saved")\n    def f(exam, items):\n        raise OSError("磁盘满了")\n', client=client)
    assert decide(client, demo_id, paper="P001", point="9.1", score=2).status_code == 200
    plugins.flush()
    assert "磁盘满了" in client.get("/api/plugins").json()["plugins"][0]["error"]


def test_description_is_read_without_running_code(client, tmp_path):
    flag = tmp_path / "ran"
    (plugins.folder() / "t.py").write_text(HEAD.replace('"测试"', '"先看说明"') + f"open({str(flag)!r}, 'w').close()\ndef setup(og): pass\n", "utf-8")
    assert client.get("/api/plugins").json()["plugins"][0]["name"] == "先看说明"
    assert not flag.exists()


def test_plugin_cannot_touch_merge_rules():
    assert not {"merge", "decision"} & set(plugins.KINDS)


def test_database_upgrade_backs_up_and_refuses_newer(client, demo_id, monkeypatch):
    from opengrade import store
    db = Exam(demo_id).dir / "exam.db"
    monkeypatch.setattr(store, "SCHEMA_VERSION", 2)
    monkeypatch.setattr(store, "MIGRATIONS", {1: lambda c: c.execute("ALTER TABLE students ADD COLUMN extra TEXT")})
    assert len(Exam(demo_id).papers()) == 12 and db.with_name("exam.v1.bak.db").is_file()
    with sqlite3.connect(db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == 2
    conn.close()
    monkeypatch.setattr(store, "SCHEMA_VERSION", 1)
    with pytest.raises(ValueError, match="更新版本"):
        Exam(demo_id)
