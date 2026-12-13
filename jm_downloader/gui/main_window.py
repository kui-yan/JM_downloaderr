"""主窗口：左侧导航（仓库 / 搜索 / 设置）+ 右侧页面栈。"""

from __future__ import annotations

import logging
import time

from PySide6.QtCore import QByteArray, Qt
from PySide6.QtGui import QCloseEvent, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QHBoxLayout, QMainWindow, QPushButton, QStackedWidget,
                               QVBoxLayout, QWidget)

from jm_downloader.core import library, search_cache
from jm_downloader.core.settings import AppSettings, get_download_dir, load_settings, save_settings
from jm_downloader.gui import icons
from jm_downloader.gui.download_manager import DownloadManager
from jm_downloader.gui.pages.detail_page import DetailPage
from jm_downloader.gui.pages.library_page import LibraryPage
from jm_downloader.gui.pages.reader_page import ReaderPage
from jm_downloader.gui.pages.search_page import SearchPage
from jm_downloader.gui.pages.settings_page import SettingsPage
from jm_downloader.gui.widgets.toast import Toast

log = logging.getLogger("window")

SECTIONS = ("library", "search", "settings")


class MainWindow(QMainWindow):
    def __init__(self, settings: AppSettings | None = None):
        super().__init__()
        self.setWindowTitle("JM Downloader")
        self.setWindowIcon(icons.app_icon())
        self.setMinimumSize(980, 640)
        self.resize(1280, 820)
        self.settings = settings or load_settings()
        self._restore_geometry()

        self.downloads = DownloadManager(self)
        self._section = "library"
        self._stack_names: list[str] = ["library"]

        # ---- 左侧导航 ----
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(92)
        nav = QVBoxLayout(sidebar)
        nav.setContentsMargins(10, 18, 10, 18)
        nav.setSpacing(8)
        self.nav_buttons: dict[str, QPushButton] = {}
        for key, icon_fn, text in (
            ("library", icons.home_icon, "仓库"),
            ("search", icons.search_icon, "搜索"),
            ("settings", icons.settings_icon, "设置"),
        ):
            btn = QPushButton(icon_fn(), f"\n{text}")
            btn.setObjectName("Nav")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setIconSize(btn.iconSize() * 1.3)
            btn.setMinimumHeight(68)
            btn.clicked.connect(lambda _=False, k=key: self.show_section(k))
            nav.addWidget(btn)
            self.nav_buttons[key] = btn
        nav.addStretch(1)

        # ---- 页面 ----
        self.library_page = LibraryPage(self.downloads)
        self.search_page = SearchPage(self.downloads, self.settings)
        self.settings_page = SettingsPage(self.settings)
        self.detail_page = DetailPage()
        self.reader_page = ReaderPage()

        self.stack = QStackedWidget()
        for page in (self.library_page, self.search_page, self.settings_page,
                     self.detail_page, self.reader_page):
            self.stack.addWidget(page)

        central = QWidget()
        root = QHBoxLayout()
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        root.addWidget(sidebar)
        root.addWidget(self.stack, 1)
        central.setLayout(root)
        self.setCentralWidget(central)

        self.toast = Toast(self)

        # ---- 信号连接 ----
        self.library_page.open_album.connect(self.open_library_album)
        self.library_page.read_album.connect(self.open_reader)
        self.library_page.remove_album.connect(self.remove_from_library)
        self.library_page.go_search.connect(lambda: self.show_section("search"))
        self.library_page.rebuild_requested.connect(self.rebuild_library_from_disk)
        self.search_page.open_entry.connect(self.open_search_entry)
        self.search_page.download_requested.connect(self.downloads.start)
        self.search_page.toast.connect(self.toast.show_message)
        self.settings_page.toast.connect(self.toast.show_message)
        self.settings_page.location_changed.connect(self.on_location_changed)
        self.settings_page.cache_cleared.connect(self.search_page.refresh_cards)
        self.settings_page.library_changed.connect(self.library_page.refresh)
        self.detail_page.back_requested.connect(self.go_back)
        self.detail_page.read_requested.connect(self.open_reader)
        self.detail_page.download_requested.connect(self.downloads.start)
        self.detail_page.remove_requested.connect(self.remove_from_library)
        self.detail_page.cancel_download_requested.connect(self.downloads.cancel)
        self.reader_page.back_requested.connect(self.go_back)
        self.downloads.progress.connect(self.detail_page.set_progress)
        self.downloads.finished.connect(self._on_download_finished)
        self.downloads.failed.connect(self._on_download_failed)

        QShortcut(QKeySequence("Esc"), self, activated=self.go_back)
        self.show_section("library")

    # ---------------- 几何 ----------------
    def _restore_geometry(self) -> None:
        geo = self.settings.window_geometry
        if geo:
            try:
                self.restoreGeometry(QByteArray.fromBase64(geo.encode("ascii")))
            except Exception:
                pass
        if self.settings.window_maximized:
            self.showMaximized()

    def _save_geometry(self) -> None:
        self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode("ascii")
        self.settings.window_maximized = self.isMaximized()
        save_settings(self.settings)

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        self.reader_page.shutdown()
        for album_id in self.downloads.active_ids():
            self.downloads.cancel(album_id)
        # 等待下载线程退出（最多 5 秒），避免 QThread 在运行中被销毁
        app = QApplication.instance()
        deadline = 5.0
        while deadline > 0 and self.downloads.active_ids():
            app.processEvents()
            time.sleep(0.05)
            deadline -= 0.05
        self._save_geometry()
        super().closeEvent(event)

    # ---------------- 导航 ----------------
    def show_section(self, key: str) -> None:
        if key not in SECTIONS:
            return
        if self._stack_names[-1] == "reader":
            self.reader_page.shutdown()
        self._section = key
        self._stack_names = [key]
        if key == "library":
            self.library_page.refresh()
        elif key == "settings":
            self.settings_page.refresh()
        self.stack.setCurrentWidget({"library": self.library_page, "search": self.search_page,
                                     "settings": self.settings_page}[key])
        self._update_nav()

    def _update_nav(self) -> None:
        for k, btn in self.nav_buttons.items():
            btn.setChecked(k == self._section)

    def _push(self, name: str, widget: QWidget) -> None:
        self._stack_names.append(name)
        self.stack.setCurrentWidget(widget)

    def go_back(self) -> None:
        if len(self._stack_names) <= 1:
            return
        leaving = self._stack_names.pop()
        if leaving == "reader":
            self.reader_page.shutdown()
        name = self._stack_names[-1]
        if name == "library":
            self.library_page.refresh()
        self.stack.setCurrentWidget({"library": self.library_page, "search": self.search_page,
                                     "settings": self.settings_page, "detail": self.detail_page}[name])
        self._update_nav()

    # ---------------- 页面跳转 ----------------
    def open_library_album(self, album: library.Album) -> None:
        self.detail_page.show_library(album, get_download_dir())
        self._push("detail", self.detail_page)

    def open_search_entry(self, entry: search_cache.SearchEntry, in_lib: library.Album | None) -> None:
        self.detail_page.show_search(entry, in_lib)
        self._push("detail", self.detail_page)

    def open_reader(self, album: library.Album) -> None:
        self.reader_page.open_album(album, get_download_dir())
        self._push("reader", self.reader_page)

    def remove_from_library(self, album_id: str) -> None:
        library.remove_album(album_id)
        self.library_page.refresh()
        self.search_page.refresh_cards()
        if self._stack_names[-1] == "detail" and self.detail_page._album_id == album_id:
            self.go_back()
        self.toast.show_message(f"JM{album_id} 已移出仓库（文件保留）", "info")

    def on_location_changed(self) -> None:
        self.library_page.refresh()

    def rebuild_library_from_disk(self) -> None:
        """扫描下载目录，把磁盘上的本子重新登记进仓库（在后台线程执行，界面不卡顿）。"""
        self.settings_page.rebuild_library()

    # ---------------- 下载回调 ----------------
    def _on_download_finished(self, album_id: str, album: library.Album) -> None:
        self.detail_page.set_idle(album_id)
        if self._stack_names[-1] == "detail" and self.detail_page._album_id == album_id:
            entry = self.search_page._entries.get(album_id) or search_cache.SearchEntry(
                album_id=album_id, name=album.name, title=album.title)
            self.detail_page.show_search(entry, album)
        self.library_page.refresh()

    def _on_download_failed(self, album_id: str, message: str) -> None:
        self.detail_page.set_idle(album_id)
        self.toast.show_message(f"JM{album_id} 下载失败：{message}", "error")
