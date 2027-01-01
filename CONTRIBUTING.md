# 参与 OpenGrade

这是一个共创项目。提问题、提建议、改代码、补文档都欢迎，老师的使用反馈和代码一样有价值。

## 两条底线

1. **不要提交真实学生的任何信息**，包括答卷、姓名、成绩和截图。需要样例时用演示考试，或修改 `tools/build_demo.py` 合成。
2. **不要提交密钥。** `settings.json`、`data/` 和数据库文件已在 `.gitignore` 里。

## 改代码

```bash
uv sync
uv run opengrade --demo --data ./data   # 用单独的数据目录，别动自己的真实考试
uv run pytest
uv run ruff check
```

- 前端是原生 JavaScript，在 `src/opengrade/static`，改完刷新即可。
- 修 bug 时请补一个能复现它的测试。测试用本机假模型，不联网，不花钱。
- 改动较大时，先开 Issue 说说想法。

## 两个现成的插口

**加一种导出**：在 `src/opengrade/exporters.py` 里写一个函数，成绩页会自动多出一个按钮。

```python
@exporter("slips.csv", "成绩条", "text/csv; charset=utf-8")
def slips(exam, st, opt):
    names = {s["id"]: s["name"] for s in st["students"]}
    lines = [f"{names.get(p['student_id'], p['id'])},{st['totals'][p['id']]['low']}" for p in st["papers"]]
    return "\n".join(lines).encode("utf-8-sig")
```

`st` 是 `merge.state()` 的结果，里面有标准、试卷、名单、每个评分点的分数和来源。`score` 为 `None` 表示未定，不要当成零分。

**加一种模型协议**：在 `src/opengrade/providers.py` 里照着 `OpenAI` 写一个类，实现 `headers`、`models_url`、`request`、`parse`，登记到 `ADAPTERS`，再在 `static/settings.js` 的接口类型里加一项。

## 不能破坏的规则

- 教师给分永远优先，只追加记录，不覆盖历史。
- 缺分、没判成、看不清，一律是待定，不能当成零分。
- 合分规则只写在 `merge.py`，其他地方不再另写一套。
- AI 返回和外部导入走同一套校验（`grading.check_read`）。
- 批注找不到笔迹就不圈，不能为了好看乱圈。
- 蓝色只表示 AI，红色只表示教师。

## 许可

项目采用 PolyForm Noncommercial 1.0.0，禁止商用。提交代码即表示你有权提交，并同意以同样的许可发布。
