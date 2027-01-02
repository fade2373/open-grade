"""插件系统。内置功能和第三方插件走同一个注册表，没有特权，也都能被替换。

一个插件就是一个带 setup(og) 的 Python 模块：

    PLUGIN = {"name": "成绩条", "version": "1.0", "api": 1, "about": "每人一行"}

    def setup(og):
        @og.exporter("slips.csv", "成绩条", "text/csv")
        def slips(ctx):
            ...

来源有两种：数据目录 plugins/ 下的 .py 文件或包，以及 pip 安装、声明了 opengrade.plugins 入口的包。
都要老师在设置里启用才会运行。停用时撤回它的全部注册，被它替换的内置功能自动恢复。
"""
import ast
import importlib.metadata
import importlib.util
import logging
import sys
import threading
import traceback
from concurrent.futures import ThreadPoolExecutor

API = 1
KINDS = ("model", "judge", "identifier", "exporter")
EVENTS = ("reads.saved", "decisions.saved", "papers.assigned", "exam.finalized")
EVENT_TITLES = {"reads.saved": "AI 判完一题时", "decisions.saved": "给分时", "papers.assigned": "对应学生时", "exam.finalized": "定稿时"}
BUILTIN = "内置"
log = logging.getLogger("opengrade.plugins")


class PluginError(ValueError):
    pass


class Registry:
    """每个名字是一叠注册，最上面的生效；撤回后露出下面的。"""

    def __init__(self):
        self.items = {k: {} for k in KINDS}
        self.hooks = []
        self.lock = threading.RLock()

    def add(self, kind, name, value, owner, replace=False):
        with self.lock:
            stack = self.items[kind].setdefault(name, [])
            if stack and not replace:
                raise PluginError(f"{kind}「{name}」已由「{stack[-1][0]}」提供。确实要替换的话，注册时写 replace=True")
            stack.append((owner, value))

    def get(self, kind, name):
        with self.lock:
            stack = self.items[kind].get(name)
            return stack[-1][1] if stack else None

    def all(self, kind):
        with self.lock:
            return [{"name": n, "owner": s[-1][0], **s[-1][1]} for n, s in self.items[kind].items() if s]

    def remove(self, owner):
        with self.lock:
            for table in self.items.values():
                for name in list(table):
                    table[name] = [x for x in table[name] if x[0] != owner]
                    if not table[name]:
                        del table[name]
            self.hooks = [h for h in self.hooks if h[0] != owner]


class Host:
    """交给插件的 og 对象。这里的方法就是插件接口，改动要提升 API 版本。"""

    def __init__(self, registry, owner):
        self._registry, self._owner = registry, owner

    def _add(self, kind, name, replace, **value):
        def wrap(fn):
            self._registry.add(kind, name, {**value, "run": fn}, self._owner, replace)
            return fn
        return wrap

    def exporter(self, name, title, mime="application/octet-stream", final=False, replace=False):
        """一种导出：fn(ctx) -> bytes 或 str。final=True 时，遇到未定分的试卷会先提醒老师。"""
        return self._add("exporter", name, replace, title=title, mime=mime, final=final)

    def judge(self, name, title, about="", online=False, replace=False):
        """一个判读器，可以代替大模型当一阅、二阅或三阅：fn(ctx, paper, question, points, image) -> 判读列表。

        image 是遮好姓名的题图（PIL）。返回值和模型输出同一格式，经过同一套校验。
        """
        return self._add("judge", name, replace, title=title, about=about, online=online)

    def identifier(self, name, title, about="", online=False, match="number", ready=None, replace=False):
        """一种认学生的办法：fn(ctx, paper) -> 认出的文字。match 决定按考号还是姓名和名单比对。

        ready(ctx) 返回空串表示可用，否则返回还缺什么。
        """
        if match not in ("number", "name"):
            raise PluginError("match 只能是 number 或 name")
        return self._add("identifier", name, replace, title=title, about=about, online=online, match=match, ready=ready)

    def model(self, name, title, replace=False):
        """一种模型协议：装饰一个类，提供 headers、models_url、request、parse 四个静态方法。"""
        return self._add("model", name, replace, title=title)

    def on(self, event):
        """事件：fn(exam, **数据)。在后台依次执行，出错只记录，不影响阅卷。"""
        if event not in EVENTS:
            raise PluginError(f"没有事件「{event}」，可用：{'、'.join(EVENTS)}")

        def wrap(fn):
            with self._registry.lock:
                self._registry.hooks.append((self._owner, event, fn))
            return fn
        return wrap


registry = Registry()
builtin = Host(registry, BUILTIN)
_worker = ThreadPoolExecutor(1, thread_name_prefix="plugin-events")
_loaded = {}   # id -> {"meta", "error"}


