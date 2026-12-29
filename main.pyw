"""桌面便签入口。双击运行（.pyw 不弹控制台窗口），也是打包 exe 的入口。

启动崩溃时把堆栈写进数据目录的 crash.log 并弹窗提示，
避免 pythonw 下「双击了没反应、也不知道为什么」。
"""

import os
import sys
import traceback
from pathlib import Path

# 源码运行时把 src 加进导入路径；打包成 exe 后不需要
_src = Path(__file__).resolve().parent / "src"
if _src.is_dir():
    sys.path.insert(0, str(_src))


def _report_crash() -> None:
    detail = traceback.format_exc()
    appdata = os.environ.get("APPDATA")
    log_dir = Path(appdata) / "DeskSticky" if appdata else Path(__file__).resolve().parent
    log_path = log_dir / "crash.log"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
        log_path.write_text(detail, encoding="utf-8")
    except OSError:
        pass
    if sys.platform.startswith("win"):
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None,
                f"桌面便签启动失败，错误日志已保存到：\n{log_path}\n\n{detail[-500:]}",
                "桌面便签",
                0x10,  # MB_ICONERROR
            )
        except Exception:
            pass
    else:
        print(detail, file=sys.stderr)


if __name__ == "__main__":
    try:
        from desksticky.ui.main_window import run

        raise SystemExit(run())
    except SystemExit:
        raise
    except BaseException:
        _report_crash()
        raise SystemExit(1)
