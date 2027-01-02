"""读 Word（.docx）里的答案：按顺序取出文字、表格、公式和插图，交给 AI 整理。"""
import io
import posixpath
import zipfile
from xml.etree import ElementTree

from PIL import Image

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
M = "{http://schemas.openxmlformats.org/officeDocument/2006/math}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
MAX_XML = 50 << 20


class WordError(ValueError):
    pass


def read(name, content):
    """返回 (文字, [图片])。文字里用 [图1] 标出插图的位置。"""
    try:
        with zipfile.ZipFile(io.BytesIO(content)) as z:
            if z.getinfo("word/document.xml").file_size > MAX_XML:
                raise WordError(f"{name} 太大了，请只留答案部分")
            raw, links = z.read("word/document.xml"), _links(z)
            if b"<!DOCTYPE" in raw[:2000]:
                raise WordError(f"{name} 打不开，请另存为 PDF 再传")
            images = []

            def picture(rid):
                try:
                    img = Image.open(io.BytesIO(z.read(links[rid])))
                    img.load()
                except (KeyError, OSError, ValueError, Image.DecompressionBombError):
                    return "[图没读出来]"   # 老式矢量图，AI 也看不了
                flat = Image.new("RGB", img.size, "white")
                flat.paste(img.convert("RGBA"), mask=img.convert("RGBA").getchannel("A"))
                images.append(flat)
                return f"[图{len(images)}]"

            body = ElementTree.fromstring(raw).find(W + "body")
            text = "\n".join(_blocks(body, picture))
    except (zipfile.BadZipFile, KeyError, ElementTree.ParseError, TypeError):
        raise WordError(f"{name} 打不开，请另存为 PDF 再传") from None
    return text.strip(), images


def _links(z):
    path = "word/_rels/document.xml.rels"
    if path not in z.namelist():
        return {}
    return {r.get("Id"): posixpath.normpath(posixpath.join("word", r.get("Target", ""))).lstrip("/")
            for r in ElementTree.fromstring(z.read(path)) if r.get("TargetMode") != "External"}


def _blocks(node, picture):
    for x in node:
        if x.tag == W + "p":
            yield _text(x, picture).strip()
        elif x.tag == W + "tbl":
            for row in x.iter(W + "tr"):
                yield " | ".join(" ".join(t for t in _blocks(cell, picture) if t) for cell in row.findall(W + "tc"))
        elif x.tag in (W + "sdt", W + "sdtContent"):
            yield from _blocks(x, picture)


def _text(x, picture):
    def inner(node):
        return "".join(_text(c, picture) for c in node) if node is not None else ""

    def part(tag):
        return inner(x.find(M + tag))

    tag = x.tag
    if tag in (W + "t", M + "t"):
        return x.text or ""
    if tag == W + "tab":
        return "\t"
    if tag in (W + "br", W + "cr"):
        return "\n"
    if tag == M + "f":
        return f"({part('num')})/({part('den')})"
    if tag == M + "sSup":
        return f"{part('e')}^({part('sup')})"
    if tag == M + "sSub":
        return f"{part('e')}_({part('sub')})"
    if tag == M + "rad":
        return f"√({part('e')})"
    if tag.endswith("}blip") and x.get(R + "embed"):
        return picture(x.get(R + "embed"))
    if tag.endswith("}imagedata") and x.get(R + "id"):
        return picture(x.get(R + "id"))
    if tag.endswith("}Fallback") or tag == W + "del":   # 同一张图的备用写法、修订里已删的字
        return ""
    return inner(x)
