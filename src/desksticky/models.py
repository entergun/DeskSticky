"""事项的数据模型。只有数据和状态流转，不碰界面、不碰文件。"""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from .utils import now_iso

# 事项的三种状态：待办 -> 已完成 -> 已归档（归档可恢复）
STATUS_ACTIVE = "active"
STATUS_DONE = "done"
STATUS_ARCHIVED = "archived"
ALL_STATUSES = (STATUS_ACTIVE, STATUS_DONE, STATUS_ARCHIVED)

# 优先级：0 普通 / 1 重要 / 2 紧急
PRIORITY_LABELS = {0: "普通", 1: "重要", 2: "紧急"}


@dataclass
class Task:
    title: str
    note: str = ""
    priority: int = 0
    category: str = ""  # 分类名（如「长期事项」），颜色在配置里按分类定义
    status: str = STATUS_ACTIVE
    due_at: str | None = None  # "2026-12-31" 这样的日期字符串，可空
    tags: list[str] = field(default_factory=list)
    id: str = field(default_factory=lambda: uuid.uuid4().hex)
    created_at: str = field(default_factory=now_iso)
    updated_at: str = field(default_factory=now_iso)
    completed_at: str | None = None
    archived_at: str | None = None

    # ---- 状态流转 -------------------------------------------------
    def complete(self) -> None:
        self.status = STATUS_DONE
        self.completed_at = now_iso()
        self.touch()

    def reopen(self) -> None:
        """已完成 -> 重新变回待办。"""
        self.status = STATUS_ACTIVE
        self.completed_at = None
        self.touch()

    def archive(self) -> None:
        self.status = STATUS_ARCHIVED
        self.archived_at = now_iso()
        self.touch()

    def restore(self) -> None:
        """从归档恢复：完成过的回「已完成」，没完成过的回「待办」。"""
        self.status = STATUS_DONE if self.completed_at else STATUS_ACTIVE
        self.archived_at = None
        self.touch()

    def touch(self) -> None:
        self.updated_at = now_iso()

    # ---- 序列化 ---------------------------------------------------
    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Task":
        # 只取认识的字段：以后加新字段时，旧版本读新数据也不会崩
        known = {f for f in cls.__dataclass_fields__}  # type: ignore[attr-defined]
        clean = {k: v for k, v in data.items() if k in known}
        clean.setdefault("title", "（无标题）")
        if clean.get("status") not in ALL_STATUSES:
            clean["status"] = STATUS_ACTIVE
        return cls(**clean)
