"""判一场考试：排好要判什么，按题成批地发出去，把结果存下来。

顺序是：填涂题由程序直接读 → 一阅 → 二阅 → 三阅（只看前两遍谈不拢的）。
每判完一题立即落盘，中途停下或断电都能接着跑。
"""
import hashlib
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager

from . import imaging, merge, omr, plugins, providers
from . import rubric as rb
from .reading import check_read, finish, judge, prepare_words

READERS = {"A": "一阅", "B": "二阅", "C": "三阅"}
BUBBLES = "填涂识别"


def plan(st, reader, questions=None, papers=None, force=False, without=()):
    """列出这一轮要判的 (试卷, 题目, 评分点)。已有有效判读和教师已定的不重复花钱。按题排列，利于服务商缓存。"""
    tasks = []
    for q in st["rubric"]["questions"]:
        if questions and q["id"] not in questions or q["id"] in without:
            continue
        for paper in st["papers"]:
            if papers and paper["id"] not in papers:
                continue
            todo = []
            for p in q["points"]:
                c = st["cells"][f"{paper['id']}/{p['id']}"]
                mine = c["reads"].get(reader)
                if c["source"] == "teacher" or (mine and mine["fresh"] and not force):
                    continue
                if reader == "C" and c["source"] not in ("conflict", "doubt"):
                    continue
                todo.append(p)
            if todo:
                tasks.append((paper, q, todo))
    return tasks


# ---------- 谁来判 ----------

def panel(settings):
    """三阅由谁看。没专门指定时，一阅和二阅的两家各看一眼；只有一家时不做三阅，同一个模型再看也会错在同一个地方。"""
    want = settings["readers"].get("C")
    if want == "none":
        return None
    members = [providers.profile(p) for p in ([want] if want else dict.fromkeys([settings["readers"]["A"], settings["readers"]["B"]])) if p]
    members = list({(m["kind"], m.get("base_url"), m["model"]): m for m in members if m["kind"] != "plugin"}.values())
    if not members or (not want and len(members) < 2):
        return None
    return {"kind": "panel", "members": members, "name": "三阅", "model": " + ".join(m["model"] for m in members)}


@contextmanager
def connect(profile, size):
    """给这个模型（或三阅的几家）开好连接，用完关掉。"""
    clients = [providers.http_client(m, size) for m in (profile["members"] if profile["kind"] == "panel" else [] if profile["kind"] == "plugin" else [profile])]
    try:
        yield clients if profile["kind"] == "panel" else clients[0] if clients else None
    finally:
        for c in clients:
            c.close()


# ---------- 填涂题 ----------

def bubbles(exam, st):
    """哪些选择题是填涂的：{题号: (页码, 每题各选项的框)}。和 AI 对不上、改用 AI 判的不算。"""
    checked = exam.cache("bubbles")
    found = {q["id"]: omr.sheet(exam, st["template"], q) for q in st["rubric"]["questions"] if q["type"] == "choice"}
    return {q: s for q, s in found.items() if s and checked.get(_sign(st, q)) is not False}


def _sign(st, qid):
    return hashlib.sha256(repr((qid, st["template"]["regions"].get(qid), [p["file"] for p in st["template"]["pages"]])).encode()).hexdigest()[:16]


def fill_reads(exam, st, question, paper, page, cells):
    """读一份卷子的一组填涂题，返回判读（还没入库）。"""
    blank = imaging.page_image(str(exam.dir / "template" / st["template"]["pages"][page]["file"]))
    img = imaging.page_image(str(exam.dir / "pages" / paper["pages"][page]["file"]))
    got = omr.read(img, blank, cells, [len(p["answer"]) > 1 for p in question["points"]])
    rows = []
    for p, g in zip(question["points"], got, strict=True):
        row = check_read(question, p, {"status": g["status"], "text": g["text"], "doubt": g["doubt"]})
        rows.append(row | {"reason": "" if g["doubt"] else f"涂了 {g['text']}" if g["text"] else "没有涂", "place": {"page": page, **g["box"]}})
    return rows


