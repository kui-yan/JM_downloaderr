"""后台任务封装：在工作线程里执行函数，通过信号把结果 / 进度 / 错误送回主线程。"""

from __future__ import annotations

import logging
import traceback
from typing import Any, Callable

from PySide6.QtCore import QThread, Signal

log = logging.getLogger("worker")


class Task(QThread):
    """
    用法::

        task = Task(lambda report: do_work(report))
        task.succeeded.connect(...)
        task.failed.connect(...)
        task.start()

    ``report`` 是线程安全的进度发射器：在工作线程里调用 report(x)，
    主线程里 ``progress`` 信号就会收到 x。
    ``report`` 也可以传给在工作线程内部再开的多线程回调（例如 jmcomic 的图片下载线程）。
    """

    succeeded = Signal(object)
    failed = Signal(str)
    progress = Signal(object)

    def __init__(self, fn: Callable[[Callable[[Any], None]], Any], parent=None):
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:  # 在工作线程里执行
        try:
            result = self._fn(self.progress.emit)
        except Exception as e:
            log.error("后台任务失败:\n%s", traceback.format_exc())
            self.failed.emit(str(e) or type(e).__name__)
            return
        self.succeeded.emit(result)


def friendly_error(e: BaseException) -> str:
    """把常见异常转成适合展示的文字。"""
    text = str(e).strip()
    if not text:
        return type(e).__name__
    first = text.splitlines()[0]
    return first[:200]
