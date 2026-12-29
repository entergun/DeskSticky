"""AI 接口的抽象层。

界面和业务只依赖 AIService（service.py），不直接碰任何厂商 SDK。
以后接新厂商：照 MockProvider 的样子实现一个 chat()，
再在 service.make_provider() 里加一个分支即可。
"""

from __future__ import annotations

from typing import Protocol


class AIError(Exception):
    """AI 调用失败（网络、鉴权、返回格式等），message 可直接给用户看。"""


class AINotConfigured(AIError):
    """AI 还没配置好（没开开关 / 没填 key 或模型名）。"""


class AIProvider(Protocol):
    def chat(self, messages: list[dict[str, str]]) -> str:
        """传入 OpenAI 风格的 messages，返回模型回复的纯文本。"""
        ...


class MockProvider:
    """离线演示：不联网，返回固定示例。调界面、写测试时用。"""

    def chat(self, messages: list[dict[str, str]]) -> str:
        last = messages[-1]["content"] if messages else ""
        if "拆解" in last or "子事项" in last:
            return (
                "明确目标和完成标准\n"
                "列出需要的材料 / 资料\n"
                "先做最小可验证的一步\n"
                "检查结果并记录问题\n"
                "整理收尾并归档"
            )
        return "（离线演示）先处理紧急且重要的事项，其余按截止日期排；今天只承诺能完成的三件。"
