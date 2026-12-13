"""详情页：仓库里的本子显示「开始阅读」，搜索页里的本子显示「下载」。"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout,
                               QWidget)

from jm_downloader.core import library, search_cache
from jm_downloader.gui import icons, theme
from jm_downloader.paths import COVERS_DIR


def _load_cover(path: str | None, max_w: int, max_h: int) -> QPixmap | None:
    if not path or not Path(path).is_file():
        return None
    pix = QPixmap(path)
    if pix.isNull():
        return None
    return pix.scaled(max_w, max_h, Qt.KeepAspectRatio, Qt.SmoothTransformation)


class CoverLabel(QLabel):
    """带圆角的封面显示。"""

    def __init__(self, width: int = 280, height: int = 380):
        super().__init__()
        self._size = QSize(width, height)
        self.setFixedSize(width, height)
        self.setAlignment(Qt.AlignCenter)
        self._pix: QPixmap | None = None
        self.setObjectName("CoverLabel")
        self.setStyleSheet(f"QLabel#CoverLabel {{ background: {theme.SURFACE_ACTIVE}; border-radius: 14px; }}")

    def set_cover(self, path: str | None) -> None:
        self._pix = _load_cover(path, self._size.width() - 2, self._size.height() - 2)
        if self._pix is None:
            self.setText("无封面")
            self.setStyleSheet(
                f"QLabel#CoverLabel {{ background: {theme.SURFACE_ACTIVE}; border-radius: 14px; color: {theme.TEXT_FAINT}; font-size: 15px; }}"
            )
        else:
            self.setText("")
        self.update()

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self._pix is not None:
            from PySide6.QtGui import QPainter, QPainterPath, QColor, QPen
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
            rect = self.rect().adjusted(1, 1, -1, -1)
            path = QPainterPath()
            path.addRoundedRect(rect, 14, 14)
            painter.setClipPath(path)
            x = (rect.width() - self._pix.width()) / 2
            y = (rect.height() - self._pix.height()) / 2
            painter.drawPixmap(int(x), int(y), self._pix)
            painter.setClipping(False)
            pen = QPen(QColor(theme.BORDER))
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(rect, 14, 14)
            painter.end()


class DetailPage(QWidget):
    back_requested = Signal()
    read_requested = Signal(object)          # library.Album
    download_requested = Signal(str)         # album_id
    remove_requested = Signal(str)           # album_id（移出仓库，保留文件）
    cancel_download_requested = Signal(str)  # album_id

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("PageRoot")
        self.mode: str | None = None
        self.album: library.Album | None = None
        self.entry: search_cache.SearchEntry | None = None
        self._album_id: str | None = None
        self._downloading = False

        self.back_btn = QPushButton(icons.back_icon(), " 返回")
        self.back_btn.setObjectName("Ghost")
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self.back_requested)

        self.cover = CoverLabel(280, 380)
        self.title = QLabel("")
        self.title.setObjectName("HeroTitle")
        self.title.setWordWrap(True)
        self.title.setTextInteractionFlags(Qt.TextSelectableByMouse)

        self.id_label = QLabel("")
        self.id_label.setObjectName("SectionTitle")
        self.copy_btn = QPushButton(icons.copy_icon(), " 复制车牌号")
        self.copy_btn.setObjectName("Ghost")
        self.copy_btn.setCursor(Qt.PointingHandCursor)
        self.copy_btn.clicked.connect(self._copy_id)

        self.meta_label = QLabel("")
        self.meta_label.setObjectName("Muted")
        self.meta_label.setWordWrap(True)
        self.warning_label = QLabel("")
        self.warning_label.setObjectName("Danger")
        self.warning_label.setWordWrap(True)
        self.warning_label.hide()

        self.primary_btn = QPushButton()
        self.primary_btn.setObjectName("Primary")
        self.primary_btn.setCursor(Qt.PointingHandCursor)
        self.primary_btn.setMinimumWidth(180)
        self.primary_btn.setMinimumHeight(44)
        self.primary_btn.clicked.connect(self._on_primary)

        self.remove_btn = QPushButton("移出仓库")
        self.remove_btn.setObjectName("Ghost")
        self.remove_btn.setCursor(Qt.PointingHandCursor)
        self.remove_btn.clicked.connect(self._on_remove)
        self.cancel_btn = QPushButton("取消下载")
        self.cancel_btn.setObjectName("Ghost")
        self.cancel_btn.setCursor(Qt.PointingHandCursor)
        self.cancel_btn.clicked.connect(lambda: self.cancel_download_requested.emit(self._album_id))
        self.cancel_btn.hide()

        self.progress_label = QLabel("")
        self.progress_label.setObjectName("Muted")
        self.progress_label.hide()

        # ---- 右侧信息区 ----
        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(12)
        id_row = QHBoxLayout()
        id_row.setSpacing(12)
        id_row.addWidget(self.id_label)
        id_row.addWidget(self.copy_btn)
        id_row.addStretch(1)
        actions = QHBoxLayout()
        actions.setSpacing(12)
        actions.addWidget(self.primary_btn)
        actions.addWidget(self.cancel_btn)
        actions.addWidget(self.remove_btn)
        actions.addStretch(1)
        info.addStretch(1)
        info.addWidget(self.title)
        info.addLayout(id_row)
        info.addWidget(self.meta_label)
        info.addWidget(self.warning_label)
        info.addSpacing(6)
        info.addLayout(actions)
        info.addWidget(self.progress_label)
        info.addStretch(2)

        body = QHBoxLayout()
        body.setContentsMargins(0, 0, 0, 0)
        body.setSpacing(36)
        body.addWidget(self.cover, 0, Qt.AlignTop)
        body.addLayout(info, 1)

        root = QVBoxLayout(self)
        root.setContentsMargins(28, 16, 36, 24)
        root.setSpacing(14)
        back_row = QHBoxLayout()
        back_row.setContentsMargins(0, 0, 0, 0)
        back_row.addWidget(self.back_btn)
        back_row.addStretch(1)
        root.addLayout(back_row)
        card = QFrame()
        card.setObjectName("Card")
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(32, 28, 32, 28)
        card_layout.addLayout(body)
        root.addWidget(card, 1)

    # ---------------- 显示 ----------------
    def show_library(self, album: library.Album, base_dir: Path) -> None:
        self.mode = "library"
        self.album = album
        self.entry = None
        self._album_id = album.id
        self._set_downloading(False)
        self.title.setText(album.name)
        self.id_label.setText(album.jm_id)
        # 本地本子（手动放进下载目录、没有车牌号）不需要复制车牌号
        self.copy_btn.setVisible(not album.is_local)
        chapters = f"{album.chapter_count} 章  ·  " if album.chapter_count > 1 else ""
        added = album.added_at.split(" ")[0] if album.added_at else ""
        self.meta_label.setText(f"{chapters}{album.page_count} 页" + (f"  ·  入库于 {added}" if added else ""))
        cover = album.cover_path
        if not cover or not Path(cover).is_file():
            cover = str(COVERS_DIR / f"{album.id}.jpg")
        self.cover.set_cover(cover)
        exists = album.album_dir(base_dir).is_dir()
        self.warning_label.setText("" if exists else "找不到这个本子的文件夹，可能已被移动或删除。可以重新搜索并下载，或把它移出仓库。")
        self.warning_label.setVisible(not exists)
        self.primary_btn.setText("开始阅读")
        self.primary_btn.setIcon(icons.play_icon())
        self.primary_btn.setEnabled(exists)
        self.primary_btn.setVisible(True)
        self.remove_btn.setText("移出仓库")
        self.remove_btn.setVisible(True)
        self.progress_label.hide()

    def show_search(self, entry: search_cache.SearchEntry, in_library: library.Album | None) -> None:
        self.mode = "search"
        self.entry = entry
        self.album = in_library
        self._album_id = entry.album_id
        self._set_downloading(False)
        self.title.setText(entry.name or entry.title or entry.jm_id)
        self.id_label.setText(entry.jm_id)
        self.copy_btn.setVisible(True)
        if in_library is not None:
            chapters = f"{in_library.chapter_count} 章  ·  " if in_library.chapter_count > 1 else ""
            self.meta_label.setText(f"已在仓库中  ·  {chapters}{in_library.page_count} 页")
            cover = in_library.cover_path
            self.remove_btn.setText("移出仓库")
            self.remove_btn.setVisible(True)
            self.primary_btn.setText("重新下载")
            self.primary_btn.setIcon(icons.download_icon())
        else:
            pages = f"{entry.page_count} 页" if entry.page_count else ""
            chapters = f"{entry.chapter_count} 章" if entry.chapter_count > 1 else ""
            meta = "  ·  ".join(x for x in (chapters, pages) if x)
            self.meta_label.setText(meta or "尚未下载")
            cover = str(search_cache.cover_file(entry.album_id)) if entry.has_cover else None
            self.remove_btn.setVisible(False)
            self.primary_btn.setText("下载")
            self.primary_btn.setIcon(icons.download_icon())
        self.warning_label.hide()
        self.cover.set_cover(cover)
        self.primary_btn.setVisible(True)
        self.primary_btn.setEnabled(True)
        self.progress_label.hide()

    # ---------------- 下载状态 ----------------
    def set_progress(self, album_id: str, progress) -> None:
        if album_id != self._album_id or progress is None:
            return
        self._set_downloading(True)
        if progress.retrying:
            self.progress_label.setText(f"第 {progress.attempt} 轮下载中有图片失败，正在自动重试…")
        elif progress.photo_total > 1:
            self.progress_label.setText(
                f"下载中 {progress.percent}%   图片 {progress.done}/{progress.total}   章节 {progress.photo_done}/{progress.photo_total}"
            )
        else:
            self.progress_label.setText(f"下载中 {progress.percent}%   {progress.done}/{progress.total} 页")
        self.primary_btn.setText(f"下载中 {progress.percent}%")

    def set_idle(self, album_id: str) -> None:
        if album_id == self._album_id:
            self._set_downloading(False)
            if self.mode == "search":
                self.primary_btn.setText("下载" if self.album is None else "重新下载")

    def _set_downloading(self, flag: bool) -> None:
        self._downloading = flag
        self.cancel_btn.setVisible(flag)
        self.primary_btn.setEnabled(not flag)
        self.progress_label.setVisible(flag)
        if not flag:
            self.progress_label.setText("")

    # ---------------- 事件 ----------------
    def _on_primary(self) -> None:
        if self._downloading:
            return
        if self.mode == "library" and self.album is not None:
            self.read_requested.emit(self.album)
        elif self._album_id:
            self.download_requested.emit(self._album_id)

    def _on_remove(self) -> None:
        if self._album_id:
            self.remove_requested.emit(self._album_id)

    def _copy_id(self) -> None:
        clipboard = QApplication.clipboard()
        if clipboard is not None and self._album_id:
            clipboard.setText(f"JM{self._album_id}")
            self.copy_btn.setText(" 已复制")
