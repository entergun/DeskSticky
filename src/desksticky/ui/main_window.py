"""主窗口：无边框便签，可置顶 / 嵌入桌面层 / 贴边吸附，带系统托盘。

界面层只做三件事：展示 TaskStore 的数据、把用户操作转给 TaskStore、
把 AI 请求转给 AIService。业务规则不在这里。
"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QEvent, QPoint, QRect, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QColor, QDesktopServices, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QGraphicsDropShadowEffect,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..ai import AIService
from ..config import AppConfig, data_dir
from ..models import PRIORITY_LABELS, STATUS_ACTIVE, STATUS_ARCHIVED, STATUS_DONE
from ..platform_win import embed_into_desktop, set_autostart, unembed_from_desktop
from ..storage import TaskStore
from ..updater import check_update
from .dialogs import AIResultDialog, SettingsDialog, TaskEditDialog, keep_on_top
from .styles import theme_qss
from .task_item import TaskItem
from .worker import FunctionWorker

_TABS = [(STATUS_ACTIVE, "待办"), (STATUS_DONE, "已完成"), (STATUS_ARCHIVED, "归档")]
_SNAP_PX = 16


class MainWindow(QWidget):
    def __init__(self, config: AppConfig, store: TaskStore):
        super().__init__()
        self.config = config
        self.store = store
        self.current_status = STATUS_ACTIVE
        self._drag_offset: QPoint | None = None
        self._resize_edge: str | None = None
        self._resize_start: tuple[QPoint, QRect] | None = None
        self._hovering = False
        self._ai_busy = False
        self._quitting = False
        self._worker: FunctionWorker | None = None
        self._save_timer = QTimer(self, singleShot=True, interval=500)
        self._save_timer.timeout.connect(self._save_config)

        self.setWindowTitle("桌面便签")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMinimumSize(300, 360)
        self.setMouseTracking(True)
        self._build_ui()
        self._build_tray()
        self._restore_geometry()
        self._apply_window_mode()
        self.refresh()

    # ---- 界面搭建 -------------------------------------------------
    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(12, 12, 12, 12)  # 四边留白也是拉伸感应区
        root = QWidget(objectName="root")
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(18)
        shadow.setOffset(0, 3)
        shadow.setColor(QColor(0, 0, 0, 70))
        root.setGraphicsEffect(shadow)
        outer.addWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(6)

        # 顶栏：标题栏（拖动区）
        top_row = QHBoxLayout()
        top_row.setSpacing(6)
        self.header = QWidget()
        header_layout = QHBoxLayout(self.header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        title = QLabel("桌面便签", objectName="title")
        header_layout.addWidget(title)
        header_layout.addStretch()
        self.pin_button = self._icon_button("置顶", checkable=True)
        self.pin_button.setChecked(self.config.always_on_top)
        self.pin_button.setToolTip("始终显示在其他窗口前面")
        self.pin_button.toggled.connect(self._on_pin_toggled)
        header_layout.addWidget(self.pin_button)
        settings_btn = self._icon_button("设置")
        settings_btn.clicked.connect(self.open_settings)
        header_layout.addWidget(settings_btn)
        minimize_btn = self._icon_button("—")
        minimize_btn.setToolTip("收起到系统托盘")
        minimize_btn.clicked.connect(self.hide)
        header_layout.addWidget(minimize_btn)
        close_btn = self._icon_button("✕")
        close_btn.setToolTip("关闭到托盘（托盘右键可退出）")
        close_btn.clicked.connect(self.close)
        header_layout.addWidget(close_btn)
        self.header.installEventFilter(self)
        title.installEventFilter(self)
        top_row.addWidget(self.header, stretch=1)
        layout.addLayout(top_row)

        # 页签
        self.tabs_widget = QWidget()
        tab_row = QHBoxLayout(self.tabs_widget)
        tab_row.setContentsMargins(0, 0, 0, 0)
        tab_row.setSpacing(2)
        self.tab_group = QButtonGroup(self)
        self.tab_buttons: dict[str, QPushButton] = {}
        for status, label in _TABS:
            btn = QPushButton(label, objectName="tab", checkable=True)
            btn.clicked.connect(lambda _=False, s=status: self._switch_tab(s))
            self.tab_group.addButton(btn)
            self.tab_buttons[status] = btn
            tab_row.addWidget(btn)
        tab_row.addStretch()
        self.archive_all_btn = QPushButton("全部归档", objectName="icon")
        self.archive_all_btn.setToolTip("把所有已完成事项移入归档")
        self.archive_all_btn.clicked.connect(self._archive_all_done)
        tab_row.addWidget(self.archive_all_btn)
        layout.addWidget(self.tabs_widget)

        # 事项列表：点击最后一项下面的空白区域添加事项
        self.list_widget = QListWidget()
        self.list_widget.setVerticalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self.list_widget.viewport().installEventFilter(self)
        layout.addWidget(self.list_widget, stretch=1)
        self.empty_label = QLabel("", objectName="muted")
        self.empty_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_label.installEventFilter(self)
        layout.addWidget(self.empty_label)

        # 添加栏：默认隐藏，点空白处弹出；Esc 或 ✕ 收起
        self.add_bar = QWidget()
        add_row = QHBoxLayout(self.add_bar)
        add_row.setContentsMargins(0, 0, 0, 0)
        add_row.setSpacing(6)
        self.add_edit = QLineEdit()
        self.add_edit.setPlaceholderText("记一件事，回车添加，Esc 收起…")
        self.add_edit.returnPressed.connect(self._add_task)
        self.add_edit.installEventFilter(self)
        add_row.addWidget(self.add_edit, stretch=1)
        self.priority_combo = QComboBox()
        self.priority_combo.setMaximumWidth(76)
        for value in sorted(PRIORITY_LABELS):
            self.priority_combo.addItem(PRIORITY_LABELS[value], value)
        add_row.addWidget(self.priority_combo)
        self.category_combo = QComboBox()
        self.category_combo.setMaximumWidth(96)
        self.category_combo.setToolTip("分类（决定字体颜色，可在设置里增删改）")
        self._refresh_category_combo()
        add_row.addWidget(self.category_combo)
        add_btn = QPushButton("添加", objectName="accent")
        add_btn.clicked.connect(self._add_task)
        add_row.addWidget(add_btn)
        hide_btn = self._icon_button("✕")
        hide_btn.setToolTip("收起添加栏")
        hide_btn.clicked.connect(self._hide_add_bar)
        add_row.addWidget(hide_btn)
        self.add_bar.hide()
        layout.addWidget(self.add_bar)

        # 最下面：背景透明度滑杆（滑杆本身不淡化，随时能拉）
        slider_row = QHBoxLayout()
        slider_row.setSpacing(6)
        slider_label = QLabel("透明度", objectName="muted")
        slider_row.addWidget(slider_label)
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(5, 100)
        self.opacity_slider.setValue(int(self.config.opacity * 100))
        self.opacity_slider.setToolTip(
            "往左拉：背景和无关控件变透明，只剩事项文字；往右拉：恢复"
        )
        self.opacity_slider.valueChanged.connect(self._on_opacity_changed)
        slider_row.addWidget(self.opacity_slider, stretch=1)
        layout.addLayout(slider_row)

        self._apply_opacity()

    # ---- 透明度：只淡化背景与无关控件，事项文字始终不透明 ----
    def _effective_opacity(self) -> float:
        # 鼠标悬停或正在添加时控件恢复清晰，移开后按滑杆淡化
        if self._hovering or self.add_bar.isVisible():
            return max(self.config.opacity, 0.85)
        return self.config.opacity

    def _apply_opacity(self) -> None:
        value = self._effective_opacity()
        QApplication.instance().setStyleSheet(
            theme_qss(self.config.theme, self.config.bg_color, bg_alpha=value)
        )
        for widget in (self.header, self.tabs_widget):
            effect = QGraphicsOpacityEffect(widget)
            effect.setOpacity(max(value, 0.10))
            widget.setGraphicsEffect(effect)

    def _on_opacity_changed(self, percent: int) -> None:
        self.config.opacity = percent / 100
        self._apply_opacity()
        self.refresh()  # 事项的勾选框/按钮同步淡化，文字不变
        self._save_timer.start()

    def enterEvent(self, event) -> None:  # noqa: N802
        self._hovering = True
        self._apply_opacity()
        self.refresh()  # 事项的勾选框/按钮也恢复清晰
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hovering = False
        self._apply_opacity()
        self.refresh()
        super().leaveEvent(event)

    def _show_add_bar(self) -> None:
        if self.current_status != STATUS_ACTIVE:
            self.current_status = STATUS_ACTIVE
            self.refresh()
        self.add_bar.show()
        self._apply_opacity()
        self.add_edit.setFocus()

    def _hide_add_bar(self) -> None:
        self.add_bar.hide()
        self._apply_opacity()

    def _icon_button(self, text: str, checkable: bool = False) -> QPushButton:
        btn = QPushButton(text, objectName="icon", checkable=checkable)
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        return btn

    # ---- 弹窗统一入口：便签置顶时弹窗也置顶，避免被便签遮挡 ----
    def _exec_dialog(self, dialog) -> int:
        keep_on_top(dialog)
        dialog.show()
        dialog.raise_()
        dialog.activateWindow()
        return dialog.exec()

    def _info(self, title: str, text: str) -> None:
        self._exec_dialog(
            QMessageBox(QMessageBox.Icon.Information, title, text, parent=self)
        )

    def _warn(self, title: str, text: str) -> None:
        self._exec_dialog(QMessageBox(QMessageBox.Icon.Warning, title, text, parent=self))

    def _question(self, title: str, text: str) -> bool:
        box = QMessageBox(
            QMessageBox.Icon.Question,
            title,
            text,
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            self,
        )
        box.button(QMessageBox.StandardButton.Yes).setText("是")
        box.button(QMessageBox.StandardButton.No).setText("否")
        return self._exec_dialog(box) == QMessageBox.StandardButton.Yes

    def _build_tray(self) -> None:
        self.tray = QSystemTrayIcon(self._make_icon(), self)
        self.tray.setToolTip("桌面便签")
        self.tray.activated.connect(
            lambda reason: self._toggle_visible()
            if reason == QSystemTrayIcon.ActivationReason.DoubleClick
            else None
        )
        self.tray.setContextMenu(self._build_menu())
        self.tray.show()

    @staticmethod
    def _make_icon() -> QIcon:
        pixmap = QPixmap(64, 64)
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor("#F5B83D"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(4, 4, 56, 56, 10, 10)
        painter.setPen(QColor("#FFFFFF"))
        for y in (22, 34, 46):
            painter.drawLine(16, y, 48, y)
        painter.end()
        return QIcon(pixmap)

    def _build_menu(self) -> QMenu:
        menu = QMenu(self)
        show_action = QAction("显示 / 隐藏", self)
        show_action.triggered.connect(self._toggle_visible)
        menu.addAction(show_action)
        menu.addSeparator()

        pin_action = QAction("窗口置顶", self, checkable=True)
        pin_action.setChecked(self.config.always_on_top)
        pin_action.toggled.connect(self._on_pin_toggled)
        menu.addAction(pin_action)

        embed_action = QAction("嵌入桌面层（实验）", self, checkable=True)
        embed_action.setChecked(self.config.desktop_embed)
        embed_action.toggled.connect(self._on_embed_toggled)
        menu.addAction(embed_action)

        lock_action = QAction("锁定位置", self, checkable=True)
        lock_action.setChecked(self.config.locked)
        lock_action.toggled.connect(self._on_lock_toggled)
        menu.addAction(lock_action)
        menu.addSeparator()

        for label, edge in (("贴到屏幕顶部", "top"), ("贴到屏幕左侧", "left"), ("贴到屏幕右侧", "right")):
            action = QAction(label, self)
            action.triggered.connect(lambda _=False, e=edge: self._dock(e))
            menu.addAction(action)
        menu.addSeparator()

        settings_action = QAction("设置…", self)
        settings_action.triggered.connect(self.open_settings)
        menu.addAction(settings_action)
        update_action = QAction("检查更新", self)
        update_action.triggered.connect(self._check_update)
        menu.addAction(update_action)
        about_action = QAction(f"关于（v{__version__}）", self)
        about_action.triggered.connect(
            lambda: self._info(
                "关于桌面便签",
                f"桌面便签 DeskSticky v{__version__}\n"
                "事项数据保存在本机数据文件夹，AI 功能需自行配置接口后才会联网。",
            )
        )
        menu.addAction(about_action)
        menu.addSeparator()
        quit_action = QAction("退出", self)
        quit_action.triggered.connect(self._quit)
        menu.addAction(quit_action)
        return menu

    # ---- 窗口行为 -------------------------------------------------
    def _apply_window_mode(self) -> None:
        flags = Qt.WindowType.FramelessWindowHint | Qt.WindowType.Tool
        if self.config.always_on_top and not self.config.desktop_embed:
            flags |= Qt.WindowType.WindowStaysOnTopHint
        was_visible = self.isVisible()
        self.setWindowFlags(flags)
        self.setWindowOpacity(1.0)  # 透明度只作用于背景/控件，见 _apply_opacity
        if was_visible:
            self.show()
        if self.config.desktop_embed:
            # 嵌入要在窗口显示后做；失败则提示并回退为普通窗口
            QTimer.singleShot(50, self._try_embed)

    def _try_embed(self) -> None:
        if self.config.desktop_embed and not embed_into_desktop(int(self.winId())):
            self.config.desktop_embed = False
            self._save_config()
            self._info(
                "嵌入桌面层",
                "当前系统未能嵌入桌面层，已回退为普通窗口。\n"
                "可以用「置顶」或把窗口贴到屏幕边缘代替。",
            )

    def _restore_geometry(self) -> None:
        self.resize(self.config.window_w, self.config.window_h)
        if self.config.window_x is not None and self.config.window_y is not None:
            self.move(self.config.window_x, self.config.window_y)
        else:
            screen = QApplication.primaryScreen().availableGeometry()
            self.move(screen.right() - self.width() - 24, screen.top() + 24)

    def _save_config(self) -> None:
        pos, size = self.pos(), self.size()
        self.config.window_x, self.config.window_y = pos.x(), pos.y()
        self.config.window_w, self.config.window_h = size.width(), size.height()
        self.config.save()

    def moveEvent(self, event) -> None:  # noqa: N802
        self._save_timer.start()
        super().moveEvent(event)

    def resizeEvent(self, event) -> None:  # noqa: N802
        self._save_timer.start()
        super().resizeEvent(event)

    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        # 点击列表空白处 / 空状态提示 -> 弹出添加栏
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            list_widget = getattr(self, "list_widget", None)
            if list_widget is not None and obj is list_widget.viewport():
                if self.list_widget.itemAt(event.pos()) is None:
                    self._show_add_bar()
                    return True
            if obj is getattr(self, "empty_label", None):
                self._show_add_bar()
                return True
        # 添加输入框 Esc 收起
        if obj is getattr(self, "add_edit", None) and event.type() == QEvent.Type.KeyPress:
            if event.key() == Qt.Key.Key_Escape:
                self._hide_add_bar()
                return True
        # 标题栏拖动
        if obj in (self.header,) or obj.parent() is self.header:
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                if not self.config.locked:
                    self._drag_offset = event.globalPosition().toPoint() - self.pos()
                return True
            if event.type() == QEvent.Type.MouseMove and self._drag_offset is not None:
                self.move(event.globalPosition().toPoint() - self._drag_offset)
                return True
            if event.type() == QEvent.Type.MouseButtonRelease:
                if self._drag_offset is not None:
                    self._drag_offset = None
                    self._snap_to_edges()
                return True
            if event.type() == QEvent.Type.ContextMenu:
                self._build_menu().exec(event.globalPos())
                return True
        return super().eventFilter(obj, event)

    # ---- 四边拉伸改大小（无边框窗口手动实现） ----
    def _edge_at(self, pos: QPoint) -> str | None:
        margin = 12
        left, right = pos.x() <= margin, pos.x() >= self.width() - margin
        top, bottom = pos.y() <= margin, pos.y() >= self.height() - margin
        edge = ("top" if top else "bottom" if bottom else "") + (
            "left" if left else "right" if right else ""
        )
        return edge or None

    _EDGE_CURSORS = {
        "left": Qt.CursorShape.SizeHorCursor,
        "right": Qt.CursorShape.SizeHorCursor,
        "top": Qt.CursorShape.SizeVerCursor,
        "bottom": Qt.CursorShape.SizeVerCursor,
        "topleft": Qt.CursorShape.SizeFDiagCursor,
        "bottomright": Qt.CursorShape.SizeFDiagCursor,
        "topright": Qt.CursorShape.SizeBDiagCursor,
        "bottomleft": Qt.CursorShape.SizeBDiagCursor,
    }

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and not self.config.locked:
            edge = self._edge_at(event.pos())
            if edge:
                self._resize_edge = edge
                self._resize_start = (event.globalPosition().toPoint(), self.geometry())
                event.accept()
                return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if self._resize_edge and self._resize_start:
            start_pos, start_geo = self._resize_start
            delta = event.globalPosition().toPoint() - start_pos
            geo = QRect(start_geo)
            if "left" in self._resize_edge:
                geo.setLeft(start_geo.left() + delta.x())
            if "right" in self._resize_edge:
                geo.setRight(start_geo.right() + delta.x())
            if "top" in self._resize_edge:
                geo.setTop(start_geo.top() + delta.y())
            if "bottom" in self._resize_edge:
                geo.setBottom(start_geo.bottom() + delta.y())
            if geo.width() >= self.minimumWidth() and geo.height() >= self.minimumHeight():
                self.setGeometry(geo)
            event.accept()
            return
        edge = None if self.config.locked else self._edge_at(event.pos())
        self.setCursor(self._EDGE_CURSORS.get(edge, Qt.CursorShape.ArrowCursor))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        if self._resize_edge:
            self._resize_edge = None
            self._resize_start = None
            self._save_timer.start()
            event.accept()
            return
        super().mouseReleaseEvent(event)

    def _snap_to_edges(self) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        x, y = self.x(), self.y()
        if abs(x - screen.left()) <= _SNAP_PX:
            x = screen.left()
        elif abs((x + self.width()) - screen.right()) <= _SNAP_PX:
            x = screen.right() - self.width()
        if abs(y - screen.top()) <= _SNAP_PX:
            y = screen.top()
        elif abs((y + self.height()) - screen.bottom()) <= _SNAP_PX:
            y = screen.bottom() - self.height()
        self.move(x, y)

    def _dock(self, edge: str) -> None:
        screen = QApplication.primaryScreen().availableGeometry()
        if edge == "top":
            self.move(self.x(), screen.top())
        elif edge == "left":
            self.move(screen.left(), self.y())
        elif edge == "right":
            self.move(screen.right() - self.width(), self.y())
        self.show()
        self.raise_()

    def _toggle_visible(self) -> None:
        if self.isVisible():
            self.hide()
        else:
            self.show()
            self.raise_()
            self.activateWindow()

    def closeEvent(self, event) -> None:  # noqa: N802
        if self._quitting:
            self._save_config()
            event.accept()
        else:
            event.ignore()
            self.hide()
            self.tray.showMessage(
                "桌面便签", "已收起到系统托盘，双击托盘图标重新打开。",
                QSystemTrayIcon.MessageIcon.Information, 2500,
            )

    def _quit(self) -> None:
        self._quitting = True
        self.tray.hide()
        QApplication.quit()

    # ---- 设置开关 -------------------------------------------------
    def _on_pin_toggled(self, checked: bool) -> None:
        self.config.always_on_top = checked
        self.pin_button.setChecked(checked)
        self._apply_window_mode()
        self._save_config()

    def _on_embed_toggled(self, checked: bool) -> None:
        self.config.desktop_embed = checked
        if not checked:
            unembed_from_desktop(int(self.winId()))
        self._apply_window_mode()
        self.show()
        self._save_config()

    def _on_lock_toggled(self, checked: bool) -> None:
        self.config.locked = checked
        self._save_config()

    def open_settings(self) -> None:
        dialog = SettingsDialog(
            self.config,
            on_export=self._export_tasks,
            on_import=self._import_tasks,
            on_open_data_dir=self._open_data_dir,
            on_ai_breakdown=self._ai_breakdown,
            on_ai_advice=self._ai_advice,
            parent=self,
        )
        if self._exec_dialog(dialog) != SettingsDialog.DialogCode.Accepted:
            return
        old_embed = self.config.desktop_embed
        self.config = dialog.config
        self.opacity_slider.setValue(int(self.config.opacity * 100))
        self._apply_opacity()
        self._refresh_category_combo()
        self.refresh()
        self.pin_button.setChecked(self.config.always_on_top)
        if old_embed and not self.config.desktop_embed:
            unembed_from_desktop(int(self.winId()))
        self._apply_window_mode()
        self.show()
        set_autostart(self.config.autostart, self._autostart_command())
        self.tray.setContextMenu(self._build_menu())  # 同步菜单里的勾选状态
        self._save_config()

    @staticmethod
    def _autostart_command() -> str:
        if getattr(sys, "frozen", False):  # PyInstaller 打包的 exe
            return f'"{sys.executable}"'
        # main.pyw 在项目根目录（src/desksticky/ui 的上三级）
        script = Path(__file__).resolve().parents[3] / "main.pyw"
        if not script.exists():
            script = Path(sys.argv[0]).resolve()
        pythonw = Path(sys.executable).with_name("pythonw.exe")
        runner = pythonw if pythonw.exists() else Path(sys.executable)
        return f'"{runner}" "{script}"'

    def _refresh_category_combo(self) -> None:
        current = self.category_combo.currentData() if hasattr(self, "category_combo") else ""
        self.category_combo.clear()
        self.category_combo.addItem("未分类", "")
        for category in self.config.categories:
            self.category_combo.addItem(category.name, category.name)
        index = self.category_combo.findData(current or "")
        self.category_combo.setCurrentIndex(max(index, 0))

    # ---- 数据操作 -------------------------------------------------
    def _switch_tab(self, status: str) -> None:
        self.current_status = status
        self.refresh()

    def refresh(self) -> None:
        counts = self.store.counts()
        for status, label in _TABS:
            self.tab_buttons[status].setText(f"{label} {counts.get(status, 0)}")
            self.tab_buttons[status].setChecked(status == self.current_status)
        self.archive_all_btn.setVisible(self.current_status == STATUS_DONE)

        self.list_widget.clear()
        tasks = self.store.list(self.current_status)
        for task in tasks:
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, task.id)
            widget = TaskItem(
                task,
                color=self.config.category_color(task.category),
                chrome_opacity=self._effective_opacity(),
            )
            widget.toggled.connect(self._on_task_toggled)
            widget.edit_requested.connect(self._edit_task)
            widget.archive_requested.connect(self._archive_task)
            widget.restore_requested.connect(self._restore_task)
            widget.delete_requested.connect(self._delete_task)
            item.setSizeHint(widget.sizeHint())
            self.list_widget.addItem(item)
            self.list_widget.setItemWidget(item, widget)

        empty_texts = {
            STATUS_ACTIVE: "没有待办事项，点击空白处添加",
            STATUS_DONE: "还没有已完成的事项",
            STATUS_ARCHIVED: "归档是空的",
        }
        self.empty_label.setText(empty_texts[self.current_status] if not tasks else "")
        self.empty_label.setVisible(not tasks)

    def _add_task(self) -> None:
        title = self.add_edit.text().strip()
        if not title:
            return
        self.store.add(
            title,
            priority=int(self.priority_combo.currentData()),
            category=self.category_combo.currentData() or "",
        )
        self.add_edit.clear()
        self.current_status = STATUS_ACTIVE
        self.refresh()

    def _on_task_toggled(self, task_id: str, checked: bool) -> None:
        task = self.store.get(task_id)
        if not task:
            return
        if checked:
            task.complete()
        else:
            task.reopen()
        self.store.update(task)
        self.refresh()

    def _edit_task(self, task_id: str) -> None:
        task = self.store.get(task_id)
        if not task:
            return
        dialog = TaskEditDialog(task, self.config.categories, self)
        if self._exec_dialog(dialog) == TaskEditDialog.DialogCode.Accepted:
            self.store.update(dialog.apply_to(task))
            self.refresh()

    def _archive_task(self, task_id: str) -> None:
        task = self.store.get(task_id)
        if task:
            task.archive()
            self.store.update(task)
            self.refresh()

    def _restore_task(self, task_id: str) -> None:
        task = self.store.get(task_id)
        if task:
            task.restore()
            self.store.update(task)
            self.refresh()

    def _delete_task(self, task_id: str) -> None:
        task = self.store.get(task_id)
        if not task:
            return
        if self._question("删除事项", f"确定删除「{task.title}」吗？此操作不可恢复。"):
            self.store.delete(task_id)
            self.refresh()

    def _archive_all_done(self) -> None:
        count = self.store.archive_all_done()
        if count:
            self.refresh()

    def _export_tasks(self) -> None:
        dialog = QFileDialog(self, "导出事项", "desksticky-tasks.json", "JSON 文件 (*.json)")
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        path = dialog.selectedFiles()[0] if self._exec_dialog(dialog) else ""

        if path:
            self.store.export_to(Path(path))
            self._info("导出", f"已导出到：\n{path}")

    def _import_tasks(self) -> None:
        dialog = QFileDialog(self, "导入事项", "", "JSON 文件 (*.json)")
        path = dialog.selectedFiles()[0] if self._exec_dialog(dialog) else ""

        if path:
            count = self.store.import_from(Path(path))
            self.refresh()
            self._info("导入", f"已导入 {count} 条事项（按 id 合并）。")

    def _open_data_dir(self) -> None:
        folder = data_dir()
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    # ---- AI -------------------------------------------------------
    def _selected_task(self):
        item = self.list_widget.currentItem()
        if item:
            task = self.store.get(item.data(Qt.ItemDataRole.UserRole))
            if task:
                return task
        active = self.store.list(STATUS_ACTIVE)
        return active[0] if active else None

    def _run_ai(self, fn, on_success) -> None:
        if self._ai_busy:
            self._info("AI", "AI 正在处理中，请稍等。")
            return
        self._ai_busy = True
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        self._worker = FunctionWorker(fn, self)

        def done(result):
            self._ai_busy = False
            QApplication.restoreOverrideCursor()
            self.refresh()
            on_success(result)

        def failed(message):
            self._ai_busy = False
            QApplication.restoreOverrideCursor()
            self.refresh()
            self._warn("AI", message)

        self._worker.succeeded.connect(done)
        self._worker.failed.connect(failed)
        self._worker.start()

    def _ai_breakdown(self) -> None:
        task = self._selected_task()
        if not task:
            self._info("AI 拆解", "先添加或选中一个待办事项。")
            return
        service = AIService(self.config.ai)

        def show(lines: list[str]) -> None:
            if not lines:
                self._info("AI 拆解", "AI 没有返回可用的子事项。")
                return
            dialog = AIResultDialog(f"拆解：{task.title}", lines=lines, parent=self)
            if self._exec_dialog(dialog) == AIResultDialog.DialogCode.Accepted:
                for line in dialog.selected_lines():
                    self.store.add(line, priority=task.priority, category=task.category)
                self.current_status = STATUS_ACTIVE
                self.refresh()

        self._run_ai(lambda: service.breakdown(task), show)

    def _ai_advice(self) -> None:
        tasks = self.store.list(STATUS_ACTIVE)
        service = AIService(self.config.ai)
        self._run_ai(
            lambda: service.daily_advice(tasks),
            lambda text: self._exec_dialog(AIResultDialog("AI 今日建议", text=text, parent=self)),
        )

    # ---- 检查更新 -------------------------------------------------
    def _check_update(self) -> None:
        if not self.config.update_url:
            self._info(
                "检查更新",
                "还没有配置更新地址。\n在「设置 → 数据与更新」填入返回版本 JSON 的地址后即可启用（格式见 README）。",
            )
            return
        self._worker = FunctionWorker(
            lambda: check_update(self.config.update_url, __version__), self
        )

        def done(result):
            if not result:
                self._info("检查更新", f"已是最新版本 v{__version__}。")
                return
            box = QMessageBox(self)
            box.setWindowTitle("发现新版本")
            box.setText(f"新版本 v{result['version']}\n{result['notes']}")
            if result["download_url"]:
                open_btn = box.addButton("打开下载页", QMessageBox.ButtonRole.AcceptRole)
                box.addButton("以后再说", QMessageBox.ButtonRole.RejectRole)
                self._exec_dialog(box)
                if box.clickedButton() is open_btn:
                    QDesktopServices.openUrl(QUrl(result["download_url"]))
            else:
                self._exec_dialog(box)

        self._worker.succeeded.connect(done)
        self._worker.failed.connect(
            lambda msg: self._warn("检查更新", f"检查失败：{msg}")
        )
        self._worker.start()


def run() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("DeskSticky")
    app.setQuitOnLastWindowClosed(False)  # 关窗口只是收进托盘
    config = AppConfig.load()
    store = TaskStore(data_dir() / "tasks.json")
    if not config.welcomed:
        store.add("欢迎使用桌面便签：勾选左侧方框完成事项", priority=1, category="短期事项")
        store.add("双击事项可编辑分类和颜色；点「归档」收进归档页签", category="查资料")
        store.add("拖动标题栏移动，拖近屏幕边缘自动吸附；右键有更多选项", category="长期事项")
        config.welcomed = True
        config.save()
    app.setStyleSheet(theme_qss(config.theme, config.bg_color, bg_alpha=config.opacity))
    window = MainWindow(config, store)
    window.show()
    _start_dev_reload(app, window)
    return app.exec()


def _start_dev_reload(app: QApplication, window: MainWindow) -> None:
    """开发模式（DESKSTICKY_DEV=1）：源码一改，程序自动重启加载新代码。

    配合本机 Claude Code / Codex 改代码用，免去手动关开。
    """
    import os

    if os.environ.get("DESKSTICKY_DEV") != "1":
        return
    src_dir = Path(__file__).resolve().parents[2]

    def snapshot() -> dict[str, float]:
        return {
            str(p): p.stat().st_mtime
            for p in src_dir.rglob("*.py")
            if "__pycache__" not in p.parts
        }

    state = {"files": snapshot()}

    def check() -> None:
        current = snapshot()
        if current != state["files"]:
            window._save_config()
            os.execv(sys.executable, [sys.executable, *sys.argv])

    timer = QTimer(app)
    timer.timeout.connect(check)
    timer.start(1000)
