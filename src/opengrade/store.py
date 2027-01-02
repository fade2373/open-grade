"""每场考试一个独立目录：exam.db + 图片。复制目录就是备份，互不影响。

教师决定与 AI 判读分开存放，教师决定只追加、不覆盖。
"""
import json
import os
import re
import secrets
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from . import i18n

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL, rev INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS students(id TEXT PRIMARY KEY, name TEXT NOT NULL, class_name TEXT NOT NULL, seq INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS papers(id TEXT PRIMARY KEY, seq INTEGER NOT NULL, student_id TEXT, pages TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reads(
  n INTEGER PRIMARY KEY AUTOINCREMENT, paper TEXT NOT NULL, point TEXT NOT NULL, reader TEXT NOT NULL,
  status TEXT NOT NULL, text TEXT NOT NULL, score REAL, reason TEXT NOT NULL, doubt TEXT NOT NULL,
  model TEXT NOT NULL, fingerprint TEXT NOT NULL, batch TEXT NOT NULL, box TEXT, created TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS reads_cell ON reads(paper, point, reader, n);
CREATE TABLE IF NOT EXISTS decisions(
  paper TEXT NOT NULL, point TEXT NOT NULL, revision INTEGER NOT NULL, action TEXT NOT NULL,
  score REAL, note TEXT NOT NULL, created TEXT NOT NULL, PRIMARY KEY(paper, point, revision));
CREATE TABLE IF NOT EXISTS marks(
  n INTEGER PRIMARY KEY AUTOINCREMENT, paper TEXT NOT NULL, point TEXT NOT NULL, box TEXT, created TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(version INTEGER PRIMARY KEY, digest TEXT NOT NULL, data TEXT NOT NULL, created TEXT NOT NULL);
"""
SCHEMA_VERSION = 1
MIGRATIONS = {}  # {旧版本: 迁移函数(conn)}，只增不改；打开旧考试时先备份再逐级升级
DEFAULTS = {
    "info": {"title": "", "subject": "", "reads": 2, "created": ""},
    "rubric": {"instruction": "", "questions": []},
    "template": {"pages": [], "regions": {}, "masks": [], "total": None, "number": None},
    "lesson": {"overall": "", "points": {}},
}


class Conflict(Exception):
    """别处已经改过，当前操作没有写入。"""


class NotFound(Exception):
    pass


def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def home():
    path = Path(os.environ.get("OPENGRADE_HOME") or Path.home() / "OpenGrade数据").expanduser()
    for p in (path, path / "exams"):
        p.mkdir(parents=True, exist_ok=True)
        try:
            p.chmod(0o700)
        except OSError:
            pass
    return path.resolve()


class Exam:
    def __init__(self, exam_id, root=None):
        if not re.fullmatch(r"[a-z0-9\-]{1,40}", exam_id):
            raise NotFound("没有这场考试")
        self.id = exam_id
        self.dir = (root or home()) / "exams" / exam_id
        if not (self.dir / "exam.db").is_file():
            raise NotFound("没有这场考试")
        self._upgrade()

    def _upgrade(self):
        path = self.dir / "exam.db"
        conn = sqlite3.connect(path, timeout=10)
        try:
            have = conn.execute("PRAGMA user_version").fetchone()[0]
            if have > SCHEMA_VERSION:
                raise ValueError("这场考试是用更新版本的 OpenGrade 建的，请先升级程序")
            if have == SCHEMA_VERSION:
                return
            with sqlite3.connect(path.with_name(f"exam.v{have}.bak.db")) as backup:
                conn.backup(backup)
            backup.close()
            while have < SCHEMA_VERSION:
                with conn:
                    MIGRATIONS[have](conn)
                    have += 1
                    conn.execute(f"PRAGMA user_version={have}")
        finally:
            conn.close()

    @classmethod
    def create(cls, title, subject="", reads=2, exam_id=None, lang="zh"):
        title = title.strip()
        if not title or len(title) > 80:
            raise ValueError("请填写考试名称，最多 80 字")
        exam_id = exam_id or datetime.now().strftime("%Y%m%d-") + secrets.token_hex(3)
        folder = home() / "exams" / exam_id
        folder.mkdir()
        for sub in ("originals", "template", "pages"):
            (folder / sub).mkdir()
        with sqlite3.connect(folder / "exam.db") as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
            db.execute(f"PRAGMA user_version={SCHEMA_VERSION}")
        db.close()
        exam = cls(exam_id)
        exam.put("info", {"title": title, "subject": subject.strip(), "reads": reads, "lang": lang, "created": now()})
        return exam

    @classmethod
    def all(cls):
        found = [cls(p.parent.name) for p in (home() / "exams").glob("*/exam.db")]
        return sorted(found, key=lambda e: e.get("info")["created"], reverse=True)

    def trash(self):
        """删除等于移进回收目录，误删可以手动移回来。"""
        bin_dir = home() / "trash"
        bin_dir.mkdir(exist_ok=True)
        target = bin_dir / f"{self.id}-{datetime.now():%Y%m%d%H%M%S}"
        shutil.move(self.dir, target)
        return target

    @contextmanager
    def db(self, write=False):
        conn = sqlite3.connect(self.dir / "exam.db", timeout=10, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield conn
            conn.execute("COMMIT")
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # ---------- 配置 ----------
    def get(self, key, with_rev=False):
        with self.db() as db:
            row = db.execute("SELECT value, rev FROM meta WHERE key=?", (key,)).fetchone()
        value = DEFAULTS[key] | (json.loads(row["value"]) if row else {})
        return (value, row["rev"] if row else 0) if with_rev else value

    def put(self, key, value, rev=None):
        """rev 给定时做版本核对，避免两个窗口互相覆盖。"""
        with self.db(write=True) as db:
            row = db.execute("SELECT rev FROM meta WHERE key=?", (key,)).fetchone()
            current = row["rev"] if row else 0
            if rev is not None and rev != current:
                raise Conflict("这部分内容已在别的窗口改过，请刷新后再保存")
            db.execute("INSERT INTO meta VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value, rev=excluded.rev",
                       (key, json.dumps(value, ensure_ascii=False), current + 1))
        return current + 1

    # ---------- 名单与试卷 ----------
    def students(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT * FROM students ORDER BY seq")]

    def set_students(self, rows):
        clean, seen = [], set()
        for i, r in enumerate(rows):
            sid, name = str(r.get("id") or "").strip(), str(r.get("name") or "").strip()
            if not name:
                raise ValueError(f"名单第 {i + 1} 行没有姓名")
            sid = sid or f"S{i + 1:03d}"
            if sid in seen:
                raise ValueError(f"学号 {sid} 重复")
            seen.add(sid)
            clean.append((sid, name, str(r.get("class_name") or "").strip(), i))
        with self.db(write=True) as db:
            used = {r[0] for r in db.execute("SELECT student_id FROM papers WHERE student_id IS NOT NULL")}
            if used - seen:
                raise ValueError("新名单里少了已经配到试卷的学号：" + "、".join(sorted(used - seen)[:8]))
            db.execute("DELETE FROM students")
            db.executemany("INSERT INTO students VALUES(?,?,?,?)", clean)

    def papers(self):
        with self.db() as db:
            return [dict(r) | {"pages": json.loads(r["pages"])} for r in db.execute("SELECT * FROM papers ORDER BY seq")]

    def paper(self, pid):
        with self.db() as db:
            r = db.execute("SELECT * FROM papers WHERE id=?", (pid,)).fetchone()
        if not r:
            raise NotFound("没有这份试卷")
        return dict(r) | {"pages": json.loads(r["pages"])}

    def add_papers(self, page_groups):
        with self.db(write=True) as db:
            last = db.execute("SELECT coalesce(max(seq),0) FROM papers").fetchone()[0]
            # 编号只增不减，删除过的编号不会被复用
            top = db.execute("SELECT value FROM meta WHERE key='paper_counter'").fetchone()
            last = max(last, int(top[0]) if top else 0)
            ids = []
            for i, pages in enumerate(page_groups, last + 1):
                db.execute("INSERT INTO papers VALUES(?,?,NULL,?)", (f"P{i:03d}", i, json.dumps(pages, ensure_ascii=False)))
                ids.append(f"P{i:03d}")
            db.execute("INSERT OR REPLACE INTO meta VALUES('paper_counter',?,1)", (str(last + len(page_groups)),))
        return ids

    def update_pages(self, pid, pages):
        with self.db(write=True) as db:
            db.execute("UPDATE papers SET pages=? WHERE id=?", (json.dumps(pages, ensure_ascii=False), pid))

    def delete_paper(self, pid):
        with self.db(write=True) as db:
            if db.execute("SELECT 1 FROM decisions WHERE paper=? LIMIT 1", (pid,)).fetchone():
                raise ValueError("这份试卷已有教师给分，不能删除")
            db.execute("DELETE FROM reads WHERE paper=?", (pid,))
            db.execute("DELETE FROM papers WHERE id=?", (pid,))

    def assign(self, mapping):
        """一次提交多份配对，整体校验：一个学生只能对应一份试卷。"""
        with self.db(write=True) as db:
            known = {r[0] for r in db.execute("SELECT id FROM students")}
            for pid, sid in mapping.items():
                if sid is not None and sid not in known:
                    raise ValueError(f"名单里没有学号 {sid}")
                if not db.execute("UPDATE papers SET student_id=? WHERE id=?", (sid, pid)).rowcount:
                    raise NotFound(f"没有试卷 {pid}")
            twice = db.execute("SELECT student_id, group_concat(id, '、') FROM papers WHERE student_id IS NOT NULL "
                               "GROUP BY student_id HAVING count(*)>1").fetchone()
            if twice:
                raise ValueError(f"学号 {twice[0]} 同时配给了 {twice[1]}，没有保存")

    # ---------- 判读与决定 ----------
    def cache(self, name):
        """算过一次就不用再算的东西，丢了也只是重算。"""
        path = self.dir / f"{name}.json"
        return json.loads(path.read_text("utf-8")) if path.exists() else {}

    def save_cache(self, name, data):
        (self.dir / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), "utf-8")

    def add_reads(self, rows):
        cols = ("paper", "point", "reader", "status", "text", "score", "reason", "doubt", "model", "fingerprint", "batch", "box")
        stamp = now()
        with self.db(write=True) as db:
            db.executemany(f"INSERT INTO reads({','.join(cols)},created) VALUES({','.join('?' * len(cols))},?)",
                           [[json.dumps(r["box"]) if c == "box" and r.get("box") else r.get(c) for c in cols] + [stamp] for r in rows])

    def latest_reads(self):
        with self.db() as db:
            rows = db.execute("SELECT r.* FROM reads r JOIN (SELECT max(n) n FROM reads GROUP BY paper, point, reader) USING(n)")
            return {(r["paper"], r["point"], r["reader"]): dict(r) | {"box": json.loads(r["box"]) if r["box"] else None} for r in rows}

    def latest_decisions(self):
        with self.db() as db:
            rows = db.execute("SELECT d.* FROM decisions d JOIN (SELECT paper, point, max(revision) revision "
                              "FROM decisions GROUP BY paper, point) USING(paper, point, revision)")
            return {(r["paper"], r["point"]): dict(r) for r in rows}

    def decide(self, items, points):
        """教师给分。points: {评分点: levels}。全部成功才写入；任一版本不符则整批不写。"""
        if not items or len(items) > 2000:
            raise ValueError("一次提交 1 到 2000 处")
        stamp, saved, seen = now(), [], set()
        with self.db(write=True) as db:
            known = {r[0] for r in db.execute("SELECT id FROM papers")}
            for it in items:
                paper, point, action, score = it["paper"], it["point"], it["action"], it.get("score")
                if paper not in known or point not in points or (paper, point) in seen:
                    raise ValueError(f"{paper} / {point} 不存在或重复提交")
                seen.add((paper, point))
                if action == "score":
                    if isinstance(score, bool) or score not in points[point]:
                        raise ValueError(f"{point} 没有 {score} 分这一档")
                elif action in ("hold", "clear"):
                    score = None
                else:
                    raise ValueError("操作只能是 score、hold 或 clear")
                last = db.execute("SELECT max(revision) FROM decisions WHERE paper=? AND point=?", (paper, point)).fetchone()[0] or 0
                if last != it["revision"]:
                    raise Conflict(f"{paper} 的 {point} 刚在别处改过，这次没有保存，请刷新后再定")
                db.execute("INSERT INTO decisions VALUES(?,?,?,?,?,?,?)",
                           (paper, point, last + 1, action, score, str(it.get("note") or "")[:500], stamp))
                saved.append({"paper": paper, "point": point, "revision": last + 1, "action": action, "score": score})
        return saved

    def history(self, paper, point):
        with self.db() as db:
            return {"decisions": [dict(r) for r in db.execute(
                        "SELECT * FROM decisions WHERE paper=? AND point=? ORDER BY revision DESC", (paper, point))],
                    "reads": [dict(r) for r in db.execute(
                        "SELECT * FROM reads WHERE paper=? AND point=? ORDER BY n DESC", (paper, point))]}

    def set_mark(self, paper, point, box):
        """老师重画的圈；box 为 None 表示改回用 AI 的位置。"""
        self.paper(paper)
        with self.db(write=True) as db:
            db.execute("INSERT INTO marks(paper, point, box, created) VALUES(?,?,?,?)", (paper, point, json.dumps(box) if box else None, now()))

    def latest_marks(self):
        with self.db() as db:
            rows = db.execute("SELECT m.* FROM marks m JOIN (SELECT max(n) n FROM marks GROUP BY paper, point) USING(n)")
            return {(r["paper"], r["point"]): json.loads(r["box"]) for r in rows if r["box"]}

    def snapshots(self):
        with self.db() as db:
            return [dict(r) for r in db.execute("SELECT version, digest, created FROM snapshots ORDER BY version DESC")]

    def add_snapshot(self, digest, data):
        with self.db(write=True) as db:
            version = (db.execute("SELECT max(version) FROM snapshots").fetchone()[0] or 0) + 1
            db.execute("INSERT INTO snapshots VALUES(?,?,?,?)", (version, digest, json.dumps(data, ensure_ascii=False), now()))
        return version


def parse_roster(name, content):
    """名单文件：表头含「姓名」，可选「考号」「学号」「班级」；没有表头时按 学号,姓名,班级 读。两种号都有时用考号。"""
    import csv
    import io

    from .rubric import decode, xlsx_rows
    if name.lower().endswith(".xlsx"):
        rows = xlsx_rows(content)
    else:
        text = decode(content)
        rows = list(csv.reader(io.StringIO(text), delimiter="\t" if "\t" in text else ","))
    rows = [[re.sub(r"\.0$", "", str(c).strip()) if c is not None else "" for c in r] for r in rows]
    rows = [r for r in rows if any(r)]
    if not rows:
        raise ValueError("名单是空的")
    alias = i18n.aliases(("学号", "姓名", "班级", "考号")) | {"考生号": "考号", "准考证号": "考号", "id": "学号", "student": "姓名", "full name": "姓名", "group": "班级"}
    titles = [alias.get(c.lower(), c) for c in rows[0]]
    if "姓名" in titles:
        head, rows = titles, rows[1:]
        at = {k: head.index(k) for k in ("学号", "姓名", "班级") if k in head}
        if "考号" in head:
            at["学号"] = head.index("考号")
    elif len(rows[0]) == 1:
        at = {"姓名": 0}
    else:
        at = {"学号": 0, "姓名": 1, "班级": 2}

    def cell(row, key):
        i = at.get(key)
        return row[i] if i is not None and i < len(row) else ""
    return [{"id": cell(r, "学号"), "name": cell(r, "姓名"), "class_name": cell(r, "班级")} for r in rows]
