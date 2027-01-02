"""后台任务：每场考试同一时间只跑一个，进度给页面看，随时能停。"""
import threading
import uuid

from .store import now


class Job:
    def __init__(self, kind, label):
        self.kind, self.label = kind, label
        self.stop = threading.Event()
        self.lock = threading.Lock()
        self.data = {"id": uuid.uuid4().hex[:8], "kind": kind, "label": label, "state": "running", "phase": "", "total": 0,
                     "done": 0, "failed": 0, "errors": [], "input": 0, "output": 0, "started": now(), "finished": None, "result": None}

    def update(self, **kw):
        with self.lock:
            self.data.update(kw)

    def tick(self, error=None, usage=None):
        with self.lock:
            self.data["done"] += 1
            if usage:
                self.data["input"] += usage["input"]
                self.data["output"] += usage["output"]
            if error:
                self.data["failed"] += 1
                if len(self.data["errors"]) < 50:
                    self.data["errors"].append(str(error))

    def tick_usage(self, usage):
        with self.lock:
            self.data["input"] += usage["input"]
            self.data["output"] += usage["output"]

    def view(self):
        with self.lock:
            return dict(self.data, errors=list(self.data["errors"]))


class Busy(Exception):
    pass


class Jobs:
    """每场考试同一时间只跑一个后台任务。"""

    def __init__(self):
        self.jobs, self.lock = {}, threading.Lock()

    def start(self, exam_id, kind, label, work):
        with self.lock:
            old = self.jobs.get(exam_id)
            if old and old.data["state"] == "running":
                raise Busy(f"「{old.label}」还在进行，请等它结束或先停止")
            job = self.jobs[exam_id] = Job(kind, label)

        def body():
            try:
                result = work(job)
                job.update(state="stopped" if job.stop.is_set() else "done", result=result)
            except Exception as exc:  # 后台线程的错误必须让页面看见
                with job.lock:
                    job.data["errors"].append(str(exc) or type(exc).__name__)
                job.update(state="error")
            job.update(finished=now())
        threading.Thread(target=body, daemon=True, name=f"job-{exam_id}").start()
        return job.view()

    def get(self, exam_id):
        job = self.jobs.get(exam_id)
        return job.view() if job else None

    def running(self, exam_id):
        job = self.jobs.get(exam_id)
        return bool(job and job.data["state"] == "running")

    def cancel(self, exam_id):
        job = self.jobs.get(exam_id)
        if job:
            job.stop.set()
