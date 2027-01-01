import json
import os
import shutil
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("OPENGRADE_HOME", str(tmp_path / "data"))
    from opengrade.app import create_app
    with TestClient(create_app(), base_url="http://127.0.0.1:8765") as c:
        yield c


@pytest.fixture(autouse=True)
def clean_plugins():
    yield
    from opengrade import plugins
    for pid in list(plugins._loaded):
        plugins.disable(pid)


@pytest.fixture
def demo_id(client, demo_master):
    """复制一份现成的演示考试，比每个测试都重建快得多。"""
    from opengrade.store import home
    shutil.copytree(demo_master, home() / "exams" / demo_master.name)
    return demo_master.name


@pytest.fixture(scope="session")
def demo_master(tmp_path_factory):
    from opengrade import demo
    before = os.environ.get("OPENGRADE_HOME")
    os.environ["OPENGRADE_HOME"] = str(tmp_path_factory.mktemp("master"))
    try:
        return demo.create().dir
    finally:
        os.environ.pop("OPENGRADE_HOME") if before is None else os.environ.update(OPENGRADE_HOME=before)


class FakeModel:
    """本机假模型：走真实 HTTP，按 script 依次返回，用完后一直用 default。"""

    def __init__(self):
        self.requests, self.script, self.default, self.lock = [], [], None, threading.Lock()
        fake = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send(200, {"data": [{"id": "vision-b"}, {"id": "vision-a"}]})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                with fake.lock:
                    fake.requests.append({"path": self.path, "headers": dict(self.headers), "body": body})
                    step = fake.script.pop(0) if fake.script else fake.default
                if callable(step):
                    step = step(body)
                status, text = step
                if status != 200:
                    return self.send(status, {"error": {"message": text}})
                if self.path.endswith("/messages"):
                    return self.send(200, {"content": [{"type": "text", "text": text}], "stop_reason": "end_turn", "usage": {"input_tokens": 10, "output_tokens": 5}})
                self.send(200, {"choices": [{"message": {"content": text}, "finish_reason": "stop"}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}})

            def send(self, status, obj):
                raw = json.dumps(obj).encode()
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.server.server_port}/v1"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def fake(monkeypatch):
    from opengrade import providers
    monkeypatch.setattr(providers.random, "uniform", lambda a, b: 0.005)  # 退避不真等
    f = FakeModel()
    yield f
    f.server.shutdown()