def emit(event, exam, **data):
    def call(owner, fn):
        try:
            fn(exam, **data)
        except Exception as exc:  # 插件的错误不能影响阅卷
            log.warning("插件 %s 处理 %s 出错：%s", owner, event, exc)
            if owner in _loaded:
                _loaded[owner]["error"] = f"处理 {event} 时出错：{exc}"
    with registry.lock:
        targets = [(o, f) for o, e, f in registry.hooks if e == event]
    for owner, fn in targets:
        _worker.submit(call, owner, fn)


def flush():
    """等已触发的事件处理完，测试用。"""
    _worker.submit(lambda: None).result(timeout=10)


# ---------- 发现与装载 ----------

def folder():
    from .store import home
    path = home() / "plugins"
    path.mkdir(exist_ok=True)
    return path


def discover():
    """返回 {id: 装载函数}。只列清单，不执行插件代码。"""
    found = {}
    for path in sorted(folder().iterdir()):
        target = path / "__init__.py" if path.is_dir() else path
        if target.suffix == ".py" and target.is_file() and not path.name.startswith((".", "_")):
            found["file:" + path.stem] = lambda t=target, n=path.stem: load_file(t, n)
    for ep in importlib.metadata.entry_points(group="opengrade.plugins"):
        found["pkg:" + ep.name] = ep.load
    return found


def peek(pid):
    """不运行代码，只读出插件自己写的说明，让老师在启用前就知道它是什么。"""
    kind, name = pid.split(":", 1)
    if kind == "pkg":
        dist = next((e.dist for e in importlib.metadata.entry_points(group="opengrade.plugins") if e.name == name), None)
        return {"name": name, "version": dist.version, "about": dist.metadata.get("Summary", "")} if dist else {}
    path = folder() / name / "__init__.py" if (folder() / name).is_dir() else folder() / f"{name}.py"
    try:
        for node in ast.parse(path.read_text("utf-8")).body:
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "PLUGIN" for t in node.targets):
                meta = ast.literal_eval(node.value)
                return meta if isinstance(meta, dict) else {}
    except (OSError, SyntaxError, ValueError):
        pass
    return {}


def load_file(path, name):
    key = "opengrade_plugin_" + "".join(c if c.isalnum() else "_" for c in name)
    for k in [k for k in sys.modules if k == key or k.startswith(key + ".")]:
        del sys.modules[k]  # 重新启用时读到最新代码
    spec = importlib.util.spec_from_file_location(key, path, submodule_search_locations=[str(path.parent)] if path.name == "__init__.py" else None)
    module = importlib.util.module_from_spec(spec)
    sys.modules[key] = module
    try:
        code = compile(path.read_text("utf-8"), str(path), "exec")
        exec(code, module.__dict__)  # 不走 .pyc 缓存，改完立刻生效
    except BaseException:
        sys.modules.pop(key, None)
        raise
    return module


def enable(pid, loader=None):
    """装载并注册；任何一步失败都撤干净，只留下错误说明。"""
    disable(pid)
    loader = loader or discover().get(pid)
    if not loader:
        raise PluginError("没有找到这个插件")
    meta = {}
    try:
        module = loader()
        meta = dict(getattr(module, "PLUGIN", None) or {})
        if not meta.get("name") or not callable(getattr(module, "setup", None)):
            raise PluginError("插件要有 PLUGIN 说明和 setup(og) 函数")
        if meta.get("api") != API:
            raise PluginError(f"插件按接口 {meta.get('api')} 编写，当前是 {API}，需要更新插件")
        module.setup(Host(registry, pid))
        _loaded[pid] = {"meta": meta, "error": ""}
    except Exception as exc:
        registry.remove(pid)
        _loaded[pid] = {"meta": meta, "error": f"{type(exc).__name__}：{exc}" if not isinstance(exc, PluginError) else str(exc)}
        log.warning("插件 %s 没有启用：%s\n%s", pid, exc, traceback.format_exc(limit=3))
    return _loaded[pid]


def disable(pid):
    registry.remove(pid)
    _loaded.pop(pid, None)


def load_enabled(ids):
    found = discover()
    for pid in [p for p in _loaded if p not in ids]:
        disable(pid)
    for pid in ids:
        if pid in found:
            enable(pid, found[pid])


def listing(ids):
    out = []
    for pid in discover():
        state = _loaded.get(pid, {})
        meta = state.get("meta") or peek(pid)
        adds = [{"kind": k, "title": x["title"]} for k in KINDS for x in registry.all(k) if x["owner"] == pid]
        adds += [{"kind": "event", "title": EVENT_TITLES[e]} for o, e, _ in registry.hooks if o == pid]
        out.append({"id": pid, "name": str(meta.get("name") or "") or pid.split(":", 1)[1], "version": str(meta.get("version", "")), "about": str(meta.get("about", "")),
                    "enabled": pid in ids, "error": state.get("error", ""), "adds": adds})
    return out
