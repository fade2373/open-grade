# 参与 OpenGrade

这是一个共创项目。提问题、提建议、改代码、补文档都欢迎，老师的使用反馈和代码一样有价值。

## 两条底线

1. **不要提交真实学生的任何信息**，包括答卷、姓名、成绩和截图。需要样例时用演示考试，或修改 `tools/build_demo.py` 合成。
2. **不要提交密钥。** `settings.json`、`data/` 和数据库文件已在 `.gitignore` 里。

## 改代码

```bash
uv sync
uv run open-grade --demo --data ./data   # 用单独的数据目录，别动自己的真实考试
uv run pytest
uv run ruff check
```

- 用 AI 编程助手的，让它先读 [AGENTS.md](AGENTS.md)。
- 前端是原生 JavaScript，在 `src/opengrade/static`，改完刷新即可。
- 界面文字直接写中文，用 tr`还有 ${n} 处` 包起来，再到 `static/lang/en.json` 补上英文。漏了测试会提醒。
- 修 bug 时请补一个能复现它的测试。测试用本机假模型，不联网，不花钱。
- 改动较大时，先开 Issue 说说想法。

## 加一种语言

复制 `src/opengrade/static/lang/en.json`，键是中文原文不用动，只翻译值，`{0}` 这样的占位要保留。再到 `i18n.js` 的 `LANGS` 里加一行。表头、导出、讲评页会一起换过去。

*English speakers: issues and pull requests in English are welcome. See [README.en.md](README.en.md#help-build-it).*

## 先看能不能写成插件

加导出、判读器、认学生的办法、模型协议，都可以写成插件，放在你自己的仓库里，不用等合并。给仓库加上 `open-grade-plugin` 标签，大家就能搜到。写法见 [插件开发](docs/插件开发.md)，现成的例子在 [`examples/plugins`](examples/plugins)。

觉得大多数老师都用得上，再提 PR 收进来。官方自带的功能并不比社区插件高一等。

## PR 怎样容易合并

- 一个 PR 只做一件事，说明它解决了谁的什么麻烦
- 有测试；改界面的附前后截图（用演示考试）
- CI 在 Windows、macOS、Linux 上都通过

## 不能破坏的规则

- 教师给分永远优先，只追加记录，不覆盖历史。
- 缺分、没判成、看不清，一律是待定，不能当成零分。
- 合分规则只写在 `merge.py`，其他地方不再另写一套。
- AI 返回和外部导入走同一套校验（`grading.check_read`）。
- 批注找不到笔迹就不圈，不能为了好看乱圈。
- 蓝色只表示 AI，红色只表示教师。

## 许可

项目采用 PolyForm Noncommercial 1.0.0，禁止商用。提交代码即表示你有权提交，并同意以同样的许可发布。
