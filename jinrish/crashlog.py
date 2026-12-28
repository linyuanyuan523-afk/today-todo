"""崩溃/异常日志：出问题时把原因写进数据文件夹，方便排查。

- faulthandler：原生崩溃（访问违例等）时把 Python 堆栈写进日志；
- sys.excepthook / threading.excepthook：未捕获异常写日志；
- log_exception()：业务代码捕获到异常时主动记一笔。

日志文件：<数据文件夹>/crash.log（Windows: %APPDATA%/JinrishTodo/crash.log）。
任何一步失败都静默，绝不因为记日志把程序弄崩。
"""
from __future__ import annotations

import faulthandler
import sys
import threading
import traceback
from datetime import datetime
from pathlib import Path

_log_path: Path | None = None
_fault_file = None  # faulthandler 需要文件对象一直活着


def crash_log_path() -> Path | None:
    return _log_path


def _append(text: str) -> None:
    if _log_path is None:
        return
    try:
        with open(_log_path, "a", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass


def log_exception(context: str, exc: BaseException | None = None) -> None:
    """把一次异常记进 crash.log（带时间与上下文）。"""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    if exc is not None:
        detail = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    else:
        detail = traceback.format_exc()
    _append(f"\n[{stamp}] {context}\n{detail}")


def setup_crash_logging(data_dir) -> Path | None:
    """在程序启动时调用一次。返回日志路径（失败返回 None）。"""
    global _log_path, _fault_file
    try:
        folder = Path(data_dir)
        folder.mkdir(parents=True, exist_ok=True)
        _log_path = folder / "crash.log"
        # faulthandler 直接写文件：原生崩溃时也能留下堆栈
        _fault_file = open(_log_path, "a", encoding="utf-8")
        faulthandler.enable(file=_fault_file, all_threads=True)
    except Exception:
        _log_path = None
        return None

    prev_hook = sys.excepthook

    def _hook(exc_type, exc, tb):
        _append(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] 未捕获异常\n"
                + "".join(traceback.format_exception(exc_type, exc, tb)))
        try:
            prev_hook(exc_type, exc, tb)
        except Exception:
            pass

    sys.excepthook = _hook

    def _thread_hook(args):
        _append(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] 线程未捕获异常"
                f"（{args.thread.name if args.thread else '?'}）\n"
                + "".join(traceback.format_exception(
                    args.exc_type, args.exc_value, args.exc_traceback)))

    threading.excepthook = _thread_hook
    return _log_path
