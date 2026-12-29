"""把耗时操作（AI 请求、检查更新）放到后台线程，界面不卡死。"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QThread, Signal


class FunctionWorker(QThread):
    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, fn: Callable[[], object], parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # noqa: D102
        try:
            self.succeeded.emit(self._fn())
        except Exception as exc:  # 界面层统一提示
            self.failed.emit(str(exc))
