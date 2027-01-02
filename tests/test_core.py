"""评分标准、合分规则、图像对齐。"""
import cv2
import numpy as np
import pytest
from PIL import Image

from opengrade import imaging, merge, reading, report
from opengrade import rubric as rb


def q(kind="fill", review=None, **point):
    raw = {"id": "1", "type": kind, "points": [{"id": "1", "max": 2, "answer": "A", **point}]}
    if review:
        raw["review"] = review
    return rb.normalize({"questions": [raw]})["questions"][0]


def read(score, status="ok", doubt="", fp="f"):
    return {"status": status, "score": score, "doubt": doubt, "fingerprint": fp}


def cell(reads, decision=None, mode=2, question=None):
    question = question or q()
    return merge.cell(question, question["points"][0], reads, decision, "f", mode)


def test_levels_default_and_custom():
    assert q()["points"][0]["levels"] == [0, 1, 2]
    assert q(max=1.5, step=0.5)["points"][0]["levels"] == [0, 0.5, 1, 1.5]
    assert q("choice")["points"][0]["levels"] == [0, 2]


@pytest.mark.parametrize("bad", [
    {"questions": [{"id": "1", "points": []}]},
    {"questions": [{"id": "1", "points": [{"id": "1", "max": 0, "answer": "x"}]}]},
    {"questions": [{"id": "1", "points": [{"id": "1", "max": 2}]}]},
    {"questions": [{"id": "1", "points": [{"id": "1", "max": 2, "answer": "x", "levels": [0, 1]}]}]},
    {"questions": [{"id": "1", "points": [{"id": "1", "max": float("nan"), "answer": "x"}]}]},
    {"questions": [{"id": "../x", "points": [{"id": "1", "max": 2, "answer": "x"}]}]},
    {"questions": [{"id": i, "points": [{"id": "same", "max": 2, "answer": "x"}]} for i in "12"]},
])
def test_bad_rubric_rejected(bad):
    with pytest.raises(rb.RubricError):
        rb.normalize(bad)


def test_table_round_trip():
    sample = rb.normalize(rb.SAMPLE)
    assert rb.from_rows(rb.to_rows(sample)) == sample
    blob = report.sheet_bytes([("评分标准", rb.to_rows(sample))])
    assert rb.parse_file("a.xlsx", blob) == sample


def test_gbk_csv():
    text = "题号,题型,满分,参考答案\n1,填空,2,凝固\n1,,2,放热\n"
    got = rb.parse_file("a.csv", text.encode("gbk"))
    assert [p["id"] for p in got["questions"][0]["points"]] == ["1.1", "1.2"]


@pytest.mark.parametrize("text,expected", [
    ("acd", ("ok", 2)), ("A、C", ("ok", 1)), ("AB", ("ok", 0)), ("", ("blank", 0)), ("A或C", ("unclear", None)), ("AA", ("unclear", None))])
def test_choice_scored_locally(text, expected):
    point = {"id": "1", "max": 2, "levels": [0, 1, 2], "answer": "ACD"}
    assert rb.score_choice(point, text) == expected


def test_merge_rules():
    assert cell({"A": read(2), "B": read(2)})["source"] == "agreed"
    c = cell({"A": read(2), "B": read(1)})
    assert (c["source"], c["score"]) == ("conflict", None)
    assert cell({"A": read(2)})["source"] == "missing"                       # 缺一阅不算数
    assert cell({"A": read(2)}, mode=1)["score"] == 2
    assert cell({"A": read(2), "B": read(None, "unclear")})["source"] == "doubt"
    assert cell({"A": read(2), "B": read(2, doubt="字迹潦草")})["source"] == "doubt"  # 同分但有疑问仍要看
    c = cell({"A": read(2), "B": read(1), "C": read(1)})
    assert (c["source"], c["score"]) == ("arbitrated", 1)                     # 三阅和其中一遍对得上，就定了
    c = cell({"A": read(2), "B": read(1), "C": read(0)})
    assert (c["source"], c["score"], c["suggest"]) == ("conflict", None, 0)     # 三家三个分，交给老师
    assert cell({"A": read(2), "B": read(1), "C": read(None, "dispute")})["source"] == "conflict"
    assert cell({"C": read(2)})["score"] is None                                # 前两遍没判，三阅不算数
    assert cell({"A": read(2, fp="old"), "B": read(2, fp="old")})["source"] == "stale"


