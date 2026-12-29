"""事项的存取层：一个 JSON 文件，原子写入，带版本号方便以后迁移。

界面层只调用 TaskStore 的方法，不直接读写文件。
以后想换 SQLite，只改这个文件。
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable

from .models import STATUS_ACTIVE, STATUS_ARCHIVED, STATUS_DONE, Task
from .utils import atomic_write_json, read_json

SCHEMA_VERSION = 1


class TaskStore:
    def __init__(self, path: Path):
        self.path = path
        self._tasks: dict[str, Task] = {}
        self.load()

    # ---- 读写 -----------------------------------------------------
    def load(self) -> None:
        raw = read_json(self.path, default={})
        raw = self._migrate(raw)
        self._tasks = {}
        for item in raw.get("tasks", []):
            try:
                task = Task.from_dict(item)
            except (TypeError, ValueError):
                continue  # 跳过坏数据，不拖垮整个列表
            self._tasks[task.id] = task

    def save(self) -> None:
        atomic_write_json(
            self.path,
            {
                "schema_version": SCHEMA_VERSION,
                "tasks": [t.to_dict() for t in self._tasks.values()],
            },
        )

    @staticmethod
    def _migrate(raw: dict) -> dict:
        """数据格式升级入口。以后改格式时在这里按版本号逐级转换。"""
        if not isinstance(raw, dict):
            return {"schema_version": SCHEMA_VERSION, "tasks": []}
        # v1 是当前格式；将来 v2 在这里写 v1 -> v2 的转换
        raw.setdefault("schema_version", SCHEMA_VERSION)
        raw.setdefault("tasks", [])
        return raw

    # ---- 增删改查 -------------------------------------------------
    def add(self, title: str, **kwargs) -> Task:
        task = Task(title=title.strip(), **kwargs)
        self._tasks[task.id] = task
        self.save()
        return task

    def get(self, task_id: str) -> Task | None:
        return self._tasks.get(task_id)

    def update(self, task: Task) -> None:
        task.touch()
        self._tasks[task.id] = task
        self.save()

    def delete(self, task_id: str) -> bool:
        if self._tasks.pop(task_id, None) is None:
            return False
        self.save()
        return True

    def list(self, status: str | None = None, search: str = "") -> list[Task]:
        tasks: Iterable[Task] = self._tasks.values()
        if status:
            tasks = [t for t in tasks if t.status == status]
        if search:
            kw = search.lower()
            tasks = [
                t
                for t in tasks
                if kw in t.title.lower()
                or kw in t.note.lower()
                or kw in t.category.lower()
                or any(kw in tag.lower() for tag in t.tags)
            ]
        # 排序：优先级高的在前；有截止日期的在前、越早越靠前；再按创建时间
        return sorted(
            tasks,
            key=lambda t: (-t.priority, t.due_at is None, t.due_at or "", t.created_at),
        )

    def counts(self) -> dict[str, int]:
        result = {STATUS_ACTIVE: 0, STATUS_DONE: 0, STATUS_ARCHIVED: 0}
        for task in self._tasks.values():
            result[task.status] = result.get(task.status, 0) + 1
        return result

    def archive_all_done(self) -> int:
        done = [t for t in self._tasks.values() if t.status == STATUS_DONE]
        for task in done:
            task.archive()
        if done:
            self.save()
        return len(done)

    # ---- 导入 / 导出 ----------------------------------------------
    def export_to(self, path: Path) -> None:
        atomic_write_json(
            path,
            {
                "schema_version": SCHEMA_VERSION,
                "tasks": [t.to_dict() for t in self._tasks.values()],
            },
        )

    def import_from(self, path: Path) -> int:
        """导入并按 id 合并（同 id 以导入文件为准），返回导入条数。"""
        raw = self._migrate(read_json(path, default={}))
        count = 0
        for item in raw.get("tasks", []):
            try:
                task = Task.from_dict(item)
            except (TypeError, ValueError):
                continue
            self._tasks[task.id] = task
            count += 1
        if count:
            self.save()
        return count
