"""模型接入。两种协议覆盖绝大多数服务：OpenAI 兼容接口、Anthropic 接口。

常用型号写在 PRESETS，其余由界面向服务商现查。密钥只存本机 settings.json，不回传给页面。
"""
import base64
import ipaddress
import json
import os
import random
import threading
import time
from urllib.parse import urlsplit

import httpx

from .plugins import builtin, registry
from .store import home

# 常用服务。models 是能看图的型号：第一个默认选中，说明写“省钱 / 更强 / 免费”；其他型号由界面向服务商现查。
# quick 是关掉深度思考的参数，判卷时自动带上：慢十几倍，真卷子上并不更准。整理标准只做一次，不带它，让模型想透。
# 型号会过时：2027-01 对照各家官方文档核过，改这里就行，不用动别处。keys 是拿密钥的网页。
PRESETS = [
    {"name": "DeepSeek", "kind": "openai", "base_url": "https://api.deepseek.com", "keys": "https://platform.deepseek.com/api_keys",
     "models": [["deepseek-flash", ""]], "quick": {"thinking": {"type": "disabled"}}},
    {"name": "阿里云百炼（通义千问）", "kind": "openai", "base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1",
     "keys": "https://bailian.console.aliyun.com/?tab=model#/api-key", "models": [["qwen4-max", "更准"], ["qwen3.8-flash", "省钱"]], "quick": {"enable_thinking": False}},
    {"name": "火山方舟（豆包）", "kind": "openai", "base_url": "https://ark.cn-beijing.volces.com/api/v3",
     "keys": "https://console.volcengine.com/ark/region:ark+cn-beijing/apiKey", "models": [["doubao-seed-2-1-turbo-260628", ""]]},
    {"name": "智谱", "kind": "openai", "base_url": "https://open.bigmodel.cn/api/paas/v4", "keys": "https://open.bigmodel.cn/usercenter/apikeys",
     "models": [["glm-5.3-flash", "省钱"], ["glm-5.4", "更强"], ["glm-4.6v-flash", "免费"]]},
    {"name": "月之暗面（Kimi）", "kind": "openai", "base_url": "https://api.moonshot.cn/v1", "keys": "https://platform.kimi.com/console/api-keys",
     "models": [["kimi-k3.2-flash", "省钱"], ["kimi-k3.1-pro", "更强"]]},
    {"name": "硅基流动", "kind": "openai", "base_url": "https://api.siliconflow.cn/v1", "keys": "https://cloud.siliconflow.cn/account/ak",
     "models": [["deepseek-ai/DeepSeek-V4.1-Flash", ""]]},
    {"name": "OpenAI", "kind": "openai", "base_url": "https://api.openai.com/v1", "keys": "https://platform.openai.com/api-keys",
     "models": [["gpt-6.1-terra", "省钱"], ["gpt-6.2-sol", "更强"]]},
    {"name": "Google Gemini", "kind": "openai", "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "keys": "https://aistudio.google.com/apikey",
     "models": [["gemini-4-hydrogen", "省钱"], ["gemini-4-neon", "更强"]]},
    {"name": "Anthropic（Claude）", "kind": "anthropic", "base_url": "https://api.anthropic.com", "keys": "https://platform.claude.com/settings/keys",
     "models": [["claude-sonnet-5-6", "省钱"], ["claude-opus-5-6", "更强"]]},
    {"name": "OpenRouter", "kind": "openai", "base_url": "https://openrouter.ai/api/v1", "keys": "https://openrouter.ai/settings/keys",
     "models": [["qwen/qwen3.8-flash", "省钱"], ["google/gemini-4-hydrogen", "更强"]]},
    {"name": "Ollama（本机，数据不出电脑）", "kind": "openai", "base_url": "http://127.0.0.1:11434/v1"},
    {"name": "其他 OpenAI 兼容服务", "kind": "openai", "base_url": ""},
]
DEFAULT_SETTINGS = {"profiles": [], "readers": {"A": None, "B": None, "C": None}, "concurrency": 8, "plugins": []}
LOCK = threading.Lock()


class ProviderError(Exception):
    """fatal=True 表示换下一份也没用（密钥错、模型名错、欠费），整轮应当停下。"""

    def __init__(self, message, fatal=False):
        super().__init__(message)
        self.fatal = fatal


# ---------- 设置 ----------

def load_settings():
    path = home() / "settings.json"
    data = json.loads(path.read_text("utf-8")) if path.exists() else {}
    return json.loads(json.dumps(DEFAULT_SETTINGS)) | data


