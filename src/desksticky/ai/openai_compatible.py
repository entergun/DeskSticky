"""OpenAI 兼容接口实现（DeepSeek / 通义 / Kimi / Ollama 等都适用）。

只用标准库 urllib，不引入额外依赖，打包体积小、维护简单。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request

from .base import AIError


class OpenAICompatibleProvider:
    def __init__(self, base_url: str, api_key: str, model: str, timeout: int = 30):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.model = model
        self.timeout = timeout

    def _endpoint(self) -> str:
        if self.base_url.endswith("/chat/completions"):
            return self.base_url
        return f"{self.base_url}/chat/completions"

    def chat(self, messages: list[dict[str, str]]) -> str:
        payload = json.dumps(
            {"model": self.model, "messages": messages, "temperature": 0.3},
            ensure_ascii=False,
        ).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint(),
            data=payload,
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", "ignore")[:300]
            raise AIError(f"AI 服务返回 HTTP {exc.code}：{detail}") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise AIError(f"连不上 AI 服务（{self.base_url}）：{exc}") from exc
        except ValueError as exc:
            raise AIError("AI 服务返回的不是有效 JSON") from exc

        try:
            return data["choices"][0]["message"]["content"].strip()
        except (KeyError, IndexError, TypeError, AttributeError) as exc:
            raise AIError(f"AI 返回格式不符合 OpenAI 兼容规范：{str(data)[:300]}") from exc