def test_teacher_wins_and_hold_never_zero():
    teacher = {"revision": 3, "action": "score", "score": 1}
    c = cell({"A": read(2), "B": read(2), "C": read(2)}, teacher)
    assert (c["source"], c["score"], c["revision"]) == ("teacher", 1, 3)
    held = cell({"A": read(2), "B": read(2)}, {"revision": 1, "action": "hold", "score": None})
    assert (held["source"], held["score"]) == ("held", None)
    assert cell({"A": read(2), "B": read(2)}, {"revision": 2, "action": "clear", "score": None})["source"] == "agreed"
    gone = cell({}, {"revision": 1, "action": "score", "score": 1.5})        # 分档改了，旧分不再合法
    assert (gone["source"], gone["score"]) == ("stale", None)


def test_question_taken_over_by_teacher():
    """哪种题都一样：默认两遍一致就过；老师说这题我来判，才每份都要老师点头。"""
    assert cell({"A": read(2), "B": read(2)}, question=q("drawing"))["source"] == "agreed"
    c = cell({"A": read(2), "B": read(2)}, question=q("drawing", review="always"))
    assert (c["source"], c["score"], c["suggest"]) == ("always", None, 2)


def test_same_answer_gets_the_same_score():
    """两个学生写得一样、分却不同，一定有一个不对。AI 定的退回给老师；老师定过的不动，其余按它给建议。"""
    def c(text, score, source="agreed"):
        return {"reads": {k: {"text": text, "fresh": True} for k in "AB"}, "score": score, "suggest": score, "source": source}
    row = [c("穿厚衣服", 1), c("穿厚衣服。", 0), c("穿防晒服", 0)]
    merge.even_out(row)
    assert [(x["source"], x["score"]) for x in row] == [("uneven", None), ("uneven", None), ("agreed", 0)]
    row = [c("穿厚衣服", 1, "teacher"), c("穿厚衣服", 0), c("穿厚衣服", 1)]
    merge.even_out(row)
    assert [(x["source"], x["score"], x["suggest"]) for x in row] == [("teacher", 1, 1), ("uneven", None, 1), ("agreed", 1, 1)]
    row = [c("x", 1, "teacher"), c("x", 0, "teacher"), c("x", 1)]
    merge.even_out(row)
    assert [x["score"] for x in row] == [1, 0, 1]


def test_quality_flags_shaky_questions_only():
    from opengrade import quality
    quiz = rb.normalize({"questions": [{"id": str(i), "type": "fill", "points": [{"id": str(i), "max": 2, "answer": "x"}]} for i in (1, 2, 3)]})
    papers = [{"id": f"P{n}"} for n in range(10)]
    def one(a, b, teacher=None):
        reads = {k: read(s) | {"fresh": True} for k, s in (("A", a), ("B", b))}
        return {"reads": reads, "source": "teacher" if teacher is not None else "agreed", "score": a if teacher is None else teacher}
    cells = {}
    for n in range(10):
        cells[f"P{n}/1"] = one(2, 2)                                # 判得稳
        cells[f"P{n}/2"] = one(2, 0 if n < 5 else 2)                # 两遍常常谈不拢
        cells[f"P{n}/3"] = one(2, 2, teacher=0 if n < 2 else 2) if n < 6 else one(2, 2)   # 看着一致，可老师抽查改了不少
    got = {x["id"]: x["weak"] for x in quality.by_question({"rubric": quiz, "papers": papers, "cells": cells, "info": {"reads": 2}})}
    assert got == {"1": False, "2": True, "3": True}


@pytest.mark.parametrize("raw", [
    {"id": "1", "status": "ok", "score": 3, "text": "x", "reason": "r"}, {"id": "1", "status": "ok", "score": True, "text": "x", "reason": "r"},
    {"id": "1", "status": "ok", "score": 2, "text": "x", "reason": ""}, {"id": "1", "status": "blank", "text": "有字"}, {"id": "1", "status": "great", "score": 2}])