def save_settings(data):
    path = home() / "settings.json"
    tmp = path.with_suffix(".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def public_settings():
    data = load_settings()
    data["profiles"] = [{k: v for k, v in p.items() if k != "api_key"} | {"has_key": bool(p.get("api_key"))} for p in data["profiles"]]
    judges = [{"id": "plugin:" + j["name"], "name": j["title"], "about": j["about"], "online": j["online"]} for j in registry.all("judge")]
    return data | {"presets": PRESETS, "judges": judges, "kinds": [{"id": m["name"], "name": m["title"]} for m in registry.all("model")]}


def clean_profile(p, old=None):
    url = str(p.get("base_url") or "").strip().rstrip("/")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username:
        raise ValueError("接口地址要以 http:// 或 https:// 开头")
    if not registry.get("model", p.get("kind")):
        raise ValueError(f"接口类型只能是 {'、'.join(m['name'] for m in registry.all('model'))}")
    extra = p.get("extra") or {}
    if not isinstance(extra, dict):
        raise ValueError("附加参数要写成 JSON 对象")
    key = str(p.get("api_key") or "").strip()
    if not key and old:
        # 换了主机就不沿用旧密钥，防止把密钥发到另一个地址
        key = old.get("api_key", "") if urlsplit(old["base_url"]).netloc == parts.netloc else ""
    return {"id": p["id"], "name": str(p.get("name") or "未命名").strip()[:40], "kind": p["kind"], "base_url": url,
            "model": str(p.get("model") or "").strip(), "api_key": key, "extra": extra}


def profile(pid):
    """pid 可以是模型配置，也可以是 plugin:名字（插件判读器）。"""
    if pid and pid.startswith("plugin:"):
        found = registry.get("judge", pid[7:])
        if not found:
            raise ProviderError("这一阅用的插件没有启用", fatal=True)
        return {"kind": "plugin", "name": found["title"], "model": found["title"], "plugin": pid[7:]}
    found = next((p for p in load_settings()["profiles"] if p["id"] == pid), None)
    if not found:
        raise ProviderError("还没有给这一阅选模型，请先到「设置」配置", fatal=True)
    return found


# ---------- 请求 ----------

def http_client(p, connections=10):
    """外网服务沿用系统代理；本机和局域网里的模型直连，避免被代理拦住。"""
    host = urlsplit(p["base_url"]).hostname or ""
    try:
        direct = ipaddress.ip_address(host).is_private
    except ValueError:
        direct = host == "localhost" or host.endswith(".local")
    return httpx.Client(timeout=httpx.Timeout(180, connect=15), limits=httpx.Limits(max_connections=connections), trust_env=not direct)


@builtin.model("openai", "OpenAI 兼容")
class OpenAI:
    """OpenAI 兼容接口。要接新的协议，照这个类写一个插件。"""

    @staticmethod
    def headers(p):
        return {"Authorization": f"Bearer {p['api_key']}"} if p.get("api_key") else {}

    @staticmethod
    def models_url(p):
        return p["base_url"] + "/models"

    @staticmethod
    def request(p, system, text, images):
        """返回 (地址, 请求体)。images 是 base64 的 JPEG。"""
        content = [{"type": "text", "text": text}] + [
            {"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + d}} for d in images]
        return p["base_url"] + "/chat/completions", {
            "model": p["model"], "messages": [{"role": "system", "content": system}, {"role": "user", "content": content}]}

    @staticmethod
    def parse(data):
        """返回 (文本, 是否被截断, 用量)。"""
        choice, usage = data["choices"][0], data.get("usage") or {}
        text = choice["message"].get("content") or ""
        if isinstance(text, list):
            text = "".join(x.get("text", "") for x in text if isinstance(x, dict))
        return text, choice.get("finish_reason") == "length", {"input": usage.get("prompt_tokens") or 0, "output": usage.get("completion_tokens") or 0}


@builtin.model("anthropic", "Anthropic")
class Anthropic:
    @staticmethod
    def headers(p):
        return {"x-api-key": p.get("api_key", ""), "anthropic-version": "2023-06-01"}

    @staticmethod
    def models_url(p):
        return p["base_url"].removesuffix("/v1") + "/v1/models?limit=100"

    @staticmethod
    def request(p, system, text, images):
        content = [{"type": "text", "text": text}] + [
            {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": d}} for d in images]
        return p["base_url"].removesuffix("/v1") + "/v1/messages", {
            "model": p["model"], "max_tokens": 8000, "system": system, "messages": [{"role": "user", "content": content}]}

    @staticmethod
    def parse(data):
        usage = data.get("usage") or {}
        text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
        used = sum(usage.get(k) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        return text, data.get("stop_reason") == "max_tokens", {"input": used, "output": usage.get("output_tokens") or 0}


def adapter_of(p):
    found = registry.get("model", p["kind"])
    if not found:
        raise ProviderError(f"「{p['name']}」用的接口类型 {p['kind']} 不可用，提供它的插件可能停用了", fatal=True)
    return found["run"]


def _explain(r):
    try:
        body = r.json()
        err = body.get("error", body) if isinstance(body, dict) else body
        detail = err.get("message") if isinstance(err, dict) else str(err)
    except ValueError:
        detail = r.text
    hint = {400: "请求被拒绝，可能是模型不支持看图", 401: "密钥不对", 402: "账户余额不足", 403: "没有权限用这个模型",
            404: "接口地址或模型名不对", 413: "图片太大", 429: "请求太频繁或额度用完"}.get(r.status_code, "服务出错")
    return f"{hint}（{r.status_code}）：{str(detail or '')[:240]}"


def list_models(p):
    adapter = adapter_of(p)
    try:
        with http_client(p) as client:
            r = client.get(adapter.models_url(p), headers=adapter.headers(p), timeout=20)
    except httpx.HTTPError as exc:
        raise ProviderError(f"连不上服务：{exc}") from None
    if r.status_code != 200:
        raise ProviderError(_explain(r))
    try:
        return sorted(m["id"] for m in r.json()["data"])
    except (ValueError, KeyError, TypeError):
        raise ProviderError("这个服务没有提供模型列表，请手动填写模型名") from None


def chat(p, system, text, images, client=None, stop=None, retries=4, careful=False):
    """发一次图文请求，返回 (文本, {"input", "output"})。限流和临时故障自动退避重试。careful=True 时允许模型深度思考。"""
    if not p["model"]:
        raise ProviderError(f"「{p['name']}」还没填模型名", fatal=True)
    adapter = adapter_of(p)
    url, body = adapter.request(p, system, text, [base64.b64encode(i).decode() for i in images])
    quick = next((x["quick"] for x in PRESETS if x.get("quick") and x["base_url"] == p["base_url"]), {})
    extra = p.get("extra") or {}
    body |= {k: v for k, v in extra.items() if k not in quick} if careful else quick | extra
    own = client is None
    client = client or http_client(p)
    try:
        for attempt in range(retries + 1):
            wait = min(40, 2 ** attempt * 1.5) * random.uniform(0.7, 1.3)
            try:
                r = client.post(url, headers=adapter.headers(p), json=body)
            except httpx.HTTPError as exc:
                error = ProviderError(f"「{p['name']}」等了太久没回应" if isinstance(exc, httpx.TimeoutException) else f"连不上「{p['name']}」，检查网络和接口地址")
            else:
                if r.status_code == 200:
                    return _answer(adapter, r)
                error = ProviderError(_explain(r), fatal=r.status_code in (401, 402, 403, 404))
                if r.status_code not in (408, 409, 429) and r.status_code < 500:
                    raise error
                try:
                    wait = min(90, max(wait, float(r.headers.get("retry-after", 0))))
                except ValueError:
                    pass
            if attempt == retries:
                raise error
            if stop is not None and stop.wait(wait):
                raise ProviderError("已停止")
            if stop is None:
                time.sleep(wait)
    finally:
        if own:
            client.close()


def _answer(adapter, r):
    try:
        text, cut, used = adapter.parse(r.json())
    except (ValueError, KeyError, IndexError, TypeError, AttributeError):
        raise ProviderError("服务返回的格式看不懂，请确认接口类型选对了") from None
    if cut:
        raise ProviderError("模型输出被截断，请在附加参数里调大输出上限")
    return text, used


def vision_test(p):
    """发一张随机四位数的图，能读对才说明这个模型真的能看图。"""
    import io

    from PIL import Image, ImageDraw, ImageFont
    code = str(random.randint(1000, 9999))
    img = Image.new("RGB", (420, 180), "white")
    ImageDraw.Draw(img).text((70, 30), code, fill="black", font=ImageFont.load_default(size=110))
    buf = io.BytesIO()
    img.save(buf, "JPEG")
    start = time.time()
    text, _ = chat(p, "你是识图助手。", "图里是哪四位数字？只回答数字。", [buf.getvalue()], retries=1)
    return {"ok": code in text.replace(" ", ""), "expected": code, "got": text.strip()[:80], "seconds": round(time.time() - start, 1)}