def trust_bubbles(exam, st, found, ask):
    """程序读填涂之前，先拿两份和 AI 对一遍。卡的排法千奇百怪，对不上就整组改用 AI，不用老师选模板。"""
    checked = exam.cache("bubbles")
    for qid, (page, cells) in list(found.items()):
        sign = _sign(st, qid)
        if sign in checked or len(st["papers"]) < 2:
            continue
        q, same, total = next(q for q in st["rubric"]["questions"] if q["id"] == qid), 0, 0
        for paper in st["papers"][:2]:
            try:
                seen = {r["point"]: r for r in ask(paper, q)}
            except Exception:  # AI 没接好不耽误程序读，下次再对
                return
            for mine in fill_reads(exam, st, q, paper, page, cells):
                other = seen[mine["point"]]
                if mine["status"] == "ok" and other["status"] == "ok":
                    total += 1
                    same += rb.choice_letters(mine["text"]) == rb.choice_letters(other["text"])
        if total >= 4:
            checked[sign] = same >= total * 0.8
            exam.save_cache("bubbles", checked)
            if not checked[sign]:
                del found[qid]


# ---------- 跑起来 ----------

def run(exam, readers, questions=None, papers=None, force=False, judge_fn=judge):
    """返回可交给 Jobs 的工作函数。"""
    settings, real = providers.load_settings(), judge_fn is judge
    size, start = settings["concurrency"], merge.state(exam)

    def who(reader):
        if not real:
            return {"kind": "plugin", "name": "演示", "model": "内置演示结果"}
        if reader == "C":
            return panel(settings)
        if not settings["readers"][reader] and not plan(start, reader, questions, papers, force, without=bubbles(exam, start)):
            return None       # 整张都是填涂题，没接 AI 也能判
        return providers.profile(settings["readers"][reader])

    chosen = {r: who(r) for r in readers}

    def save(st, paper, question, rows, **info):
        places = {r["point"]: r.pop("place") for r in rows if "place" in r}
        done = finish(exam, st, paper, question, rows, **info)
        exam.add_reads([r | ({"box": places[r["point"]]} if r["point"] in places else {}) for r in done])
        plugins.emit("reads.saved", exam, paper=paper["id"], question=question["id"], reader=info["reader"])

    def read_bubbles(st):
        """填涂题不花钱、不联网。结果同时记成一阅和二阅，后面的合分、复核、讲评都和别的题一样。"""
        found = bubbles(exam, st)
        ai = chosen.get("A")
        if real and found and ai and ai["kind"] != "plugin":
            with connect(ai, 4) as client:
                trust_bubbles(exam, st, found, lambda paper, q: judge(exam, st, ai, paper, q, q["points"], "A", client)[0])
        for reader in [r for r in "AB"[:st["info"]["reads"]] if r in readers]:
            for paper, q, todo in plan(st, reader, questions, papers, force):
                if q["id"] in found:
                    want = {p["id"] for p in todo}
                    rows = [r for r in fill_reads(exam, st, q, paper, *found[q["id"]]) if r["point"] in want]
                    save(st, paper, q, rows, reader=reader, model=BUBBLES, batch=f"{reader}-bubbles")
        return found

    def work(job):
        fatal = []
        filled = read_bubbles(merge.state(exam)) if real else {}
        for reader in readers:
            ai, st = chosen[reader], merge.state(exam)
            if not ai:
                continue
            tasks = plan(st, reader, questions, papers, force, without=filled)
            batch = f"{reader}-{uuid.uuid4().hex[:10]}"
            job.update(phase=READERS[reader], total=job.data["total"] + len(tasks))

            def one(task, client, reader=reader, ai=ai, st=st, batch=batch):
                paper, question, points = task
                if job.stop.is_set() or fatal:
                    return
                try:
                    rows, usage = judge_fn(exam, st, ai, paper, question, points, reader, client, job.stop)
                    save(st, paper, question, rows, reader=reader, model=ai["model"], batch=batch)
                    job.tick(usage=usage)
                except Exception as exc:  # 一处失败不影响其余；记录下来，可以补判
                    if getattr(exc, "fatal", False):
                        fatal.append(exc)
                    if not job.stop.is_set():
                        job.tick(error=f"{paper['id']} 第 {question['id']} 题：{exc}")
            with connect(ai, size + 2) as client:
                if tasks and ai["kind"] not in ("plugin", "panel") and (reader == "B" or st["info"]["reads"] == 1):
                    job.tick_usage(prepare_words(exam, st, ai, client, job.stop))
                with ThreadPoolExecutor(size) as pool:
                    list(pool.map(lambda t, c=client: one(t, c), tasks))
            if fatal:
                raise fatal[0]
            if job.stop.is_set():
                break
    return work
