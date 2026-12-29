"""检查更新（预留接口）。

在设置里填一个 update_url，指向返回如下 JSON 的地址即可启用：
    {"version": "0.2.0", "notes": "更新说明", "download_url": "https://..."}
不填则不联网、不检查。
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request


def parse_version(text: str) -> tuple[int, ...]:
    parts = []
    for chunk in text.strip().lstrip("v").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts) or (0,)


def check_update(update_url: str, current_version: str, timeout: int = 10) -> dict | None:
    """有新版返回 {"version", "notes", "download_url"}，否则返回 None。
    网络错误直接抛给调用方提示用户。"""
    request = urllib.request.Request(
        update_url, headers={"User-Agent": "DeskSticky updater"}
    )
    with urllib.request.urlopen(request, timeout=timeout) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    latest = str(data.get("version", ""))
    if latest and parse_version(latest) > parse_version(current_version):
        return {
            "version": latest,
            "notes": str(data.get("notes", "")),
            "download_url": str(data.get("download_url", "")),
        }
    return None
