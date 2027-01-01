"""生成演示考试：题目自编、学生虚构、笔迹由开源字体（SIL OFL）合成，不含任何真实学生信息。

用法：python tools/build_demo.py <字体目录> [en]，加 en 生成英文版，文字在 demo_en.py
字体目录需含 LongCang-Regular.ttf、ZhiMangXing-Regular.ttf、MaShanZheng-Regular.ttf（Google Fonts）
和 SourceHanSerifCN-SemiBold.otf（思源宋体）；英文版另需 Caveat.ttf、Kalam.ttf、PatrickHand.ttf。
生成结果写入 src/opengrade/demo_data。
"""
import io
import json
import math
import random
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FONTS = Path(sys.argv[1])
EN = "en" in sys.argv[2:]
OUT = Path(__file__).resolve().parents[1] / "src/opengrade/demo_data" / ("en" if EN else "")
W, H = 1240, 1754
INK = (38, 52, 104)


def serif(size):
    return ImageFont.truetype(FONTS / "SourceHanSerifCN-SemiBold.otf", size)


TITLE, SUBJECT = "物理随堂检测（演示）", "物理"
NAME, CLASS = "演示{:02d}", "示例班"
HAND = ["LongCang-Regular.ttf", "ZhiMangXing-Regular.ttf", "MaShanZheng-Regular.ttf"]

RUBRIC = {"instruction": "错别字不影响物理意义的不扣分；计算题结果不带单位扣 1 分。", "questions": [
    {"id": "选择题", "title": "1–5 单选，6 多选", "type": "choice", "points": [
        {"id": "1", "max": 2, "answer": "B"}, {"id": "2", "max": 2, "answer": "C"}, {"id": "3", "max": 2, "answer": "A"},
        {"id": "4", "max": 2, "answer": "D"}, {"id": "5", "max": 2, "answer": "B"}, {"id": "6", "max": 2, "levels": [0, 1, 2], "answer": "ACD"}]},
    {"id": "7", "title": "冰糕“冒白气”", "type": "fill", "stem": "夏天，冰糕周围会“冒白气”，这是空气中的水蒸气遇冷发生____形成的小水滴，此过程____热。", "points": [
        {"id": "7.1", "label": "(1)", "max": 2, "levels": [0, 2], "answer": "液化", "criterion": "写出“液化”得分；写“凝结”“凝固”不得分"},
        {"id": "7.2", "label": "(2)", "max": 2, "levels": [0, 2], "answer": "放", "criterion": "写“放”或“放出”得分"}]},
    {"id": "8", "title": "平面镜成像", "type": "fill", "stem": "小明站在平面镜前 2 m 处，像到他的距离是____m；他向镜子走近，像的大小____。", "points": [
        {"id": "8.1", "label": "(1)", "max": 2, "levels": [0, 2], "answer": "4", "criterion": "4 或 4 m 均可"},
        {"id": "8.2", "label": "(2)", "max": 2, "levels": [0, 2], "answer": "不变", "criterion": "“不变”“一样大”等同义表达均可"}]},
    {"id": "9", "title": "光的反射作图", "type": "drawing", "stem": "一束光斜射到平面镜上的 O 点，画出法线和反射光线。", "points": [
        {"id": "9.1", "label": "(1)", "max": 2, "levels": [0, 1, 2], "criterion": "反射角等于入射角 1 分，反射光线带箭头 1 分"},
        {"id": "9.2", "label": "(2)", "max": 1, "levels": [0, 1], "criterion": "法线画成虚线且垂直于镜面 1 分"}]},
    {"id": "10", "title": "平均速度计算", "type": "open", "stem": "一辆汽车 0.5 h 行驶 36 km，求它的平均速度，合多少 m/s？", "points": [
        {"id": "10.1", "label": "(1)", "max": 3, "levels": [0, 1, 2, 3], "answer": "v = s/t = 36 km / 0.5 h = 72 km/h", "criterion": "公式 1 分，代入 1 分，结果带单位 1 分"},
        {"id": "10.2", "label": "(2)", "max": 2, "levels": [0, 1, 2], "answer": "20 m/s", "criterion": "换算过程 1 分，结果带单位 1 分"}]},
    {"id": "11", "title": "解释现象", "type": "open", "stem": "湿衣服放在通风的地方干得快，为什么？", "points": [
        {"id": "11.1", "max": 4, "levels": [0, 2, 4], "answer": "通风加快了衣服表面空气流动，使水分蒸发加快",
         "criterion": "答出“空气流动快”2 分，答出“蒸发加快”2 分。只说“有风”而没提蒸发，给 2 分"}]}]}

