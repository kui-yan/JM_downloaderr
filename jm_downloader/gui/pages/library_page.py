"""仓库页（首页）：以封面网格展示所有已下载的本子。"""

from __future__ import annotations

from PySide6.QtCore import Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QVBoxLayout, QWidget)

from jm_downloader.core import library
from jm_downloader.core.settings import get_download_dir
from jm_downloader.gui import icons, theme
from jm_downloader.gui.download_manager import DownloadManager
from jm_downloader.gui.widgets.cover_grid import CoverGrid, CoverItem


class DownloadStrip(QWidget):
    """顶部提示条：显示正在进行的下载任务。"""

    cancel_requested = Signal(str)

    def __init__(self, manager: DownloadManager, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.manager = manager
        self.layout_ = QHBoxLayout(self)
        self.layout_.setContentsMargins(16, 8, 12, 8)
        self.layout_.setSpacing(10)
        self.title = QLabel("")
        self.title.setObjectName("Muted")
        self.layout_.addWidget(self.title)
        self.layout_.addStretch(1)
        self._chips: dict[str, QLabel] = {}
        self._buttons: dict[str, QPushButton] = {}
        self._percent: dict[str, int] = {}
        self.hide()
        manager.started.connect(lambda *_: self.refresh())
        manager.progress.connect(self._on_progress)
        manager.finished.connect(lambda *_: self.refresh())
        manager.failed.connect(lambda *_: self.refresh())
        self.refresh()

    def _on_progress(self, album_id: str, progress) -> None:
        if not progress.retrying:
            self._percent[album_id] = progress.percent
        self.refresh()

    def refresh(self) -> None:
        ids = self.manager.active_ids()
        self.setVisible(bool(ids))
        if not ids:
            for w in list(self._chips.values()) + list(self._buttons.values()):
                self.layout_.removeWidget(w)
                w.deleteLater()
            self._chips.clear()
            self._buttons.clear()
            return
        self.title.setText(f"正在下载 {len(ids)} 本")
        for aid in ids:
            chip = self._chips.get(aid)
            if chip is None:
                chip = QLabel()
                chip.setObjectName("Muted")
                self.layout_.addWidget(chip)
                self._chips[aid] = chip
                btn = QPushButton("取消")
                btn.setObjectName("Ghost")
                btn.setCursor(Qt.PointingHandCursor)
                btn.clicked.connect(lambda _=False, a=aid: self.cancel_requested.emit(a))
                self.layout_.addWidget(btn)
                self._buttons[aid] = btn
            name = self.manager.active_name(aid) or f"JM{aid}"
            chip.setText(f"{name}  {self._percent.get(aid, 0)}%")
        for aid in list(self._chips):
            if aid not in ids:
                w = self._chips.pop(aid)
                self.layout_.removeWidget(w)
                w.deleteLater()
                b = self._buttons.pop(aid, None)
                if b is not None:
                    self.layout_.removeWidget(b)
                    b.deleteLater()
                self._percent.pop(aid, None)


class LibraryPage(QWidget):
    open_album = Signal(object)            # library.Album
    read_album = Signal(object)            # library.Album（双击直接阅读）
    remove_album = Signal(str)              # album_id
    go_search = Signal()
    rebuild_requested = Signal()

    def __init__(self, downloads: DownloadManager, parent=None):
        super().__init__(parent)
        self.setObjectName("PageRoot")
        self.downloads = downloads
        self._albums: list[library.Album] = []
        self._base_dir = get_download_dir()

        # ---- 标题栏 ----
        self.title = QLabel("仓库")
        self.title.setObjectName("PageTitle")
        self.count_label = QLabel("")
        self.count_label.setObjectName("Muted")
        self.filter_box = QLineEdit()
        self.filter_box.setPlaceholderText("在仓库中筛选名字 / 车牌号")
        self.filter_box.setClearButtonEnabled(True)
        self.filter_box.setFixedWidth(280)
        self.filter_box.textChanged.connect(self._apply_filter)
        head = QHBoxLayout()
        head.setSpacing(14)
        head.addWidget(self.title)
        head.addWidget(self.count_label)
        head.addStretch(1)
        head.addWidget(self.filter_box)

        # ---- 下载提示条 ----
        self.strip = DownloadStrip(downloads, self)
        self.strip.cancel_requested.connect(downloads.cancel)

        # ---- 空状态 ----
        self.empty = QWidget()
        empty_layout = QVBoxLayout(self.empty)
        empty_layout.setContentsMargins(0, 80, 0, 0)
        empty_layout.setSpacing(14)
        icon_label = QLabel()
        icon_label.setPixmap(icons.folder_icon(theme.TEXT_FAINT).pixmap(72, 72))
        icon_label.setAlignment(Qt.AlignCenter)
        empty_title = QLabel("仓库还是空的")
        empty_title.setObjectName("SectionTitle")
        empty_title.setAlignment(Qt.AlignCenter)
        empty_hint = QLabel("去搜索页输入车牌号，下载第一本吧")
        empty_hint.setObjectName("Muted")
        empty_hint.setAlignment(Qt.AlignCenter)
        go_btn = QPushButton("去搜索")
        go_btn.setObjectName("Primary")
        go_btn.setCursor(Qt.PointingHandCursor)
        go_btn.clicked.connect(self.go_search)
        rebuild_btn = QPushButton("从下载目录恢复")
        rebuild_btn.setCursor(Qt.PointingHandCursor)
        rebuild_btn.clicked.connect(self.rebuild_requested)
        empty_layout.addWidget(icon_label)
        empty_layout.addWidget(empty_title)
        empty_layout.addWidget(empty_hint)
        empty_layout.addWidget(go_btn, 0, Qt.AlignHCenter)
        empty_layout.addWidget(rebuild_btn, 0, Qt.AlignHCenter)
        empty_layout.addStretch(1)

        # ---- 网格 ----
        self.grid = CoverGrid()
        self.grid.item_activated.connect(self._on_open)
        self.grid.context_requested.connect(self._on_context_menu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(28, 20, 20, 0)
        layout.setSpacing(12)
        layout.addLayout(head)
        layout.addWidget(self.strip)
        layout.addWidget(self.grid, 1)
        layout.addWidget(self.empty, 1)
        self.empty.hide()

        downloads.finished.connect(lambda *_: self.refresh())
        downloads.started.connect(lambda *_: self.refresh())
        downloads.failed.connect(lambda *_: self.refresh())

    # ---------------- 数据 ----------------
    def refresh(self) -> None:
        self._base_dir = get_download_dir()
        self._albums = library.list_albums()
        self._apply_filter()

    def _apply_filter(self) -> None:
        needle = self.filter_box.text().strip().lower()
        items = []
        for album in self._albums:
            if needle and needle not in album.name.lower() and needle not in album.title.lower() \
                    and needle not in album.id and needle not in album.jm_id.lower():
                continue
            items.append(self._cover_item(album))
        self.grid.set_items(items)
        self.count_label.setText(f"{len(self._albums)} 本" if not needle else f"{len(items)} / {len(self._albums)} 本")
        has_any = bool(self._albums)
        self.grid.setVisible(has_any)
        self.empty.setVisible(not has_any)

    def _cover_item(self, album: library.Album) -> CoverItem:
        chapters = f"{album.chapter_count} 章 · " if album.chapter_count > 1 else ""
        missing = not album.album_dir(self._base_dir).is_dir()
        return CoverItem(
            key=album.id,
            title=album.name,
            cover_path=album.cover_path,
            badge="文件夹缺失" if missing else f"{chapters}{album.page_count} 页",
            warning=missing,
        )

    # ---------------- 事件 ----------------
    def _on_open(self, key: str) -> None:
        album = library.get_album(key)
        if album is not None:
            self.open_album.emit(album)

    def _on_context_menu(self, key: str, global_pos) -> None:
        album = library.get_album(key)
        if album is None:
            return
        menu = QMenu(self)
        act_open = menu.addAction("打开所在文件夹")
        act_read = menu.addAction("开始阅读")
        menu.addSeparator()
        act_remove = menu.addAction("移出仓库（保留已下载的文件）")
        chosen = menu.exec(global_pos)
        if chosen is act_open:
            folder = album.album_dir(self._base_dir)
            if folder.is_dir():
                QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
        elif chosen is act_read:
            self.read_album.emit(album)
        elif chosen is act_remove:
            self.remove_album.emit(album.id)
