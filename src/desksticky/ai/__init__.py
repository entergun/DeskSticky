"""AI 接口层：base（抽象）/ openai_compatible（实现）/ service（业务）。"""

from .base import AIError, AINotConfigured
from .service import AIService

__all__ = ["AIError", "AINotConfigured", "AIService"]