# 每题若干种作答：文本、应得分、两阅偏差。偏差写成 {阅次: (状态, 分, 疑问)}
C7 = [("液化", 2, {}), ("凝结", 0, {"B": ("ok", 2, "")}), ("汽化", 0, {}), ("夜化", 2, {"A": ("ok", 2, ""), "B": ("ok", 0, "")}), ("", 0, {})]
C72 = [("放", 2, {}), ("吸", 0, {}), ("放出", 2, {})]
C81 = [("4", 2, {}), ("2", 0, {}), ("4m", 2, {})]
C82 = [("不变", 2, {}), ("变大", 0, {}), ("一样大", 2, {"B": ("dispute", None, "标准写的是“不变”，不确定同义表达是否给分")})]
C10 = [(["v=s/t=36km/0.5h=72km/h", "72÷3.6=20m/s"], 3, 2, {}), (["36÷0.5=72", "72÷3.6=20"], 1, 1, {"B": ("ok", 2, "")}),
       (["v=s/t=36/0.5=72km/h", "=72000m/s"], 3, 0, {}), (["v=36×0.5=18km/h", ""], 0, 0, {"A": ("ok", 1, "")}),
       (["v=s/t=36km/0.5h=72km/h", "=20"], 3, 1, {})]
C11 = [(["通风使衣服表面空气流动加快，", "水分蒸发得更快"], 4, {}), (["因为有风，所以干得快"], 2, {"B": ("ok", 0, "")}),
       (["风把水吹走了"], 0, {"A": ("dispute", None, "“吹走”能不能算空气流动，标准没写")}), (["空气流动快，蒸发就快"], 4, {}),
       (["温度高，蒸发快"], 2, {"B": ("ok", 0, "")}), ([""], 0, {})]
DRAW = {"good": ("法线为虚线并垂直镜面，反射角等于入射角，箭头向外", 2, 1, {}),
        "noarrow": ("画了法线和反射光线，反射光线没有箭头", 1, 1, {"A": ("ok", 2, "")}),
        "nonormal": ("只画了反射光线，没有画法线", 2, 0, {}),
        "wrong": ("反射光线明显偏高，与入射角不等，有箭头", 1, 1, {"B": ("ok", 0, "")})}

