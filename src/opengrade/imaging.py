"""扫描件处理：PDF/图片转页、对齐到答题卡模板、按框切题、遮盖姓名区。"""
import hashlib
import io
import os
import uuid
import zipfile
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageDraw, ImageOps

DPI = 200
MAX_SIDE = 3400
MAX_PAGES = 2000
IMAGE_TYPES = (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff")
Image.MAX_IMAGE_PIXELS = 120_000_000


class ImageError(ValueError):
    pass


def _fit(img):
    img = ImageOps.exif_transpose(img).convert("RGB")
    if max(img.size) > MAX_SIDE:
        img.thumbnail((MAX_SIDE, MAX_SIDE), Image.LANCZOS)
    return img


def pages_of(name, content):
    """逐页产出 (图像, 毫米尺寸或 None)。支持 PDF、图片、图片压缩包。"""
    lower = name.lower()
    try:
        if lower.endswith(".pdf"):
            doc = pdfium.PdfDocument(content)
            try:
                if len(doc) > MAX_PAGES:
                    raise ImageError(f"{name} 超过 {MAX_PAGES} 页，请拆开上传")
                for page in doc:
                    w, h = page.get_size()
                    scale = min(DPI / 72, MAX_SIDE / max(w, h))
                    yield _fit(page.render(scale=scale).to_pil()), [round(w / 72 * 25.4, 2), round(h / 72 * 25.4, 2)]
            finally:
                doc.close()
        elif lower.endswith(IMAGE_TYPES):
            with Image.open(io.BytesIO(content)) as img:
                for i in range(getattr(img, "n_frames", 1)):
                    img.seek(i)
                    yield _fit(img.copy()), None
        elif lower.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(content)) as z:
                infos = sorted((i for i in z.infolist() if not i.is_dir() and i.filename.lower().endswith(IMAGE_TYPES + (".pdf",))
                                and not i.filename.startswith("__MACOSX")), key=lambda i: i.filename)
                if not infos or len(infos) > MAX_PAGES or sum(i.file_size for i in infos) > 4 << 30:
                    raise ImageError(f"{name} 里没有图片，或内容过大")
                for info in infos:
                    yield from pages_of(info.filename, z.read(info))
        elif lower.endswith((".doc", ".docx", ".wps")):
            raise ImageError(f"{name} 是 Word 文件，请先另存为 PDF 再选")
        else:
            raise ImageError(f"{name} 不是支持的格式，请用 PDF、JPG、PNG 或它们的 ZIP")
    except (pdfium.PdfiumError, zipfile.BadZipFile, Image.UnidentifiedImageError, Image.DecompressionBombError, OSError) as exc:
        raise ImageError(f"{name} 打不开：{exc}") from None


def save_jpg(img, path, quality=88):
    img.save(path, "JPEG", quality=quality, optimize=True)


def to_jpg(img, quality=88):
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()


# ---------- 对齐 ----------

FEATURE_SIDE = 1100


@lru_cache(maxsize=32)
def _template_features(path, mtime):
    del mtime  # 只用于让缓存随文件更新
    gray = np.asarray(Image.open(path).convert("L"))
    return _features(gray) + (gray.shape,)


def _features(gray):
    scale = FEATURE_SIDE / min(gray.shape)  # 按短边缩放，横着扫的页面精度才一样
    small = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    kp, des = cv2.ORB_create(4000, fastThreshold=12).detectAndCompute(small, None)
    if not kp:
        return np.empty((0, 2), np.float32), des
    ratio = np.float32([gray.shape[1] / small.shape[1], gray.shape[0] / small.shape[0]])
    return (np.float32([k.pt for k in kp]) + 0.5) * ratio - 0.5, des  # 像素中心在 0.5，不修正的话横扫页会偏一个像素


def _match(src, dst, limit):
    """两组特征求变换。返回 (3×3 矩阵或 None, 内点数, 内点在模板上的分布范围)。能用仿射就不用透视，更稳。"""
    (spts, sdes), (tpts, tdes) = src, dst
    if tdes is None or sdes is None or len(tpts) < 30 or len(spts) < 30:
        return None, 0, None
    pairs = cv2.BFMatcher(cv2.NORM_HAMMING).knnMatch(sdes, tdes, k=2)
    good = [p[0] for p in pairs if len(p) == 2 and p[0].distance < 0.78 * p[1].distance]
    if len(good) < 20:
        return None, len(good), None
    a, b = np.float32([spts[m.queryIdx] for m in good]), np.float32([tpts[m.trainIdx] for m in good])
    affine, a_mask = cv2.estimateAffine2D(a, b, method=cv2.RANSAC, ransacReprojThreshold=limit, maxIters=5000)
    homo, h_mask = cv2.findHomography(a, b, cv2.RANSAC, limit, maxIters=5000)
    a_in, h_in = (int(m.sum()) if x is not None else 0 for x, m in ((affine, a_mask), (homo, h_mask)))
    use_affine = affine is not None and a_in >= 0.85 * h_in
    matrix, inliers, mask = (np.vstack([affine, [0, 0, 1]]), a_in, a_mask) if use_affine else (homo, h_in, h_mask)
    if matrix is None or inliers < 20:
        return None, inliers, None
    return matrix, inliers, np.ptp(b[mask.ravel() == 1], axis=0)


