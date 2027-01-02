"""这道题 AI 判得靠不靠谱。

不按题型一刀切：作图题 AI 判得好就让它判，填空题 AI 判得差就提醒老师接手。只看两样实际发生的事：
两遍意见合不合（不合得多，说明合的那些里也藏着一起看错的），以及老师改了它多少。
"""
from . import merge

FEW = 5          # 少于这么多处，看不出好坏
SPLIT = 0.4      # 两遍有四成谈不拢
CHANGED = 0.25   # 老师看过的里，四分之一被改了


def by_question(st):
    """返回 [{"id", "n" 判过几处, "split" 谈不拢几处, "seen" 老师看过几处, "changed" 改了几处, "weak"}]。"""
    out = []
    for q in st["rubric"]["questions"]:
        n = split = seen = changed = 0
        for p in q["points"]:
            for paper in st["papers"]:
                c = st["cells"][f"{paper['id']}/{p['id']}"]
                ab = [r for k, r in c["reads"].items() if k in "AB" and r["fresh"]]
                if len(ab) < st["info"]["reads"]:
                    continue
                n += 1
                agree = all(merge.usable(r) for r in ab) and len({r["score"] for r in ab}) == 1
                split += not agree
                if c["source"] == "teacher" and agree:
                    seen += 1
                    changed += c["score"] != ab[0]["score"]
        out.append({"id": q["id"], "n": n, "split": split, "seen": seen, "changed": changed,
                    "weak": q["review"] != "always" and (n >= FEW and split >= n * SPLIT or seen >= FEW and changed >= seen * CHANGED)})
    return out