T = {
    "head": "物理随堂检测 · 答题卡", "sub": "满分 32 分    （OpenGrade 演示卷，内容与学生均为虚构）",
    "who": [(115, "姓名：______________     班级：__________     得分：")],
    "h1": "一、选择题（每题 2 分，第 6 题为多选，漏选得 1 分）",
    "qs": ["1. 下列物态变化中，需要吸热的是（A 凝固  B 熔化  C 液化  D 凝华）", "2. 声音在下列介质中传播最快的是（A 空气  B 水  C 钢铁  D 真空）",
           "3. 下列属于光的直线传播的是（A 影子  B 倒影  C 彩虹  D 放大镜）", "4. 下列物体属于光源的是（A 月亮  B 镜子  C 银幕  D 太阳）",
           "5. 正常人的体温约为（A 27℃  B 37℃  C 47℃  D 57℃）", "6. 能加快蒸发的做法有（A 升温  B 密封  C 通风  D 摊开）"],
    "h2": "二、填空题（每空 2 分）",
    "7a": "7. 夏天，冰糕周围会“冒白气”，这是空气中的水蒸气遇冷", "7b": ["发生 (1) ", "____________", " 形成的小水滴，此过程 (2) ", "____________", " 热。"],
    "8a": ["8. 小明站在平面镜前 2 m 处，像到他的距离是 (1) ", "____________", " m；"], "8b": ["他向镜子走近，像的大小 (2) ", "____________", " 。"],
    "h3": "三、作图题（3 分）", "9": "9. 一束光斜射到平面镜上的 O 点，画出法线和反射光线。",
    "h4": "四、解答题（共 9 分）", "10": "10. 一辆汽车 0.5 h 行驶 36 km。(1) 求它的平均速度；(2) 合多少 m/s？",
    "11": "11. 湿衣服放在通风的地方干得快，为什么？（4 分）", "id": "考号填涂（两位）", "draft": "草稿区（不计分）",
    "dispute": "标准没有写明这种说法，请老师定口径", "near": "表述接近标准，从宽给分", "miss": "没有达到判据要求", "none": "未作答",
    "7.1": ("写出液化", "没有写出液化"), "7.2": ("判断为放热", "应为放热"), "8.1": ("像距与物距相等，合计 4 m", "应为 4 m"), "8.2": ("判断正确", "像的大小不变"),
    "9.1": ("角度正确，带箭头", "角度或箭头有一项不符"), "9.2": ("虚线法线垂直镜面", "没有画法线"),
    "10.1": ("公式、代入、结果和单位齐全", "公式、代入或单位有缺漏"), "10.2": ("换算正确", "换算或单位有误"), "11.1": ("答出空气流动加快和蒸发加快", "只答出其中一点或没有答到要点"),
}
# 填空处落笔的位置
AT = {"7.1": (265, 950), "7.2": (780, 950), "8.1": (770, 1075), "8.2": (525, 1150)}
if EN:
    import demo_en
    globals().update({k: v for k, v in vars(demo_en).items() if k.isupper() or k[0] == "C"})
    for a, b, parts, x, y in (("7.1", "7.2", T["7b"], 126, 950), ("8.1", None, T["8a"], 90, 1075), ("8.2", None, T["8b"], 126, 1150)):
        AT[a] = (round(x + serif(26).getlength(parts[0])) + 14, y)
        if b:
            AT[b] = (round(x + serif(26).getlength("".join(parts[:3]))) + 14, y)

KEY = ["B", "C", "A", "D", "B", "ACD"]
PLAN = [  # 选择题作答, 7.1, 7.2, 8.1, 8.2, 作图, 10, 11
    (KEY, 0, 0, 0, 0, "good", 0, 0), (["B", "C", "A", "D", "B", "AC"], 0, 0, 0, 2, "noarrow", 1, 3),
    (["B", "C", "B", "D", "B", "ACD"], 1, 0, 0, 0, "good", 2, 1), (["B", "A", "A", "D", "C", "AD"], 2, 1, 1, 1, "nonormal", 3, 2),
    (["B", "C", "A", "D", "B", "ACD"], 3, 0, 2, 0, "wrong", 0, 3), (["D", "C", "A", "B", "B", "ABC"], 0, 2, 0, 0, "good", 4, 4),
    (["B", "C", "A", "D", "", "CD"], 0, 0, 1, 2, "noarrow", 0, 1), (["B", "C", "A", "D", "B", "ACD"], 0, 0, 0, 0, "good", 0, 0),
    (["B", "B", "A", "D", "B", "A"], 4, 1, 1, 1, "nonormal", 1, 5), (["B", "C", "A", "D", "B", "ACD"], 1, 0, 2, 0, "good", 2, 3),
    (["C", "C", "A", "A", "B", "AC"], 0, 0, 0, 2, "wrong", 4, 1), (["B", "C", "A", "D", "B", "ACD"], 0, 2, 0, 0, "good", 0, 3)]


