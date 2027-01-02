"""多语言：词典不缺条目、占位符对得上，英文考试从演示到导出都是英文。"""
import io
import json
import re
from pathlib import Path

import openpyxl
import pytest

from opengrade import demo, i18n, reading
from opengrade import rubric as rb
from opengrade.store import parse_roster

ROOT = Path(i18n.__file__).parent
CN = re.compile(r"[\u4e00-\u9fff]")


def keys(text):
    """找出 tr`…` 的原文，变量换成 {0} {1}。模板里可以再套模板，所以要自己数括号。"""
    for m in re.finditer(r"\btr`", text):
        i, n, out = m.end(), 0, ""
        while text[i] != "`":
            if text[i] == "\\":
                out += {"n": "\n"}.get(text[i + 1], text[i + 1])
                i += 2
            elif text.startswith("${", i):
                out, n, i, depth = out + f"{{{n}}}", n + 1, i + 2, 1
                while depth:
                    if text[i] == "`":                      # 跳过里面的模板
                        i, inner = i + 1, 0
                        while text[i] != "`" or inner:
                            inner += text.startswith("${", i) - (text[i] == "}" and inner > 0)
                            i += 1
                    depth += (text[i] == "{") - (text[i] == "}")
                    i += 1
            else:
                out, i = out + text[i], i + 1
        yield out


@pytest.mark.parametrize("lang", [x for x in i18n.langs() if x != "zh"])
def test_dictionary_is_complete(lang):
    words = i18n.words(lang)
    used = {k for f in [*(ROOT / "static").glob("*.js"), ROOT / "templates/lesson.html"] for k in keys(f.read_text("utf-8"))}
    assert len(used) > 400
    assert not [k for k in used if k not in words]
    for k, v in words.items():
        assert set(re.findall(r"\{\d\}", v)) == set(re.findall(r"\{\d\}", k)) or k.startswith("@"), k
        assert lang.startswith(("zh", "ja")) or not CN.search(v), v


def test_no_bare_chinese_in_pages():
    """界面文字都要包在 tr`…` 里，否则别的语言看不到。"""
    for f in (ROOT / "static").glob("*.js"):
        if f.name == "i18n.js":
            continue
        code = re.sub(r"(^|\s)//.*|/\*.*?\*/", "", f.read_text("utf-8"))
        bare = re.findall(r">([^<>`$]*[\u4e00-\u9fff][^<>`$]*)<", code)
        assert not bare, (f.name, bare)


def test_english_exam_end_to_end(client):
    eid = client.post("/api/demo?lang=en").json()["id"]
    st = client.get(f"/api/exams/{eid}").json()
    assert st["info"]["lang"] == "en"
    assert not CN.search(json.dumps([st["info"], st["rubric"], st["students"], [c["reads"] for c in st["cells"].values()]], ensure_ascii=False))
    assert {p["pages"][0]["ok"] for p in st["papers"]} == {True}
    client.post(f"/api/exams/{eid}/decisions", json={"items": [
        {"paper": k.split("/")[0], "point": k.split("/")[1], "revision": 0, "action": "score", "score": c["suggest"] or 0} for k, c in st["cells"].items() if c["score"] is None]})
    book = openpyxl.load_workbook(io.BytesIO(client.get(f"/api/exams/{eid}/export/scores.xlsx").content))
    cells = [str(c) for ws in book for row in ws.iter_rows(values_only=True) for c in row if c is not None] + book.sheetnames
    assert "Student ID" in cells and not [c for c in cells if CN.search(c)]
    r = client.get(f"/api/exams/{eid}/export/lesson.html")
    page = json.loads(re.search(r"const D = (\{.*?\}), tr = ", r.content.decode(), re.S)[1])
    assert not CN.search(json.dumps([page["points"], page["rates"], list(page["words"].values())], ensure_ascii=False))
    assert not CN.search(r.headers["content-disposition"]) and "%E" not in r.headers["content-disposition"]


def test_rubric_sheet_reads_both_languages(client):
    want = rb.normalize(rb.SAMPLE_EN)
    assert rb.from_rows(rb.to_rows(want, "en")) == want == rb.from_rows(rb.to_rows(want))


def test_english_roster_headers():
    got = parse_roster("a.csv", b"Student ID,Name,Class\n01,Alex,9A\n")
    assert got == [{"id": "01", "name": "Alex", "class_name": "9A"}]


def test_model_is_asked_to_explain_in_exam_language(client, fake):
    from test_app import use_fake
    eid = client.post("/api/demo?lang=en").json()["id"]
    use_fake(client, fake)
    from opengrade import merge, providers
    from opengrade.store import Exam
    fake.default = (200, '{"points":[{"id":"11.1","status":"ok","text":"wind","score":2,"reason":"x","doubt":"","box":null}]}')
    st = merge.state(Exam(eid))
    q = next(q for q in st["rubric"]["questions"] if q["id"] == "11")
    reading.judge(Exam(eid), st, providers.profile("fake"), st["papers"][0], q, q["points"], "A")
    assert "in English" in json.dumps(fake.requests[0]["body"])
    assert i18n.ask_in("zh") == "" and demo._folder("fr") == demo.DATA
