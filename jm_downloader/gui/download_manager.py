"""下载任务管理：负责启动 / 取消下载，并把进度广播给各个页面。"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import QObject, Signal

from jm_downloader.core import jm, library
from jm_downloader.gui.workers import Task


class _Running:
    def __init__(self, task: Task, control, name: str):
        self.task = task
        self.control = control
        self.name = name


class DownloadManager(QObject):
    started = Signal(str, str)        # album_id, 显示名
    progress = Signal(str, object)    # album_id, DownloadProgress
    finished = Signal(str, object)    # album_id, library.Album
    failed = Signal(str, str)         # album_id, 错误文字

    def __init__(self, parent: QObject | None = None):
        super().__init__(parent)
        self._running: dict[str, _Running] = {}

    # ---- 查询 ----
    def is_active(self, album_id: str) -> bool:
        return album_id in self._running

    def active_ids(self) -> list[str]:
        return list(self._running.keys())

    def active_name(self, album_id: str) -> str | None:
        run = self._running.get(album_id)
        return run.name if run else None

    # ---- 操作 ----
    def start(self, album_id: str, display_name: str | None = None) -> None:
        album_id = str(album_id)
        if album_id in self._running:
            return

        control = jm.DownloadControl()

        def work(report: Callable[[object], None]) -> library.Album:
            return jm.download_album(
                album_id,
                on_progress=lambda p: report(p),
                control=control,
            )

        task = Task(work, parent=self)
        run = _Running(task, control, display_name or f"JM{album_id}")
        self._running[album_id] = run

        task.progress.connect(lambda p, aid=album_id: self.progress.emit(aid, p))
        task.succeeded.connect(lambda album, aid=album_id: self._on_done(aid, album))
        task.failed.connect(lambda msg, aid=album_id: self._on_failed(aid, msg))
        self.started.emit(album_id, run.name)
        task.start()

    def cancel(self, album_id: str) -> None:
        run = self._running.get(album_id)
        if run is not None:
            run.control.cancel("用户取消下载")

    # ---- 内部 ----
    def _on_done(self, album_id: str, album: library.Album) -> None:
        self._running.pop(album_id, None)
        self.finished.emit(album_id, album)

    def _on_failed(self, album_id: str, message: str) -> None:
        self._running.pop(album_id, None)
        self.failed.emit(album_id, message)
