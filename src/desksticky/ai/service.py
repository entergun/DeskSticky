"""AI 业务层：把「拆解事项 / 今日建议」这类功能收在这里。

界面只调用 AIService 的方法；提示词、结果解析都在这一层，
换模型或改提示词不用动界面代码。
"""

from __future__ import annotations

import re

from ..config import AIConfig
from ..models import PRIORITY_LABELS, Task
from .base import AINotConfigured, AIProvider, MockProvider
from .openai_compatible import OpenAICompatibleProvider

SYSTEM_PROMPT = "你是一个简洁务实的事项助手，回答用中文，不说废话。"


def make_provider(config: AIConfig) -> AIProvider:
    if config.mock:
        return MockProvider()
    if not config.is_ready():
        raise AINotConfigured(
            "AI 还没配置好：请在「设置 → AI 接口」里打开开关，"
            "填好接口地址、API Key 和模型名（或先打开离线演示模式）。"
        )
    if config.provider == "openai_compatible":
        return OpenAICompatibleProvider(
            base_url=config.base_url,
            api_key=config.resolved_api_key(),
            model=config.model,
            timeout=config.timeout_seconds,
        )
    raise AINotConfigured(f"不支持的 AI provider：{config.provider}")


class AIService:
    def __init__(self, config: AIConfig):
        self.config = config

    def _chat(self, user_prompt: str) -> str:
        provider = make_provider(self.config)
        return provider.chat(
            [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ]
        )

    def test_connection(self) -> str:
        return self._chat("回复两个字：正常")

    def breakdown(self, task: Task) -> list[str]:
        """把一个事项拆成可执行的子事项列表。"""
        note = f"\n补充说明：{task.note}" if task.note else ""
        reply = self._chat(
            f"把下面这个事项拆解为 3~7 个可执行的子事项，"
            f"每行一个，不要编号，不要解释。\n事项：{task.title}{note}"
        )
        return parse_lines(reply)

    def daily_advice(self, tasks: list[Task]) -> str:
        """根据当前待办给出简短的今日安排建议。"""
        if not tasks:
            return "当前没有待办事项。"
        lines = []
        for t in tasks[:30]:
            due = f"，截止 {t.due_at}" if t.due_at else ""
            lines.append(f"- [{PRIORITY_LABELS.get(t.priority, '普通')}] {t.title}{due}")
        return self._chat(
            "下面是我的待办事项。用不超过 150 字给出今天的安排建议："
            "先做哪几件、哪些可以推迟、有什么风险。\n" + "\n".join(lines)
        )


def parse_lines(reply: str) -> list[str]:
    """把模型回复解析成干净的行列表：去掉编号、项目符号和空行。"""
    result = []
    for line in reply.splitlines():
        text = re.sub(r"^\s*(?:[-*•·]|\d+[.、)）])\s*", "", line).strip()
        if text:
            result.append(text)
    return result
