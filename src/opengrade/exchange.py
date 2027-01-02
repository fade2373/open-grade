"""和外部 Agent 交换判读：导出任务包（遮名题图 + 标准 + 说明），导入结果 JSON。

适合没有 API 密钥、想用 Claude Code / Codex / 网页版大模型来判的老师。导入走和内置 AI 完全相同的校验。
"""
import io
import json
import uuid
import zipfile

from . import grading, i18n, imaging, merge, prompts, reading
from . import rubric as rb

SCHEMA = "opengrade-reads-v1"

GUIDE = """# 阅卷任务包

把整个文件夹交给能看图的 AI Agent，并对它说：“按 说明.md 完成阅卷，把结果写到 result.json”。

## 给 Agent 的要求

{system}

## 文件

- `tasks.json`：全部任务。`questions` 是题目和评分点标准，`items` 每项对应一份试卷的一道题，`image` 是题图。
- `images/`：学生作答题图，姓名区已遮盖。
- `result.json`：你要生成的结果，格式见下。

## 结果格式

```json
{example}
```

- `reader` 填本包的阅次 `{reader}`。一阅和二阅要分开做，做二阅时不要看一阅的结果。
- 每个评分点一行。`fingerprint` 从 `tasks.json` 的 `items[].fingerprints` 原样抄过来，用来确认标准和图片没有变过。
- 可以只交完成的部分，没列出的保持原样。
- **先只看图，把学生写的字抄下来，再去看标准给分。** 看着答案认字，很容易把写错的看成对的。
- 选择题只需把字母写进 `text`，分数由程序计算。

回到 OpenGrade 的「AI 判」页，在右上角“⋯”里点「导入判读结果」，先看预览再确认。
"""


def _guide(lang, **kw):
    """(文件名, 内容)。英文等其他语言用词典里的 @task_guide。"""
    text = i18n.words(lang).get("@task_guide")
    return ("README.md", text.format(**kw)) if text else ("说明.md", GUIDE.format(**kw))


def export(exam, reader, questions=None):
    st = merge.state(exam)
    tasks = grading.plan(st, reader, questions)
    if not tasks:
        raise ValueError("没有需要判的内容：可能都判过了，或还没有试卷和评分标准")
    buf = io.BytesIO()
    used = {}
    items = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_STORED) as z:
        for paper, q, points in tasks:
            name = f"images/{paper['id']}_{q['id']}.jpg"
            img = imaging.shrink(reading.question_image(exam, st["template"], paper, q), reading.MAX_IMAGE_SIDE)
            z.writestr(name, imaging.to_jpg(img))
            used[q["id"]] = q
            item = {"paper": paper["id"], "question": q["id"], "image": name,
                    "fingerprints": {p["id"]: st["cells"][f"{paper['id']}/{p['id']}"]["fingerprint"] for p in points}}
            if reader == "C":
                item["opinions"] = {p["id"]: {k: {f: r[f] for f in ("status", "text", "score", "reason", "doubt")}
                                              for k, r in st["cells"][f"{paper['id']}/{p['id']}"]["reads"].items() if r["fresh"] and k in "AB"}
                                    for p in points}
            items.append(item)
        first = items[0]
        pid, fp = next(iter(first["fingerprints"].items()))
        example = {"schema": SCHEMA, "exam": exam.id, "reader": reader, "model": "your-model", "items": [
            {"paper": first["paper"], "id": pid, "fingerprint": fp, "status": "ok", "text": "学生作答原文", "score": 0, "reason": "给分依据", "doubt": "", "box": [120, 310, 265, 395]}]}
        system = prompts.SYSTEM.split("只输出一个 JSON")[0].strip() + (prompts.ARBITER if reader == "C" else "") + i18n.ask_in(i18n.of(st))
        z.writestr(*_guide(i18n.of(st), system=system, example=json.dumps(example, ensure_ascii=False, indent=2), reader=reader))
        z.writestr("tasks.json", json.dumps({"schema": "opengrade-tasks-v1", "exam": exam.id, "reader": reader,
                                             "instruction": st["rubric"]["instruction"], "questions": list(used.values()), "items": items},
                                            ensure_ascii=False, indent=1))
    return buf.getvalue()


def import_reads(exam, data, dry_run=True):
    """逐行校验。有错的行不导入并说明原因，其余可以导入。"""
    if not isinstance(data, dict) or data.get("schema") != SCHEMA:
        raise ValueError(f"文件里的 schema 应为 {SCHEMA}")
    if data.get("exam") != exam.id:
        raise ValueError("这份结果属于另一场考试")
    reader = data.get("reader")
    if reader not in grading.READERS:
        raise ValueError("reader 只能是 A、B 或 C")
    if not isinstance(data.get("items"), list) or not data["items"]:
        raise ValueError("items 是空的")
    st = merge.state(exam)
    points = {p["id"]: (q, p) for q, p in rb.iter_points(st["rubric"])}
    papers = {p["id"]: p for p in st["papers"]}
    batch = f"{reader}-import-{uuid.uuid4().hex[:8]}"
    good, errors, seen, replace = [], [], set(), 0
    for n, raw in enumerate(data["items"], 1):
        try:
            if not isinstance(raw, dict):
                raise ValueError("应为对象")
            paper, pid = str(raw.get("paper")), str(raw.get("id"))
            key = f"{paper}/{pid}"
            if key not in st["cells"]:
                raise ValueError(f"没有 {key}")
            if key in seen:
                raise ValueError(f"{key} 重复")
            seen.add(key)
            cell = st["cells"][key]
            if raw.get("fingerprint") != cell["fingerprint"]:
                raise ValueError(f"{key} 的标准或图片已经变了，请重新导出任务包")
            row = reading.check_read(*points[pid], raw)
            replace += reader in cell["reads"]
            good += reading.finish(exam, st, papers[paper], points[pid][0], [row], reader=reader, batch=batch, model=str(data.get("model") or "外部导入")[:80])
        except ValueError as exc:
            errors.append(f"第 {n} 行：{exc}")
    if good and not dry_run:
        exam.add_reads(good)
    return {"reader": grading.READERS[reader], "accepted": len(good), "replace": replace, "rejected": len(errors),
            "errors": errors[:50], "saved": bool(good and not dry_run)}