def _blocks(gray):
    """页面上的实心小黑块（定位标记）的中心。和周围比深浅，复印机灰条纹不影响。"""
    h, w = gray.shape
    side = max(17, int(min(w, h) * .12) // 2 * 2 + 1)
    dark = ((gray < cv2.boxFilter(gray, cv2.CV_32F, (side, side)) * .72) & (gray < 200)).astype(np.uint8)
    _, _, stats, _ = cv2.connectedComponentsWithStats(dark, connectivity=8)
    return [(float(x + bw / 2), float(y + bh / 2)) for x, y, bw, bh, area in stats[1:]
            if w * h * 4e-5 < bw * bh < w * h * 4e-3 and .4 < bw / bh < 2.5 and area > bw * bh * .8]


def _rectangle(points, size, ratio=None):
    """从黑块里挑出围成长方形的四个：左上、右上、右下、左下。ratio 是要求的宽高比，不给就要最大的那个。"""
    w, h = size
    sides = [(a, b) for a in points for b in points if w * .3 < b[0] - a[0] and abs(b[1] - a[1]) < h * .08]
    best = None
    for a, b in sides:
        for d, c in sides:
            tall, wide = (d[1] - a[1] + c[1] - b[1]) / 2, (b[0] - a[0] + c[0] - d[0]) / 2
            if tall < h * .3 or max(abs(d[0] - a[0]), abs(c[0] - b[0])) > w * .1:
                continue
            bent = abs((b[0] - a[0]) - (c[0] - d[0])) / wide + abs((d[1] - a[1]) - (c[1] - b[1])) / tall
            cost = bent + (abs(wide / tall - ratio) / ratio if ratio else -tall * wide / (w * h))
            if bent < .1 and (not ratio or abs(wide / tall - ratio) < ratio * .1) and (best is None or cost < best[0]):
                best = cost, np.float32([a, b, c, d])
    return None if best is None else best[1]


def _by_blocks(template, page):
    """靠四角黑块对齐。填涂卡上全是一样的小格子，特征点认不出来，要靠这个。返回 (矩阵, 像不像) 或 None。"""
    marks, seen = _blocks(template), _blocks(page)
    if not 4 <= len(marks) <= 60 or not 4 <= len(seen) <= 60:
        return None
    th, tw = template.shape
    want = _rectangle(marks, (tw, th))
    if want is None:
        return None
    ratio = np.linalg.norm(want[1] - want[0]) / np.linalg.norm(want[3] - want[0])
    got = _rectangle(seen, page.shape[::-1], ratio)
    if got is None:
        return None

    def soft(gray):     # 糊一点再比，差一两个像素也不要紧
        small = cv2.resize(gray, (tw // 4, th // 4), interpolation=cv2.INTER_AREA).astype(np.float32)
        return (small - cv2.blur(small, (61, 61))).ravel()

    base, best = soft(template), None
    for turn in (0, 2):     # 正着放，或倒过来
        m = cv2.getPerspectiveTransform(np.roll(got, -turn, axis=0), want)
        like = float(np.corrcoef(base, soft(cv2.warpPerspective(page, m, (tw, th), borderValue=255)))[0, 1])
        if best is None or like > best[1]:
            best = m, like
    return best if best[1] > .3 else None


def align(template_path, img):
    """把扫描页摆正到模板坐标。返回 (图像, {"ok", "inliers", "note"})。

    旋转、缩放、平移和轻微透视都能处理；对不准时退回等比缩放，并标记给老师核对。
    """
    template_path = Path(template_path)
    tpts, tdes, (th, tw) = _template_features(str(template_path), template_path.stat().st_mtime_ns)
    rgb = np.asarray(img)

    def warp(m, area=1):
        return cv2.warpPerspective(rgb, m, (tw, th), flags=cv2.INTER_AREA if area > 1 else cv2.INTER_CUBIC,
                                   borderMode=cv2.BORDER_CONSTANT, borderValue=(255, 255, 255))

    def fallback(note):
        found = _by_blocks(np.asarray(Image.open(template_path).convert("L")), gray)
        if found:
            return Image.fromarray(warp(found[0])), {"ok": True, "inliers": inliers, "note": ""}
        return ImageOps.pad(img, (tw, th), color="white"), {"ok": False, "inliers": inliers, "note": note}

    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    matrix, inliers, _ = _match(_features(gray), (tpts, tdes), tw / 350)
    if matrix is None:
        return fallback("和模板对不上，可能放错了页、不是同一份答题卡，或页面上印刷内容太少")
    # 模板四角映回扫描页，检查形状是否合理
    corners = cv2.perspectiveTransform(np.float32([[[0, 0], [tw, 0], [tw, th], [0, th]]]), np.linalg.inv(matrix))[0]
    sides = [np.linalg.norm(corners[i] - corners[(i + 1) % 4]) for i in range(4)]
    area = abs(cv2.contourArea(corners)) / (rgb.shape[0] * rgb.shape[1])
    if (not cv2.isContourConvex(corners) or not 0.25 < area < 4 or min(sides[0], sides[2]) < 0.75 * max(sides[0], sides[2])
            or min(sides[1], sides[3]) < 0.75 * max(sides[1], sides[3])):
        return fallback("算出的位置明显变形")
    # 摆正后再匹配一次，消掉大角度旋转留下的一两个像素误差；从原图一次变换，不损失清晰度
    fine, again, spread = _match(_features(cv2.cvtColor(warp(matrix), cv2.COLOR_RGB2GRAY)), (tpts, tdes), tw / 800)
    if fine is None or np.abs(cv2.perspectiveTransform(np.float32([[[0, 0], [tw, th]]]), fine)[0] - [[0, 0], [tw, th]]).max() > tw / 60:
        return fallback("定位点不足，位置不可靠")
    inliers = again
    ok = inliers >= 35 and (spread / [tw, th]).min() > 0.35
    return Image.fromarray(warp(fine @ matrix, area)), {"ok": bool(ok), "inliers": inliers, "note": "" if ok else "定位点偏少或集中在一角"}


# ---------- 切题 ----------

@lru_cache(maxsize=48)
def _page(path):
    with Image.open(path) as img:
        return img.convert("RGB")


def page_image(path, masks=()):
    img = path if isinstance(path, Image.Image) else _page(str(path))
    if masks:
        img = img.copy()
        draw = ImageDraw.Draw(img)
        for m in masks:
            draw.rectangle(pixels(m, img.size), fill=(225, 225, 225))
    return img


def pixels(box, size, pad=0.0):
    w, h = size
    return (max(0, round((box["x"] - pad) * w)), max(0, round((box["y"] - pad) * h)),
            min(w, round((box["x"] + box["w"] + pad) * w)), min(h, round((box["y"] + box["h"] + pad) * h)))


def private_areas(template):
    """发给阅卷模型前要涂掉的区域：姓名区和考号区。"""
    return template["masks"] + ([template["number"]] if template.get("number") else [])


def crop(page_paths, boxes, masks=(), pad=0.006):
    """把一道题的一个或多个框切出来，竖着拼成一张图。masks 内的区域（姓名）先涂掉。page_paths 是各页的文件，或已经打开的图。"""
    parts = []
    for b in boxes:
        if b["page"] >= len(page_paths):
            raise ImageError(f"这份试卷缺第 {b['page'] + 1} 页")
        img = page_image(page_paths[b["page"]], [m for m in masks if m["page"] == b["page"]])
        parts.append(img.crop(pixels(b, img.size, pad)))
    if len(parts) == 1:
        return parts[0]
    gap = 12
    sheet = Image.new("RGB", (max(p.width for p in parts), sum(p.height for p in parts) + gap * (len(parts) - 1)), "white")
    y = 0
    for p in parts:
        sheet.paste(p, (0, y))
        y += p.height + gap
    return sheet


def shrink(img, side):
    if max(img.size) > side:
        img = img.copy()
        img.thumbnail((side, side), Image.LANCZOS)
    return img


def place(exam, template_file, raw):
    """把一页原图对齐后存进考试目录，返回试卷页记录。"""
    with Image.open(raw) as src:
        img, info = align(exam.dir / "template" / template_file, src.convert("RGB"))
    content = to_jpg(img, 88)
    name = f"{uuid.uuid4().hex[:12]}.jpg"
    (exam.dir / "pages" / name).write_bytes(content)
    return {"file": name, "key": digest(content), "raw": raw.relative_to(exam.dir).as_posix(), **info}


def workers():
    """对齐可以多核并行，留一个核给界面。"""
    return max(1, min(6, (os.cpu_count() or 2) - 1))


def digest(content):
    return hashlib.sha256(content).hexdigest()[:16]
