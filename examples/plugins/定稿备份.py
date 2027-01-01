"""定稿备份：每次定稿后，把整场考试复制一份到“文稿/OpenGrade备份”。演示怎样接事件。"""
import os
import shutil
from pathlib import Path

PLUGIN = {"name": "定稿备份", "version": "1.0.0", "api": 1, "about": "定稿后自动把整场考试复制到“文稿/OpenGrade备份”，可用环境变量 OPENGRADE_BACKUP 换位置"}


def setup(og):
    @og.on("exam.finalized")
    def backup(exam, version):
        base = Path(os.environ.get("OPENGRADE_BACKUP") or Path.home() / "Documents" / "OpenGrade备份")
        target = base / f"{exam.id}-v{version}"
        if not target.exists():
            shutil.copytree(exam.dir, target)
