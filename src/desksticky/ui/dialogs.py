"""弹窗：编辑事项、设置、AI 结果。"""

from __future__ import annotations

import copy

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDateEdit,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..ai import AIService
from ..config import AppConfig, Category
from ..models import PRIORITY_LABELS, Task
from .worker import FunctionWorker


def keep_on_top(dialog: QDialog) -> QDialog:
    """便签本体置顶时，弹窗也要置顶，否则会被便签遮挡。"""
    parent = dialog.parentWidget()
    if parent and parent.windowFlags() & Qt.WindowType.WindowStaysOnTopHint:
        dialog.setWindowFlag(Qt.WindowType.WindowStaysOnTopHint, True)
    return dialog


class TaskEditDialog(QDialog):
    """新建 / 编辑事项。"""

    def __init__(
        self,
        task: Task | None = None,
        categories: list[Category] | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("编辑事项" if task else "新建事项")
        self.setMinimumWidth(340)
        self._task = task

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.title_edit = QLineEdit(task.title if task else "")
        self.title_edit.setPlaceholderText("事项标题")
        form.addRow("标题", self.title_edit)

        self.note_edit = QTextEdit(task.note if task else "")
        self.note_edit.setPlaceholderText("备注（可空）")
        self.note_edit.setFixedHeight(70)
        form.addRow("备注", self.note_edit)

        self.priority_combo = QComboBox()
        for value in sorted(PRIORITY_LABELS):
            self.priority_combo.addItem(PRIORITY_LABELS[value], value)
        if task:
            self.priority_combo.setCurrentIndex(task.priority)
        form.addRow("优先级", self.priority_combo)

        self.category_combo = QComboBox()
        self.category_combo.addItem("未分类", "")
        for category in categories or []:
            self.category_combo.addItem(category.name, category.name)
        if task and task.category:
            index = self.category_combo.findData(task.category)
            if index < 0:  # 分类已被删除但事项还挂着旧名，保留显示
                self.category_combo.addItem(task.category, task.category)
                index = self.category_combo.count() - 1
            self.category_combo.setCurrentIndex(index)
        form.addRow("分类", self.category_combo)

        due_row = QHBoxLayout()
        self.due_check = QCheckBox("有截止日期")
        self.due_edit = QDateEdit()
        self.due_edit.setCalendarPopup(True)
        self.due_edit.setDisplayFormat("yyyy-MM-dd")
        if task and task.due_at:
            self.due_check.setChecked(True)
            self.due_edit.setDate(QDate.fromString(task.due_at, "yyyy-MM-dd"))
        else:
            self.due_edit.setDate(QDate.currentDate())
        self.due_edit.setEnabled(self.due_check.isChecked())
        self.due_check.toggled.connect(self.due_edit.setEnabled)
        due_row.addWidget(self.due_check)
        due_row.addWidget(self.due_edit)
        form.addRow("截止", due_row)

        self.tags_edit = QLineEdit(" ".join(task.tags) if task else "")
        self.tags_edit.setPlaceholderText("标签，空格分隔（可空）")
        form.addRow("标签", self.tags_edit)
        layout.addLayout(form)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _on_save(self) -> None:
        if not self.title_edit.text().strip():
            box = keep_on_top(QMessageBox(QMessageBox.Icon.Warning, "提示", "标题不能为空", parent=self))
            box.exec()
            return
        self.accept()

    def apply_to(self, task: Task) -> Task:
        task.title = self.title_edit.text().strip()
        task.note = self.note_edit.toPlainText().strip()
        task.priority = int(self.priority_combo.currentData())
        task.category = self.category_combo.currentData() or ""
        task.due_at = (
            self.due_edit.date().toString("yyyy-MM-dd") if self.due_check.isChecked() else None
        )
        task.tags = self.tags_edit.text().split()
        return task

    def new_task(self) -> Task:
        return self.apply_to(Task(title=""))


class SettingsDialog(QDialog):
    """设置：外观 / 窗口行为 / AI 接口 / 数据。保存后从 .config 读新配置。"""

    def __init__(
        self,
        config: AppConfig,
        on_export,
        on_import,
        on_open_data_dir,
        on_ai_breakdown=None,
        on_ai_advice=None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("设置")
        self.setMinimumWidth(420)
        self.resize(460, 640)
        self.config = copy.deepcopy(config)
        self._worker: FunctionWorker | None = None

        outer = QVBoxLayout(self)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.Shape.NoFrame)
        content = QWidget()
        layout = QVBoxLayout(content)
        scroll.setWidget(content)
        outer.addWidget(scroll)

        # ---- 外观与窗口 ----
        appearance = QGroupBox("外观与窗口")
        form = QFormLayout(appearance)
        self.theme_combo = QComboBox()
        self.theme_combo.addItem("浅色（便签纸）", "light")
        self.theme_combo.addItem("深色", "dark")
        self.theme_combo.setCurrentIndex(0 if config.theme == "light" else 1)
        form.addRow("主题", self.theme_combo)

        opacity_row = QHBoxLayout()
        self.opacity_slider = QSlider(Qt.Orientation.Horizontal)
        self.opacity_slider.setRange(5, 100)
        self.opacity_slider.setValue(int(config.opacity * 100))
        self.opacity_label = QLabel(f"{int(config.opacity * 100)}%")
        self.opacity_slider.valueChanged.connect(
            lambda v: self.opacity_label.setText(f"{v}%")
        )
        opacity_row.addWidget(self.opacity_slider)
        opacity_row.addWidget(self.opacity_label)
        form.addRow("背景不透明度", opacity_row)

        font_row = QHBoxLayout()
        self.font_slider = QSlider(Qt.Orientation.Horizontal)
        self.font_slider.setRange(11, 22)
        self.font_slider.setValue(config.font_size)
        self.font_slider.setToolTip("待办事项标题字号，类别字号自动小 2px")
        self.font_label = QLabel(f"{config.font_size}px")
        self.font_slider.valueChanged.connect(
            lambda v: self.font_label.setText(f"{v}px")
        )
        font_row.addWidget(self.font_slider)
        font_row.addWidget(self.font_label)
        form.addRow("事项字号", font_row)

        self._bg_color = config.bg_color
        bg_row = QHBoxLayout()
        self.bg_button = QPushButton()
        self.bg_button.clicked.connect(self._pick_bg_color)
        self._refresh_bg_button()
        bg_row.addWidget(self.bg_button)
        reset_bg = QPushButton("恢复主题默认")
        reset_bg.clicked.connect(self._reset_bg_color)
        bg_row.addWidget(reset_bg)
        bg_row.addStretch()
        form.addRow("背景颜色", bg_row)

        self.top_check = QCheckBox("窗口置顶（始终在最前面）")
        self.top_check.setChecked(config.always_on_top)
        form.addRow("", self.top_check)
        self.embed_check = QCheckBox("嵌入桌面层（实验：贴在壁纸上、不遮挡其他窗口）")
        self.embed_check.setChecked(config.desktop_embed)
        form.addRow("", self.embed_check)
        self.lock_check = QCheckBox("锁定位置（不能拖动）")
        self.lock_check.setChecked(config.locked)
        form.addRow("", self.lock_check)
        self.autostart_check = QCheckBox("开机自启")
        self.autostart_check.setChecked(config.autostart)
        form.addRow("", self.autostart_check)
        layout.addWidget(appearance)

        # ---- 分类与颜色 ----
        category_box = QGroupBox("事项分类（字体颜色）")
        category_layout = QVBoxLayout(category_box)
        self._category_rows: list[dict] = []
        self._category_rows_layout = QVBoxLayout()
        category_layout.addLayout(self._category_rows_layout)
        for category in config.categories:
            self._add_category_row(category.name, category.color)
        add_category = QPushButton("＋ 新增分类")
        add_category.clicked.connect(lambda: self._add_category_row("新分类", "#888888"))
        category_layout.addWidget(add_category)
        layout.addWidget(category_box)

        # ---- AI 接口 ----
        ai_box = QGroupBox("AI 接口（OpenAI 兼容格式）")
        ai_form = QFormLayout(ai_box)
        self.ai_enabled = QCheckBox("启用 AI 功能")
        self.ai_enabled.setChecked(config.ai.enabled)
        ai_form.addRow("", self.ai_enabled)
        self.ai_mock = QCheckBox("离线演示模式（不联网，返回示例结果）")
        self.ai_mock.setChecked(config.ai.mock)
        ai_form.addRow("", self.ai_mock)
        self.ai_base_url = QLineEdit(config.ai.base_url)
        self.ai_base_url.setPlaceholderText("https://api.deepseek.com")
        ai_form.addRow("接口地址", self.ai_base_url)
        self.ai_model = QLineEdit(config.ai.model)
        self.ai_model.setPlaceholderText("你账号可用的模型名")
        ai_form.addRow("模型名", self.ai_model)
        self.ai_key = QLineEdit(config.ai.api_key)
        self.ai_key.setEchoMode(QLineEdit.EchoMode.Password)
        self.ai_key.setPlaceholderText("API Key（也可改用环境变量 DESKSTICKY_AI_KEY）")
        ai_form.addRow("API Key", self.ai_key)
        test_row = QHBoxLayout()
        self.test_button = QPushButton("测试连接")
        self.test_button.clicked.connect(self._test_ai)
        self.test_label = QLabel("")
        self.test_label.setObjectName("muted")
        test_row.addWidget(self.test_button)
        test_row.addWidget(self.test_label, stretch=1)
        ai_form.addRow("", test_row)
        ai_action_row = QHBoxLayout()
        breakdown_btn = QPushButton("AI 拆解选中事项")
        breakdown_btn.setToolTip("把主界面选中的事项（没选则第一个待办）拆成子事项")
        if on_ai_breakdown:
            breakdown_btn.clicked.connect(lambda: on_ai_breakdown())
        ai_action_row.addWidget(breakdown_btn)
        advice_btn = QPushButton("AI 今日建议")
        advice_btn.setToolTip("根据当前待办给出今日安排建议")
        if on_ai_advice:
            advice_btn.clicked.connect(lambda: on_ai_advice())
        ai_action_row.addWidget(advice_btn)
        ai_form.addRow("", ai_action_row)
        layout.addWidget(ai_box)

        # ---- 数据与更新 ----
        data_box = QGroupBox("数据与更新")
        data_layout = QVBoxLayout(data_box)
        row = QHBoxLayout()
        for text, handler in (
            ("导出事项", on_export),
            ("导入事项", on_import),
            ("打开数据文件夹", on_open_data_dir),
        ):
            btn = QPushButton(text)
            btn.clicked.connect(handler)
            row.addWidget(btn)
        data_layout.addLayout(row)
        update_form = QFormLayout()
        self.update_url = QLineEdit(config.update_url)
        self.update_url.setPlaceholderText("检查更新的 JSON 地址（可空，见 README）")
        update_form.addRow("更新地址", self.update_url)
        data_layout.addLayout(update_form)
        layout.addWidget(data_box)

        version_label = QLabel(f"桌面便签 v{__version__} · 数据保存在本机，不自动上传")
        version_label.setObjectName("muted")
        outer.addWidget(version_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.button(QDialogButtonBox.StandardButton.Save).setText("保存")
        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        buttons.accepted.connect(self._on_save)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)

    # ---- 背景色 / 分类编辑 ----
    def _refresh_bg_button(self) -> None:
        if self._bg_color:
            self.bg_button.setText(self._bg_color)
            self.bg_button.setStyleSheet(
                f"background: {self._bg_color}; border: 1px solid #999;"
            )
        else:
            self.bg_button.setText("主题默认（点此选色）")
            self.bg_button.setStyleSheet("")

    def _pick_bg_color(self) -> None:
        initial = QColor(self._bg_color) if self._bg_color else QColor("#FFFBEB")
        dialog = keep_on_top(QColorDialog(initial, self))
        dialog.setWindowTitle("选择便签背景颜色")
        if dialog.exec() == QColorDialog.DialogCode.Accepted:
            self._bg_color = dialog.selectedColor().name()
            self._refresh_bg_button()

    def _reset_bg_color(self) -> None:
        self._bg_color = ""
        self._refresh_bg_button()

    def _add_category_row(self, name: str, color: str) -> None:
        row_widget = QWidget()
        row = QHBoxLayout(row_widget)
        row.setContentsMargins(0, 0, 0, 0)
        name_edit = QLineEdit(name)
        color_button = QPushButton(color)
        color_button.setStyleSheet(f"background: {color}; color: #FFFFFF; border: 1px solid #999;")
        delete_button = QPushButton("删除")
        entry = {"widget": row_widget, "name": name_edit, "color": color, "button": color_button}
        color_button.clicked.connect(lambda: self._pick_category_color(entry))
        delete_button.clicked.connect(lambda: self._remove_category_row(entry))
        row.addWidget(name_edit, stretch=1)
        row.addWidget(color_button)
        row.addWidget(delete_button)
        self._category_rows.append(entry)
        self._category_rows_layout.addWidget(row_widget)

    def _pick_category_color(self, entry: dict) -> None:
        dialog = keep_on_top(QColorDialog(QColor(entry["color"]), self))
        dialog.setWindowTitle("选择分类字体颜色")
        if dialog.exec() == QColorDialog.DialogCode.Accepted:
            entry["color"] = dialog.selectedColor().name()
            entry["button"].setText(entry["color"])
            entry["button"].setStyleSheet(
                f"background: {entry['color']}; color: #FFFFFF; border: 1px solid #999;"
            )

    def _remove_category_row(self, entry: dict) -> None:
        self._category_rows.remove(entry)
        entry["widget"].setParent(None)
        entry["widget"].deleteLater()

    def _collect_ai(self):
        ai = copy.deepcopy(self.config.ai)
        ai.enabled = self.ai_enabled.isChecked()
        ai.mock = self.ai_mock.isChecked()
        ai.base_url = self.ai_base_url.text().strip()
        ai.model = self.ai_model.text().strip()
        ai.api_key = self.ai_key.text().strip()
        return ai

    def _test_ai(self) -> None:
        self.test_button.setEnabled(False)
        self.test_label.setText("连接中…")
        service = AIService(self._collect_ai())
        self._worker = FunctionWorker(service.test_connection, self)
        self._worker.succeeded.connect(
            lambda reply: self._test_done(f"连接正常，模型回复：{reply}")
        )
        self._worker.failed.connect(lambda msg: self._test_done(f"失败：{msg}"))
        self._worker.start()

    def _test_done(self, text: str) -> None:
        self.test_button.setEnabled(True)
        self.test_label.setText(text)

    def _on_save(self) -> None:
        cfg = self.config
        cfg.theme = self.theme_combo.currentData()
        cfg.bg_color = self._bg_color
        cfg.categories = [
            Category(entry["name"].text().strip(), entry["color"])
            for entry in self._category_rows
            if entry["name"].text().strip()
        ]
        cfg.opacity = self.opacity_slider.value() / 100
        cfg.font_size = self.font_slider.value()
        cfg.always_on_top = self.top_check.isChecked()
        cfg.desktop_embed = self.embed_check.isChecked()
        cfg.locked = self.lock_check.isChecked()
        cfg.autostart = self.autostart_check.isChecked()
        cfg.update_url = self.update_url.text().strip()
        cfg.ai = self._collect_ai()
        self.accept()


class AIResultDialog(QDialog):
    """展示 AI 结果。lines 模式可勾选子事项加入待办；text 模式只展示。"""

    def __init__(
        self,
        title: str,
        lines: list[str] | None = None,
        text: str | None = None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(360)
        layout = QVBoxLayout(self)
        self.list_widget: QListWidget | None = None
        if lines is not None:
            layout.addWidget(QLabel("勾选要加入待办的子事项："))
            self.list_widget = QListWidget()
            for line in lines:
                item = QListWidgetItem(line)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(Qt.CheckState.Checked)
                self.list_widget.addItem(item)
            layout.addWidget(self.list_widget)
            buttons = QDialogButtonBox(
                QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
            )
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText("加入待办")
            buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("取消")
        else:
            view = QTextEdit(text or "")
            view.setReadOnly(True)
            layout.addWidget(view)
            buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok)
            buttons.button(QDialogButtonBox.StandardButton.Ok).setText("知道了")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_lines(self) -> list[str]:
        if not self.list_widget:
            return []
        return [
            self.list_widget.item(i).text()
            for i in range(self.list_widget.count())
            if self.list_widget.item(i).checkState() == Qt.CheckState.Checked
        ]