def template():
    a, b = Image.new("RGB", (W, H), "white"), Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(a)
    d.text((W / 2, 92), T["head"], font=serif(44), fill="black", anchor="mm")
    d.text((W / 2, 146), T["sub"], font=serif(21), fill=(90, 90, 90), anchor="mm")
    d.rectangle((90, 185, 1150, 262), outline="black", width=2)
    for x, t in T["who"]:
        d.text((x, 206), t, font=serif(27), fill="black")
    for x, y in ((40, 40), (W - 70, 40), (40, H - 70), (W - 70, H - 70)):
        d.rectangle((x, y, x + 30, y + 30), fill="black")
        ImageDraw.Draw(b).rectangle((x, y, x + 30, y + 30), fill="black")
    d.text((90, 300), T["h1"], font=serif(28), fill="black")
    for i, t in enumerate(T["qs"]):
        d.text((110, 352 + i * 44), t, font=serif(23), fill=(40, 40, 40))
    for i in range(6):
        x = 110 + i * 170
        d.rectangle((x, 638, x + 170, 684), outline="black", width=2)
        d.rectangle((x, 684, x + 170, 768), outline="black", width=2)
        d.text((x + 85, 661), str(i + 1), font=serif(25), fill="black", anchor="mm")
    d.text((90, 830), T["h2"], font=serif(28), fill="black")
    d.text((90, 890), T["7a"], font=serif(26), fill="black")
    d.text((126, 965), "".join(T["7b"]), font=serif(26), fill="black")
    d.text((90, 1090), "".join(T["8a"]), font=serif(26), fill="black")
    d.text((126, 1165), "".join(T["8b"]), font=serif(26), fill="black")
    d.text((90, 1290), T["h3"], font=serif(28), fill="black")
    d.text((90, 1340), T["9"], font=serif(26), fill="black")
    mx, my = 620, 1650
    d.line((300, my, 940, my), fill="black", width=5)
    for x in range(310, 940, 24):
        d.line((x, my + 16, x + 14, my + 2), fill="black", width=2)
    d.text((mx + 6, my + 14), "O", font=serif(26), fill="black")
    arrow(d, (mx - 260, my - 190), (mx, my), (0, 0, 0), 4, 0.5)
    d = ImageDraw.Draw(b)
    d.text((90, 110), T["h4"], font=serif(28), fill="black")
    d.text((90, 170), T["10"], font=serif(26), fill="black")
    d.text((90, 760), T["11"], font=serif(26), fill="black")
    for y in (900, 985, 1070):
        d.line((110, y, 1130, y), fill=(150, 150, 150), width=2)
    d.text((90, 1395), T["id"], font=serif(24), fill="black")
    for c in range(2):
        for r in range(10):
            x, y = bubble(c, r)
            d.rounded_rectangle((x - 17, y - 9, x + 17, y + 9), 8, outline=(90, 90, 90), width=2)
            d.text((x, y), str(r), font=serif(13), fill=(120, 120, 120), anchor="mm")
    d.rectangle((90, 1180, 1150, 1330), outline=(170, 170, 170), width=2)
    d.text((110, 1195), T["draft"], font=serif(21), fill=(130, 130, 130))
    return a, b


def bubble(col, row):
    """第 col 位、数字 row 的填涂中心。"""
    return 350 + col * 60, 1394 + row * 30


def arrow(d, p, q, color, width, at):
    d.line((*p, *q), fill=color, width=width)
    ang = math.atan2(q[1] - p[1], q[0] - p[0])
    x, y = p[0] + (q[0] - p[0]) * at, p[1] + (q[1] - p[1]) * at
    for s in (2.68, -2.68):
        d.line((x, y, x + 24 * math.cos(ang + s), y + 24 * math.sin(ang + s)), fill=color, width=width)


