# AGENTS.md

给在本仓库里工作的 AI 编程助手，也适合第一次来的贡献者。

OpenGrade 是本机运行的 AI 阅卷台。动手前先读 [架构说明](docs/架构说明.md)。

## 先想想要不要改核心

加导出、判读器、认学生的办法、模型协议、事件响应，都写成插件，见 [插件开发](docs/插件开发.md)。内置功能也是这样注册的。只有插件做不到时才改 `src/opengrade`。

## 不能破坏的规则

1. 教师给分永远优先。`decisions` 表只追加，不改不删。
2. 缺分、没判成、看不清一律是待定（`score is None`），任何地方都不能当成零分。
3. 合分规则只在 `merge.py`。别处要用分数，就从 `merge.state()` 取。
4. 模型、插件、外部导入的判读都经过 `grading.check_read`。
5. 判读依据变了，指纹就要变。给评分点增加会影响判分的字段时，同步加进 `merge.fingerprint`。
6. 姓名和考号不进阅卷请求。发图前用 `grading.question_image`。名单任何时候都不外发。
7. 批注找不到笔迹就不圈。
8. 界面上蓝色只表示 AI，红色只表示教师。
9. 改数据库结构要提高 `store.SCHEMA_VERSION`，并在 `MIGRATIONS` 加一步，不改旧的迁移。
10. 改 `plugins.Host` 或 `api.py` 的公开方法，等于改接口。不兼容就提高 `plugins.API`。

## 命令

```bash
uv sync
uv run open-grade --demo --data ./data    # 用单独的数据目录，别碰真实考试
uv run pytest -q tests/test_core.py      # 先跑相关的
uv run pytest -q && uv run ruff check
uv run open-grade plugin check examples/plugins/成绩条.py
```

测试用本机假模型，走真实 HTTP，不联网也不花钱。修 bug 先写能复现的测试。

## 写法

- 不加构建步骤。前端是原生 ES 模块，点击走 `data-act`，用户内容一律过 `esc()`。
- 少加依赖。新依赖的许可证要与本项目兼容，不用 AGPL。
- 改界面先读 [界面规范](docs/界面规范.md)：一屏一件事，不描边不画线，能点就不填。
- 给老师看的文字用大白话，说清楚发生了什么、接下来怎么办。
- 仓库里不放真实学生的任何信息，样例由 `tools/build_demo.py` 合成。
