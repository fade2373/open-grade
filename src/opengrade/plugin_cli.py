"""open-grade plugin new|check|list：写插件用的脚手架和自检。"""
import argparse
import os
import re
import tempfile
from pathlib import Path

TEMPLATE = '''"""{name}：一句话说明它做什么。"""
from opengrade.api import iter_points

PLUGIN = {{"name": "{name}", "version": "0.1.0", "api": 1, "about": "一句话说明"}}


def setup(og):
    # 一种导出：成绩页会多出一个按钮。返回 bytes 或 str。
    @og.exporter("{slug}.csv", "{name}", "text/csv")
    def export(ctx):
        lines = ["试卷,姓名,得分"]
        for row in ctx.results()["rows"]:
            score = row["low"] if not row["pending"] else "未定"   # 未定不是零分
            lines.append(f"{{row['paper']}},{{row['name']}},{{score}}")
        return "\\n".join(lines)

    # 还可以：
    #   @og.judge(...)       判读器，代替大模型当一阅、二阅或仲裁
    #   @og.identifier(...)  认学生的办法，比如扫二维码
    #   @og.model(...)       新的模型协议
    #   @og.on("exam.finalized")  定稿、给分等事件
    # 用法见 docs/插件开发.md
'''


def new(name):
    from .plugins import folder
    slug = re.sub(r"\W+", "_", name).strip("_")
    if not slug:
        raise SystemExit("请给插件起个名字，例如：open-grade plugin new 成绩条")
    path = folder() / f"{slug}.py"
    if path.exists():
        raise SystemExit(f"已经有了：{path}")
    path.write_text(TEMPLATE.format(name=name, slug=slug), "utf-8")
    print(f"建好了：{path}\n\n1. 编辑它\n2. 自检：open-grade plugin check \"{path}\"\n3. 在「设置 → 插件」里启用")


def check(target, online=False):
    """在临时目录里用演示考试把插件跑一遍，不碰真实数据。返回失败数。"""
    path = Path(target).expanduser().resolve()
    path = path / "__init__.py" if path.is_dir() else path
    if not path.is_file():
        raise SystemExit(f"找不到 {path}")
    failed = 0

    def step(title, fn):
        nonlocal failed
        try:
            note = fn()
            print(f"  ✓ {title}" + (f"，{note}" if note else ""))
        except Exception as exc:
            failed += 1
            print(f"  ✗ {title}：{type(exc).__name__}：{exc}")
    before = os.environ.get("OPENGRADE_HOME")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        os.environ["OPENGRADE_HOME"] = tmp
        try:
            from . import api, demo, grading, merge, plugins
            from . import exporters as _exporters  # noqa: F401  先注册内置功能，才能发现重名
            pid = "file:check"
            state = plugins.enable(pid, lambda: plugins.load_file(path, "check"))
            if state["error"]:
                print(f"  ✗ 装载：{state['error']}")
                return 1
            print(f"  ✓ 装载：{state['meta']['name']} {state['meta'].get('version', '')}")
            exam = demo.create()
            st = merge.state(exam)
            ctx = api.Ctx(exam, st, label="草稿", papers=set(), ticks=False, offsets=None)
            for kind in plugins.KINDS:
                for x in [x for x in plugins.registry.all(kind) if x["owner"] == pid]:
                    title = f"{x['title']}（{kind}）"
                    if x.get("online") and not online:
                        print(f"  – {title}：会联网，已跳过。加 --online 才测")
                    elif kind == "exporter":
                        def run(x=x):
                            out = x["run"](ctx)
                            if not isinstance(out, (bytes, str)) or not out:
                                raise TypeError("要返回不为空的 bytes 或 str")
                            return f"{len(out)} 字节"
                        step(title, run)
                    elif kind == "judge":
                        for q in st["rubric"]["questions"]:
                            step(f"{title} 第 {q['id']} 题", lambda q=q, x=x: grading.judge(
                                exam, st, {"kind": "plugin", "plugin": x["name"], "name": x["title"]}, st["papers"][0], q, q["points"], "A") and "")
                    elif kind == "identifier":
                        missing = x["ready"](ctx) if x["ready"] else ""
                        step(title, lambda x=x, m=missing: m or f"认出「{x['run'](ctx, st['papers'][0])}」")
                    elif kind == "model":
                        step(title, lambda x=x: [getattr(x["run"], m) for m in ("headers", "models_url", "request", "parse")] and "四个方法齐全")
            for owner, event, fn in list(plugins.registry.hooks):
                if owner == pid:
                    data = {"reads.saved": {"paper": "P001", "question": "7", "reader": "A"}, "decisions.saved": {"items": []},
                            "papers.assigned": {"mapping": {}}, "exam.finalized": {"version": 1}}[event]
                    step(f"事件 {event}", lambda fn=fn, d=data: fn(exam, **d) and "")
            plugins.disable(pid)
        finally:
            if before is None:
                os.environ.pop("OPENGRADE_HOME", None)
            else:
                os.environ["OPENGRADE_HOME"] = before
    print("  全部通过" if not failed else f"  {failed} 处没通过")
    return failed


def main(argv):
    parser = argparse.ArgumentParser(prog="open-grade plugin", description="写插件用的工具")
    sub = parser.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("new", help="在插件目录里建一个模板")
    a.add_argument("name")
    b = sub.add_parser("check", help="用演示考试把插件跑一遍")
    b.add_argument("path")
    b.add_argument("--online", action="store_true", help="也测会联网的部分")
    sub.add_parser("list", help="列出已发现的插件")
    args = parser.parse_args(argv)
    if args.cmd == "new":
        return new(args.name)
    if args.cmd == "check":
        return 1 if check(args.path, args.online) else 0
    from . import plugins, providers
    ids = providers.load_settings()["plugins"]
    found = plugins.discover()
    print("\n".join(f"{'启用' if p in ids else '未启用'}  {p}" for p in found) or f"还没有插件。目录：{plugins.folder()}")
    return 0
