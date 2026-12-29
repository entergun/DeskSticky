"""界面样式（QSS）。浅色是便签纸的暖黄，深色是深灰配琥珀色。
改配色只动这个文件。"""

from __future__ import annotations

_THEMES = {
    "light": {
        "bg": "#FFFBEB",
        "panel": "#FFFFFF",
        "border": "#F0E2B6",
        "text": "#3F3A2E",
        "muted": "#9A8F73",
        "accent": "#E8A020",
        "accent_text": "#FFFFFF",
        "hover": "#FFF3D6",
        "input_bg": "#FFFFFF",
    },
    "dark": {
        "bg": "#23262F",
        "panel": "#2C303B",
        "border": "#3A3F4D",
        "text": "#E8E6DF",
        "muted": "#9AA0AE",
        "accent": "#E8A020",
        "accent_text": "#1E1A10",
        "hover": "#343945",
        "input_bg": "#1C1F27",
    },
}


def _rgba(hex_color: str, alpha: float) -> str:
    hex_color = hex_color.lstrip("#")
    r, g, b = (int(hex_color[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r}, {g}, {b}, {max(0.0, min(1.0, alpha)):.2f})"


def theme_qss(theme: str, bg_color: str = "", bg_alpha: float = 1.0) -> str:
    c = dict(_THEMES.get(theme, _THEMES["light"]))
    if bg_color:
        c["bg"] = bg_color  # 用户自定义便签背景色，覆盖主题默认
    # 背景透明度只作用于便签底色和边框，事项文字不受影响
    c["bg"] = _rgba(c["bg"], bg_alpha)
    c["border"] = _rgba(c["border"], max(bg_alpha, 0.15))
    return f"""
    QWidget {{ color: {c['text']}; font-family: "Microsoft YaHei UI", "Noto Sans CJK SC", sans-serif; font-size: 13px; }}
    QWidget#root {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 12px; }}
    QLabel#title {{ font-size: 15px; font-weight: bold; }}
    QLabel#muted, QLabel#footer {{ color: {c['muted']}; font-size: 11px; }}
    QLineEdit, QTextEdit, QComboBox, QDateEdit {{
        background: {c['input_bg']}; border: 1px solid {c['border']};
        border-radius: 6px; padding: 5px 7px; selection-background-color: {c['accent']};
    }}
    QLineEdit:focus, QTextEdit:focus {{ border-color: {c['accent']}; }}
    QPushButton {{
        background: {c['panel']}; border: 1px solid {c['border']};
        border-radius: 6px; padding: 5px 10px;
    }}
    QPushButton:hover {{ background: {c['hover']}; }}
    QPushButton#accent {{ background: {c['accent']}; color: {c['accent_text']}; border: none; font-weight: bold; }}
    QPushButton#accent:hover {{ background: {c['accent']}; }}
    QPushButton#icon {{ border: none; background: transparent; padding: 3px 6px; color: {c['muted']}; }}
    QPushButton#icon:hover {{ color: {c['text']}; background: {c['hover']}; }}
    QPushButton#icon:checked {{ color: {c['accent']}; font-weight: bold; }}
    QPushButton#tab {{ border: none; background: transparent; color: {c['muted']}; padding: 5px 8px; }}
    QPushButton#tab:checked {{ color: {c['accent']}; font-weight: bold; border-bottom: 2px solid {c['accent']}; }}
    QListWidget {{ background: transparent; border: none; outline: none; }}
    QListWidget::item {{ border: none; padding: 1px 2px; }}
    QListWidget::item:selected {{ background: {c['hover']}; border-radius: 8px; }}
    QScrollBar:vertical {{ background: transparent; width: 8px; margin: 0; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 24px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QCheckBox::indicator {{ width: 16px; height: 16px; border-radius: 4px;
        border: 1.5px solid {c['muted']}; background: {c['panel']}; }}
    QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; }}
    QMenu {{ background: {c['panel']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 4px; }}
    QMenu::item {{ padding: 5px 18px; border-radius: 5px; }}
    QMenu::item:selected {{ background: {c['hover']}; }}
    QDialog {{ background: {c['bg']}; }}
    QGroupBox {{ border: 1px solid {c['border']}; border-radius: 8px; margin-top: 10px; padding-top: 8px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 8px; color: {c['muted']}; }}
    """