def write(img, rng, font, xy, text, size):
    x, y = xy
    for ch in text:
        latin = ch.isascii()
        f = ImageFont.truetype(FONTS / (font if EN else HAND[0] if latin else font), int(size * (1.12 if latin and not EN else 1) * rng.uniform(0.94, 1.06)))
        tile = Image.new("L", (size * 2, size * 2), 0)
        ImageDraw.Draw(tile).text((size // 2, size // 3), ch, font=f, fill=rng.randint(215, 255))
        if ch in "=÷×/℃—":
            tile = Image.new("L", (size * 2, size * 2), 0)
            g, c, r = ImageDraw.Draw(tile), size, size * 0.24
            if ch == "=":
                g.line((c - r, c - 5, c + r, c - 7), fill=240, width=3), g.line((c - r, c + 7, c + r, c + 5), fill=240, width=3)
            elif ch == "/":
                g.line((c - r * 0.6, c + r * 1.5, c + r * 0.7, c - r * 1.5), fill=240, width=3)
            elif ch == "×":
                g.line((c - r, c - r, c + r, c + r), fill=240, width=3), g.line((c - r, c + r, c + r, c - r), fill=240, width=3)
            elif ch == "÷":
                g.line((c - r, c, c + r, c), fill=240, width=3), g.ellipse((c - 3, c - 13, c + 3, c - 7), fill=240), g.ellipse((c - 3, c + 7, c + 3, c + 13), fill=240)
        tile = tile.rotate(rng.uniform(-5, 5), Image.BICUBIC)
        box = tile.getbbox() or (0, 0, size // (4 if EN else 2), 1)
        img.paste(Image.new("RGB", tile.size, INK), (round(x - box[0]), round(y - size / 3 + rng.uniform(-3, 3))), tile)
        x += box[2] - box[0] + size * 0.07
    return x


def paper(n, plan, pages, spots):
    """spots 收集每个评分点的作答位置（页，左，上，右，下），单位像素。"""
    rng = random.Random(7000 + n)
    a, b = (p.copy() for p in pages)
    font = HAND[n % 3]
    write(a, rng, font, (208, 200), NAME.format(n + 1), 38)
    write(a, rng, font, (620, 200), CLASS, 34)
    picks, i7, i72, i81, i82, drawing, i10, i11 = plan
    for i, c in enumerate(picks):
        x = 195 - len(c) * 16 + i * 170
        end = write(a, rng, font, (x, 698), c, 50) if c else x + 40
        spots[str(i + 1)] = (0, x, 692, end, 756)
    for pid, x, y, text, size in (("7.1", *AT["7.1"], C7[i7][0], 52), ("7.2", *AT["7.2"], C72[i72][0], 52), ("8.1", *AT["8.1"], C81[i81][0], 50), ("8.2", *AT["8.2"], C82[i82][0], 52)):
        end = write(a, rng, font, (x, y), text, size) if text else x + 110
        spots[pid] = (0, x, y - 8, end, y + size)
    d, (ox, oy) = ImageDraw.Draw(a), (620, 1650)
    if drawing != "nonormal":
        for y in range(oy - 230, oy, 26):
            d.line((ox + rng.uniform(-1, 1), y, ox + rng.uniform(-1, 1), y + 15), fill=INK, width=4)
    end = (ox + 262 + rng.randint(-5, 5), oy - 190 + rng.randint(-5, 5)) if drawing != "wrong" else (ox + 135, oy - 245)
    if drawing == "noarrow":
        d.line((ox, oy, *end), fill=INK, width=4)
    else:
        arrow(d, (ox, oy), end, INK, 4, 0.6)
    spots["9.1"] = (0, ox + 6, oy - 250, ox + 270, oy - 8)
    spots["9.2"] = (0, ox - 30, oy - 240, ox + 30, oy - 12)
    for i, line in enumerate(C10[i10][0]):
        end = write(b, rng, font, (140, 270 + i * 120), line, 50) if line else 420
        spots[f"10.{i + 1}"] = (1, 140, 262 + i * 120, end, 322 + i * 120)
    end = max([write(b, rng, font, (130, 840 + i * 84), line, 46) for i, line in enumerate(C11[i11][0]) if line] or [500])
    spots["11.1"] = (1, 130, 834, end, 890 + 84 * (len(C11[i11][0]) - 1))
    for c, digit in enumerate(f"{n + 1:02d}"):
        x, y = bubble(c, int(digit))
        ImageDraw.Draw(b).rounded_rectangle((x - 16 + rng.randint(-3, 3), y - 8, x + 16 + rng.randint(-3, 3), y + 8), 7, fill=(70, 70, 74))
    if n in (2, 8):
        write(b, rng, font, (140, 1240), "36÷0.5", 40)
    return [scan(x, rng) for x in (a, b)]


def scan(img, rng):
    img = img.rotate(rng.uniform(-1.6, 1.6), Image.BICUBIC, translate=(rng.randint(-14, 14), rng.randint(-14, 14)), fillcolor="white")
    arr = np.asarray(img.filter(ImageFilter.GaussianBlur(0.5))).astype(np.int16)
    noise = np.random.default_rng(rng.randint(0, 1 << 30)).normal(0, 2.2, arr.shape[:2])
    return Image.fromarray(np.clip(arr * 0.965 + 5 + noise[..., None], 0, 255).astype(np.uint8))


def reads(plan, spots, regions, rng):
    picks, i7, i72, i81, i82, drawing, i10, i11 = plan
    out = {}

    def near(pid):
        """换算成题图上的千分坐标，并加一点误差：真实模型给的位置也不会正好贴边。"""
        page, *px = spots[pid]
        r = next(b for q in RUBRIC["questions"] for b in regions[q["id"]] if any(p["id"] == pid for p in q["points"]))
        x0, y0, w, h = r["x"] - 0.006, r["y"] - 0.006, r["w"] + 0.012, r["h"] + 0.012
        got = [(px[0] / W - x0) / w, (px[1] / H - y0) / h, (px[2] / W - x0) / w, (px[3] / H - y0) / h]
        return [min(1000, max(0, round(v * 1000 + rng.randint(-8, 8)))) for v in got]

    def put(pid, text, score, odd=None, reason=""):
        cell = {}
        for r in "ABC":
            status, s, doubt = ("ok" if text else "blank"), score, ""
            if odd and r in odd:
                status, s, doubt = odd[r]
            if r == "C" and odd and any(v[0] == "dispute" for v in odd.values()) and score == 0:
                status, s, doubt = "dispute", None, T["dispute"]
            why = reason if s == score else (T["near"] if (s or 0) > score else T["miss"])
            cell[r] = {"status": status, "text": text, "score": s, "reason": why, "doubt": doubt, "box": near(pid)}
        out[pid] = cell

    def why(score, full, good, bad):
        return good if score == full else bad
    for i, c in enumerate(picks):
        put(str(i + 1), c, 0)
    for pid, (t, s, odd) in (("7.1", C7[i7]), ("7.2", C72[i72]), ("8.1", C81[i81]), ("8.2", C82[i82])):
        put(pid, t, s, odd, why(s, 2, *T[pid]) if t else T["none"])
    d, s1, s2, odd = DRAW[drawing]
    put("9.1", d, s1, odd, why(s1, 2, *T["9.1"]))
    put("9.2", d, s2, {}, why(s2, 1, *T["9.2"]))
    (l1, l2), s1, s2, odd = C10[i10]
    put("10.1", l1, s1, odd, why(s1, 3, *T["10.1"]))
    put("10.2", l2, s2, {}, why(s2, 2, *T["10.2"]) if l2 else T["none"])
    t, s, odd = C11[i11]
    put("11.1", (" " if EN else "").join(t), s, odd, why(s, 4, *T["11.1"]) if t[0] else T["none"])
    return out


def pdf(images, path, quality):
    images[0].save(path, "PDF", save_all=True, append_images=images[1:], resolution=150, quality=quality)


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    pages = template()
    pdf([p.convert("L") for p in pages], OUT / "template.pdf", 80)
    spots = [{} for _ in PLAN]
    scans = [x for n, plan in enumerate(PLAN) for x in paper(n, plan, pages, spots[n])]
    pdf(scans, OUT / "scans.pdf", 52)

    def box(page, x0, y0, x1, y1):
        return {"page": page, "x": round(x0 / W, 4), "y": round(y0 / H, 4), "w": round((x1 - x0) / W, 4), "h": round((y1 - y0) / H, 4)}
    regions = {RUBRIC["questions"][0]["id"]: [box(0, 90, 625, 1150, 785)], "7": [box(0, 80, 880, 1160, 1030)], "8": [box(0, 80, 1080, 1160, 1230)],
               "9": [box(0, 80, 1346, 1160, 1715)], "10": [box(1, 80, 160, 1160, 560)], "11": [box(1, 80, 750, 1160, 1120)]}
    data = {"title": TITLE, "subject": SUBJECT, "rubric": RUBRIC, "regions": regions, "masks": [box(0, 92, 187, 830, 260)],
            "total": box(0, 930, 192, 1140, 256), "number": box(1, 320, 1379, 440, 1679) | {"kind": "bubble", "digits": 2}, "students": [{"id": f"{i + 1:02d}", "name": NAME.format(i + 1), "class_name": CLASS} for i in range(len(PLAN))],
            "reads": {f"P{i + 1:03d}": reads(plan, spots[i], regions, random.Random(i)) for i, plan in enumerate(PLAN)}}
    with io.open(OUT / "demo.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
