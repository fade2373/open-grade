"""多语言。词典是 static/lang/<语言>.json，网页和后台共用，键就是中文原文。

每场考试有自己的语言（info.lang），导出、演示和 AI 写的说明都跟着它走。
后台报错和进度始终用中文写，网页显示时再翻译，所以抛错的地方不用管语言。
"""
import functools
import json
import re
from pathlib import Path

FOLDER = Path(__file__).parent / "static" / "lang"


@functools.cache
def words(lang):
    file = FOLDER / f"{lang}.json"
    return json.loads(file.read_text("utf-8")) if re.fullmatch(r"[a-z]{2}(-[A-Za-z]+)?", lang) and file.exists() else {}


@functools.cache
def langs():
    return ["zh", *sorted(f.stem for f in FOLDER.glob("*.json"))]


def of(st):
    """考试状态或 info 对应的语言。老考试没有记，按中文算。"""
    return st.get("info", st).get("lang") or "zh"


def tr(lang, text, *args):
    return re.sub(r"\{(\d+)\}", lambda m: str(args[int(m[1])]), words(lang).get(text, text)) if args else words(lang).get(text, text)


def aliases(names):
    """每种语言的写法 → 中文写法，读表头时用。"""
    return {tr(x, n).lower(): n for n in names for x in langs()}


def ask_in(lang):
    """附在提示词后面：让 AI 用考试的语言写说明。"""
    return "" if lang == "zh" else f"\n\nWrite every explanation (reason, doubt, criterion, why, teach, overall) in {tr(lang, '@name')}. Keep the student's answer in `text` exactly as written."
