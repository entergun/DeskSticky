"""Windows 平台相关功能，全部隔离在这个文件里：
开机自启（注册表）、嵌入桌面层（WorkerW）。

非 Windows 环境下所有函数都安全地返回 False，方便在别的系统上开发调试。
"""

from __future__ import annotations

import sys

from . import APP_NAME

IS_WINDOWS = sys.platform.startswith("win")


def set_autostart(enabled: bool, command: str) -> bool:
    """写/删 HKCU 的 Run 项，实现开机自启（不需要管理员权限）。"""
    if not IS_WINDOWS:
        return False
    try:
        import winreg

        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Run",
            0,
            winreg.KEY_SET_VALUE,
        )
        try:
            if enabled:
                winreg.SetValueEx(key, APP_NAME, 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, APP_NAME)
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)
        return True
    except OSError:
        return False


def embed_into_desktop(hwnd: int) -> bool:
    """把窗口嵌入桌面图标层（WorkerW），像桌面小部件一样贴在壁纸上。

    这是社区常用的做法，但依赖 Windows 的窗口层级实现，
    大版本更新后可能失效，所以做成默认关闭的实验功能；
    失效时窗口只是普通窗口，不影响事项数据。
    """
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        # 64 位下句柄不能被 ctypes 默认的 int 返回值截断
        user32.FindWindowW.restype = wintypes.HWND
        user32.FindWindowExW.restype = wintypes.HWND
        user32.SetParent.restype = wintypes.HWND
        user32.SetParent.argtypes = [wintypes.HWND, wintypes.HWND]
        progman = user32.FindWindowW("Progman", None)
        if not progman:
            return False
        # 通知 Progman 生成 WorkerW 层
        user32.SendMessageTimeoutW(
            progman, 0x052C, 0xD, 0x1, 0x0000, 1000, ctypes.byref(ctypes.c_ulong())
        )
        workerw = _find_workerw(user32)
        if not workerw:
            return False
        user32.SetParent(wintypes.HWND(hwnd), wintypes.HWND(workerw))
        return True
    except Exception:
        return False


def _find_workerw(user32) -> int:
    """枚举顶层窗口，找到带 SHELLDLL_DefView 兄弟窗口的那个 WorkerW。"""
    import ctypes
    from ctypes import wintypes

    found: list[int] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)  # type: ignore[attr-defined]
    def callback(hwnd, _lparam):
        def_view = user32.FindWindowExW(hwnd, None, "SHELLDLL_DefView", None)
        if def_view:
            workerw = user32.FindWindowExW(None, hwnd, "WorkerW", None)
            if workerw:
                found.append(workerw)
        return True

    user32.EnumWindows(callback, 0)
    return found[0] if found else 0


def unembed_from_desktop(hwnd: int) -> bool:
    if not IS_WINDOWS or not hwnd:
        return False
    try:
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32  # type: ignore[attr-defined]
        user32.SetParent(wintypes.HWND(hwnd), None)
        return True
    except Exception:
        return False
