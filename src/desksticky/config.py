"""应用配置：窗口状态、外观、AI 接口设置。

配置文件在 %APPDATA%\\DeskSticky\\config.json（Windows），
事项数据在同目录 tasks.json。删掉整个文件夹即完全卸载（exe 版）。
"""

from __future__ import annotations

import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from . import APP_NAME
from .utils import atomic_write_json, read_json


def data_dir() -> Path:
    override = os.environ.get("DESKSTICKY_HOME")
    if override:
        return Path(override)
    appdata = os.environ.get("APPDATA")  # Windows
    if appdata:
        return Path(appdata) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


@dataclass
class AIConfig:
    """AI 接口设置。默认按 DeepSeek 的 OpenAI 兼容格式预填，
    换成任何 OpenAI 兼容服务（通义、Kimi、本地 Ollama 等）只需改地址和模型名。
    """

    enabled: bool = False
    provider: str = "openai_compatible"  # 以后加新厂商时在这里扩展
    base_url: str = "https://api.deepseek.com"
    api_key: str = ""  # 明文存本地配置文件；更推荐用环境变量 DESKSTICKY_AI_KEY
    model: str = ""  # 例如你账号可用的模型名，填好后在设置里点「测试连接」
    timeout_seconds: int = 30
    mock: bool = False  # 离线演示模式：不联网，返回示例结果，方便调界面

    def resolved_api_key(self) -> str:
        return os.environ.get("DESKSTICKY_AI_KEY", "") or self.api_key

    def is_ready(self) -> bool:
        if self.mock:
            return True
        return bool(
            self.enabled and self.base_url and self.model and self.resolved_api_key()
        )


@dataclass
class Category:
    """事项分类：名称 + 字体颜色。用户可在设置里增删改。"""

    name: str
    color: str  # "#RRGGBB"


DEFAULT_CATEGORIES = [
    Category("长期事项", "#6C5CE7"),
    Category("短期事项", "#E0483E"),
    Category("查资料", "#1E88C7"),
    Category("工作", "#D9820B"),
    Category("生活", "#2E9E5B"),
]


@dataclass
class AppConfig:
    theme: str = "light"  # light / dark
    bg_color: str = ""  # 自定义背景色 "#RRGGBB"，空 = 用主题默认
    opacity: float = 0.97
    font_size: int = 13  # 待办事项标题字号（px），类别字号自动小 2px
    categories: list[Category] = field(
        default_factory=lambda: [Category(c.name, c.color) for c in DEFAULT_CATEGORIES]
    )
    always_on_top: bool = True
    desktop_embed: bool = False  # 嵌入桌面层（实验，见 platform_win.py）
    locked: bool = False  # 锁定位置，不能拖动
    autostart: bool = False
    window_x: int | None = None
    window_y: int | None = None
    window_w: int = 400
    window_h: int = 580
    update_url: str = ""  # 预留：填一个返回 {"version": "x.y.z", ...} 的 JSON 地址即可启用检查更新
    welcomed: bool = False  # 是否已放过首次使用的示例事项
    ai: AIConfig = field(default_factory=AIConfig)

    @classmethod
    def load(cls, path: Path | None = None) -> "AppConfig":
        path = path or (data_dir() / "config.json")
        raw = read_json(path, default={})
        if not isinstance(raw, dict):
            raw = {}
        ai_raw = raw.pop("ai", {}) if isinstance(raw.get("ai", {}), dict) else {}
        categories_raw = raw.pop("categories", None)
        known = {f.name for f in fields(cls)}
        cfg = cls(**{k: v for k, v in raw.items() if k in known})
        ai_known = {f.name for f in fields(AIConfig)}
        cfg.ai = AIConfig(**{k: v for k, v in ai_raw.items() if k in ai_known})
        if isinstance(categories_raw, list):
            categories = []
            for item in categories_raw:
                if isinstance(item, dict) and item.get("name"):
                    categories.append(
                        Category(str(item["name"]), str(item.get("color", "#888888")))
                    )
            cfg.categories = categories
        return cfg

    def category_color(self, name: str) -> str:
        for category in self.categories:
            if category.name == name:
                return category.color
        return ""

    def save(self, path: Path | None = None) -> None:
        path = path or (data_dir() / "config.json")
        atomic_write_json(path, asdict(self))