def test_bad_ai_row_rejected(raw):
    question = q()
    with pytest.raises(reading.BadAnswer):
        reading.check_read(question, question["points"][0], raw)


def test_unclear_drops_score():
    question = q()
    got = reading.check_read(question, question["points"][0], {"id": "1", "status": "unclear", "score": 2, "text": "", "reason": "", "doubt": "墨迹"})
    assert got["score"] is None


def test_answer_needs_every_point():
    question = q()
    with pytest.raises(reading.BadAnswer):
        reading.parse_answer(question, question["points"], '{"points":[]}')
    ok = '```json\n{"points":[{"id":"1","status":"ok","text":"x","score":"2","reason":"r","doubt":""}]}\n```'
    assert reading.parse_answer(question, question["points"], ok)[0]["score"] == 2


@pytest.fixture(scope="module")
def card():
    from opengrade.demo import DATA
    return [img for img, _ in imaging.pages_of("t.pdf", (DATA / "template.pdf").read_bytes())]


@pytest.mark.parametrize("angle,scale", [(3, 1), (-4, 0.8), (180, 1), (90, 1), (270, 1)])
def test_align_recovers_pose(card, tmp_path, angle, scale):
    path = tmp_path / "t.jpg"
    imaging.save_jpg(card[0], path)
    moved = card[0].resize((int(card[0].width * scale), int(card[0].height * scale))).rotate(angle, expand=True, fillcolor="white")
    got, info = imaging.align(path, moved)
    assert info["ok"], info
    a, b = (np.asarray(x.convert("L"), np.float32) for x in (got, card[0]))
    for y, x in ((100, 100), (100, 900), (1500, 100), (1500, 900)):         # 四角各取一块，偏差都要在 1.5 像素内
        (dx, dy), _ = cv2.phaseCorrelate(a[y:y + 600, x:x + 600], b[y:y + 600, x:x + 600])
        assert abs(dx) < 1.5 and abs(dy) < 1.5


def test_align_flags_wrong_page(card, tmp_path):
    path = tmp_path / "t.jpg"
    imaging.save_jpg(card[0], path)
    for other in (card[1], Image.new("RGB", (800, 1100), "white")):
        got, info = imaging.align(path, other)
        assert not info["ok"] and info["note"] and got.size == card[0].size


def test_mask_covers_name_everywhere(tmp_path):
    path = tmp_path / "p.jpg"
    Image.new("RGB", (400, 400), "black").save(path)
    img = imaging.crop([path], [{"page": 0, "x": 0, "y": 0, "w": 1, "h": 0.5}], [{"page": 0, "x": 0.1, "y": 0.1, "w": 0.3, "h": 0.1}])
    assert img.getpixel((80, 60)) == (225, 225, 225)
    assert max(img.getpixel((300, 150))) < 10


def test_formula_injection_neutralized():
    assert report._safe("=1+1") == "'=1+1"
    assert report._safe("v=s/t") == "v=s/t"


def test_unreachable_model_says_so_in_plain_words():
    import socket

    from opengrade import providers
    with socket.socket() as k:
        k.bind(("127.0.0.1", 0))
        port = k.getsockname()[1]
    with pytest.raises(providers.ProviderError, match="连不上「本机模型」"):
        providers.chat({"id": "x", "name": "本机模型", "kind": "openai", "base_url": f"http://127.0.0.1:{port}/v1", "model": "m", "api_key": ""}, "", "", [], retries=0)


def test_choice_readings_must_match_letter_by_letter():
    """一个认成 D、一个认成 B，都是 0 分，但至少有一个看错了，不能算一致。"""
    q, p = {"type": "choice", "review": "auto"}, {"levels": [0, 2]}
    def got(a, b):
        rows = {k: {"status": "ok", "score": 0, "doubt": "", "text": t, "fingerprint": "f"} for k, t in (("A", a), ("B", b))}
        return merge.cell(q, p, rows, None, "f", 2)["source"]
    assert (got("D", "B"), got("D", " d")) == ("conflict", "agreed")
