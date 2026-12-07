"""搜索页：按车牌号查询本子（名字 + 第一页封面），结果可进入详情页下载。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget

from jm_downloader.core import jm, library, search_cache
from jm_downloader.core.settings import AppSettings
from jm_downloader.gui.download_manager import DownloadManager
from jm_downloader.gui.widgets.cover_grid import CoverGrid, CoverItem
from jm_downloader.gui.widgets.flow_layout import FlowLayout
from jm_downloader.gui.workers import friendly_error


class SearchWorker(QThread):
    """依次解析多个车牌号；每解析出一个就立刻通知界面。"""

    resolved = Signal(object)   # search_cache.SearchEntry
    failed = Signal(str, str)   # album_id, 错误文字
    finished_all = Signal()

    def __init__(self, ids: list[str], parent=None):
        super().__init__(parent)
        self._ids = ids

    def run(self) -> None:
        for album_id in self._ids:
            try:
                self.resolved.emit(jm.search_album(album_id))
            except Exception as e:
                self.failed.emit(album_id, friendly_error(e))
        self.finished_all.emit()


class SearchPage(QWidget):
    open_entry = Signal(object, object)   # SearchEntry, library.Album | None
    download_requested = Signal(str)
    toast = Signal(str, str)

    def __init__(self, downloads: DownloadManager, settings: AppSettings, parent=None):
        super().__init__(parent)
        self.setObjectName("PageRoot")
        self.downloads = downloads
        self.settings = settings
        self._entries: dict[str, search_cache.SearchEntry] = {}
        self._errors: dict[str, str] = {}
        self._progress: dict[str, int] = {}
        self._tasks: list[QThread] = []
        self._searching = False

        # ---- 搜索框 ----
        self.input = QLineEdit()
        self.input.setObjectName("SearchBox")
        self.input.setPlaceholderText("输入车牌号，例如 JM1493634；多个车牌号用空格分隔")
        self.input.setClearButtonEnabled(True)
        self.input.returnPressed.connect(self.search)
        self.search_btn = QPushButton("搜索")
        self.search_btn.setObjectName("Primary")
        self.search_btn.setCursor(Qt.PointingHandCursor)
        self.search_btn.clicked.connect(self.search)
        search_row = QHBoxLayout()
        search_row.setSpacing(12)
        search_row.addWidget(self.input, 1)
        search_row.addWidget(self.search_btn)

        # ---- 搜索记录（可展开） ----
        self.history_toggle = QPushButton()
        self.history_toggle.setObjectName("Ghost")
        self.history_toggle.setCursor(Qt.PointingHandCursor)
        self.history_toggle.clicked.connect(self._toggle_history)
        self.history_panel = QWidget()
        self.history_flow = FlowLayout(self.history_panel, h_spacing=8, v_spacing=8)
        self.history_panel.hide()
        self.clear_history_btn = QPushButton("清空记录")
        self.clear_history_btn.setObjectName("Ghost")
        self.clear_history_btn.setCursor(Qt.PointingHandCursor)
        self.clear_history_btn.clicked.connect(self._clear_history)
        history_row = QHBoxLayout()
        history_row.setSpacing(10)
        history_row.addWidget(self.history_toggle)
        history_row.addStretch(1)
        history_row.addWidget(self.clear_history_btn)

        self.status = QLabel("")
        self.status.setObjectName("Muted")
        self.status.hide()

        # ---- 结果 ----
        self.results_title = QLabel("搜索结果")
        self.results_title.setObjectName("SectionTitle")
        self.results_title.hide()
        self.grid = CoverGrid()
        self.grid.item_activated.connect(self._on_open)

        self.hint = QLabel("输入车牌号后回车即可查询。第一次查询会联网获取本子名和第一页封面并缓存，之后不再联网。")
        self.hint.setObjectName("Faint")
        self.hint.setWordWrap(True)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 20, 0)
        layout.setSpacing(10)
        layout.addLayout(search_row)
        layout.addLayout(history_row)
        layout.addWidget(self.history_panel)
        layout.addWidget(self.status)
        layout.addWidget(self.results_title)
        layout.addWidget(self.grid, 1)
        layout.addWidget(self.hint)

        self._render_history()
        self._set_history_expanded(settings.history_expanded)

        downloads.started.connect(self._on_dl_started)
        downloads.progress.connect(self._on_dl_progress)
        downloads.finished.connect(self._on_dl_finished)
        downloads.failed.connect(self._on_dl_failed)

    # ---------------- 搜索记录 ----------------
    def _set_history_expanded(self, expanded: bool) -> None:
        self.settings.history_expanded = expanded
        self.history_panel.setVisible(expanded)
        n = len(self.settings.search_history)
        arrow = "▾" if expanded else "▸"
        self.history_toggle.setText(f"{arrow} 搜索记录 ({n})")
        self.clear_history_btn.setVisible(expanded and n > 0)

    def _toggle_history(self) -> None:
        self._set_history_expanded(not self.settings.history_expanded)

    def _render_history(self) -> None:
        while self.history_flow.count():
            item = self.history_flow.takeAt(0)
            if item is not None and item.widget() is not None:
                item.widget().deleteLater()
        for album_id in self.settings.search_history:
            chip = QPushButton(f"JM{album_id}")
            chip.setObjectName("Chip")
            chip.setCursor(Qt.PointingHandCursor)
            chip.clicked.connect(lambda _=False, a=album_id: self._search_ids([a]))
            self.history_flow.addWidget(chip)
        n = len(self.settings.search_history)
        self.history_toggle.setText(("▾" if self.settings.history_expanded else "▸") + f" 搜索记录 ({n})")
        self.clear_history_btn.setVisible(self.settings.history_expanded and n > 0)

    def _clear_history(self) -> None:
        self.settings.search_history = []
        self._render_history()

    # ---------------- 搜索 ----------------
    def search(self) -> None:
        ids = jm.extract_album_ids(self.input.text())
        if not ids:
            self.status.setText("请输入有效的车牌号，例如 JM1493634")
            self.status.show()
            return
        self._search_ids(ids)

    def _search_ids(self, ids: list[str]) -> None:
        from jm_downloader.core.settings import save_settings

        if self._searching:
            self.toast.emit("正在查询中，请稍候", "info")
            return
        self._searching = True
        self.input.setText("  ".join(f"JM{i}" for i in ids))
        self.status.setText(f"正在查询 {len(ids)} 个车牌号…")
        self.status.show()
        self.search_btn.setEnabled(False)
        self.grid.set_items([])
        self.results_title.show()

        for album_id in ids:
            cached = search_cache.get(album_id)
            in_lib = library.get_album(album_id)
            if cached is not None:
                self._entries[album_id] = cached
                self._add_result(album_id, cached, in_lib)
            elif in_lib is not None:
                self._entries[album_id] = search_cache.SearchEntry(
                    album_id=album_id, name=in_lib.name, title=in_lib.title,
                    chapter_count=in_lib.chapter_count, page_count=in_lib.page_count,
                )
                self._add_result(album_id, self._entries[album_id], in_lib)
        pending = [i for i in ids if i not in self._entries]
        for i in ids:
            self.settings.add_search_history(i)
        save_settings(self.settings)
        self._render_history()

        if not pending:
            self._finish_search()
            return
        worker = SearchWorker(pending, self)
        worker.resolved.connect(self._on_resolved)
        worker.failed.connect(self._on_failed)
        worker.finished_all.connect(self._finish_search)
        self._tasks.append(worker)
        worker.finished.connect(lambda w=worker: self._tasks.remove(w) if w in self._tasks else None)
        worker.start()

    def _on_resolved(self, entry: search_cache.SearchEntry) -> None:
        self._entries[entry.album_id] = entry
        self._add_result(entry.album_id, entry, library.get_album(entry.album_id))

    def _on_failed(self, album_id: str, message: str) -> None:
        self._errors[album_id] = message
        self.status.setText(f"JM{album_id} 查询失败：{message}")

    def _finish_search(self) -> None:
        self._searching = False
        self.search_btn.setEnabled(True)
        failed = [f"JM{a}" for a in self._errors if a not in self._entries]
        if not self._entries:
            msg = "没有查询到任何本子"
            if failed:
                msg += f"（{', '.join(failed)} 失败）"
            self.status.setText(msg)
        elif failed:
            self.status.setText(f"{', '.join(failed)} 查询失败，其余已显示在下方")
        else:
            self.status.hide()
        self.hint.hide()

    # ---------------- 结果网格 ----------------
    def _add_result(self, album_id: str, entry: search_cache.SearchEntry, in_lib: library.Album | None) -> None:
        self.grid.update_item(self._cover_item(album_id, entry, in_lib))

    def _cover_item(self, album_id: str, entry: search_cache.SearchEntry, in_lib: library.Album | None) -> CoverItem:
        cover = None
        badge = ""
        if in_lib is not None:
            cover = in_lib.cover_path
            chapters = f"{in_lib.chapter_count} 章 · " if in_lib.chapter_count > 1 else ""
            badge = f"已在仓库 · {chapters}{in_lib.page_count} 页"
        else:
            if entry.has_cover:
                cover = str(search_cache.cover_file(album_id))
            chapters = f"{entry.chapter_count} 章 · " if entry.chapter_count > 1 else ""
            badge = f"{chapters}{entry.page_count} 页" if entry.page_count else (f"{entry.chapter_count} 章" if entry.chapter_count > 1 else "")
        progress = None
        if self.downloads.is_active(album_id):
            progress = self._progress.get(album_id, 0)
        status_text = "下载中" if progress is not None else None
        if album_id in self._errors and album_id not in self._entries:
            status_text = "查询失败"
        return CoverItem(key=album_id, title=entry.name or entry.title or f"JM{album_id}",
                         cover_path=cover, badge=badge, progress=progress, status_text=status_text)

    def _on_open(self, key: str) -> None:
        entry = self._entries.get(key)
        if entry is None:
            return
        self.open_entry.emit(entry, library.get_album(key))

    # ---------------- 下载状态同步 ----------------
    def refresh_cards(self) -> None:
        """缓存被清除 / 仓库变化后，重新生成所有结果卡片。"""
        for album_id in list(self._entries):
            entry = search_cache.get(album_id) or self._entries[album_id]
            entry.has_cover = search_cache.cover_file(album_id).is_file() or (library.get_album(album_id) is not None)
            self._entries[album_id] = entry
            self._refresh_card(album_id)

    def _on_dl_started(self, album_id: str, name: str) -> None:
        self._progress[album_id] = 0
        self._refresh_card(album_id)

    def _on_dl_progress(self, album_id: str, progress) -> None:
        if not progress.retrying:
            self._progress[album_id] = progress.percent
        self._refresh_card(album_id)

    def _on_dl_finished(self, album_id: str, album: library.Album) -> None:
        self._progress.pop(album_id, None)
        self._refresh_card(album_id)
        self.toast.emit(f"《{album.name}》已加入仓库", "success")

    def _on_dl_failed(self, album_id: str, message: str) -> None:
        self._progress.pop(album_id, None)
        self._refresh_card(album_id)
        self.toast.emit(f"JM{album_id} 下载失败：{message}", "error")

    def _refresh_card(self, album_id: str) -> None:
        entry = self._entries.get(album_id)
        if entry is None:
            return
        self.grid.update_item(self._cover_item(album_id, entry, library.get_album(album_id)))
