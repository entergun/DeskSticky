"""列表里的一行事项：勾选完成、优先级圆点、截止日期、归档/恢复/删除。"""

from __future__ import annotations

from datetime import date

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..models import STATUS_ARCHIVED, STATUS_DONE, Task

_PRIORITY_COLORS = {0: "#C9C2AE", 1: "#E8A020", 2: "#E0483E"}


class TaskItem(QWidget):
    toggled = Signal(str, bool)  # task_id, 是否完成
    edit_requested = Signal(str)
    archive_requested = Signal(str)
    restore_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(
        self,
        task: Task,
        color: str = "",
        chrome_opacity: float = 1.0,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        # chrome_opacity 只淡化勾选框和按钮，事项标题/分类文字始终不透明
        self._chrome_opacity = chrome_opacity
        self.task_id = task.id
        layout = QHBoxLayout(self)
        layout.setContentsMargins(6, 4, 4, 4)
        layout.setSpacing(6)

        self.checkbox = QCheckBox()
        self.checkbox.setChecked(task.status in (STATUS_DONE, STATUS_ARCHIVED))
        self.checkbox.setEnabled(task.status != STATUS_ARCHIVED)
        self.checkbox.toggled.connect(lambda checked: self.toggled.emit(self.task_id, checked))
        layout.addWidget(self._fade(self.checkbox))

        dot = QLabel("●")
        dot.setStyleSheet(f"color: {_PRIORITY_COLORS.get(task.priority, '#C9C2AE')}; font-size: 9px;")
        layout.addWidget(dot)

        text_box = QVBoxLayout()
        text_box.setSpacing(1)
        title = QLabel(task.title)
        title.setWordWrap(True)
        # 分类决定字体颜色；完成/归档加删除线但保留分类色
        style_parts = []
        if color:
            style_parts.append(f"color: {color}; font-weight: bold;")
        if task.status in (STATUS_DONE, STATUS_ARCHIVED):
            style_parts.append("text-decoration: line-through;")
            if not color:
                style_parts.append("color: #9A8F73;")
        if style_parts:
            title.setStyleSheet(" ".join(style_parts))
        text_box.addWidget(title)

        meta_parts = []
        if task.category:
            meta_parts.append(task.category)
        if task.due_at:
            overdue = (
                task.status == "active" and task.due_at < date.today().isoformat()
            )
            label = f"截止 {task.due_at}" + ("（已逾期）" if overdue else "")
            meta_parts.append(label)
        if task.tags:
            meta_parts.append(" ".join(f"#{t}" for t in task.tags))
        if task.note:
            meta_parts.append("有备注")
        if meta_parts:
            meta = QLabel(" · ".join(meta_parts))
            meta.setObjectName("muted")
            text_box.addWidget(meta)
        layout.addLayout(text_box, stretch=1)

        if task.status == STATUS_ARCHIVED:
            layout.addWidget(self._button("恢复", self.restore_requested))
        else:
            layout.addWidget(self._button("归档", self.archive_requested))
        layout.addWidget(self._button("✕", self.delete_requested))

    def _fade(self, widget: QWidget) -> QWidget:
        if self._chrome_opacity < 1.0:
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(max(self._chrome_opacity, 0.08))
            widget.setGraphicsEffect(effect)
        return widget

    def _button(self, text: str, signal: Signal) -> QPushButton:
        btn = QPushButton(text)
        btn.setObjectName("icon")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.clicked.connect(lambda: signal.emit(self.task_id))
        return self._fade(btn)  # type: ignore[return-value]

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802 (Qt 命名)
        self.edit_requested.emit(self.task_id)
        super().mouseDoubleClickEvent(event)
