"""封面网格控件：仓库页与搜索页共用。

每个单元 = 封面（本子第一页）+ 下方的名字，可附加角标文字与下载进度。
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontMetrics, QGuiApplication, QPainter,
                            QPainterPath, QPixmap)
from PySide6.QtWidgets import (QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate,
                               QWidget)

from jm_downloader.gui import theme

COVER_W = 176
COVER_H = 244
TITLE_H = 46
CELL_W = COVER_W + 24
CELL_H = COVER_H + TITLE_H + 22
ROLE_ITEM = Qt.UserRole + 1


@dataclass
class CoverItem:
    key: str
    title: str
    cover_path: str | None = None
    badge: str | None = None            # 名字下方的小字，例如 "16 章 · 1304 页"
    progress: int | None = None         # 0~100，不为 None 时显示下载进度
    status_text: str | None = None       # 进度上的文字，例如 "下载中 45%"
    warning: bool = False                # 文件缺失等提示


class _CoverCache:
    """按路径缓存缩放好的封面位图，避免每次重绘都重新解码。"""

    def __init__(self, limit: int = 400):
        self._data: dict[tuple, QPixmap] = {}
        self._limit = limit

    def get(self, path: str | None) -> QPixmap | None:
        if not path or not Path(path).is_file():
            return None
        try:
            mtime = Path(path).stat().st_mtime_ns
        except OSError:
            return None
        dpr = QGuiApplication.primaryScreen().devicePixelRatio() if QGuiApplication.primaryScreen() else 1.0
        key = (path, mtime, round(dpr, 2))
        pix = self._data.get(key)
        if pix is None:
            source = QPixmap(path)
            if source.isNull():
                return None
            target = QSize(int(COVER_W * dpr), int(COVER_H * dpr))
            pix = source.scaled(target, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            if len(self._data) >= self._limit:
                self._data.clear()
            self._data[key] = pix
        return pix


class CoverDelegate(QStyledItemDelegate):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cache = _CoverCache()

    def sizeHint(self, option, index) -> QSize:
        return QSize(CELL_W, CELL_H)

    def paint(self, painter: QPainter, option, index) -> None:
        data: CoverItem = index.data(ROLE_ITEM)
        if data is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = option.rect
        cover = QRectF(rect.left() + (rect.width() - COVER_W) / 2, rect.top() + 6, COVER_W, COVER_H)
        hovered = bool(option.state & QStyle.State_MouseOver)
        selected = bool(option.state & QStyle.State_Selected)

        # ---- 封面底板 ----
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(theme.SURFACE_ACTIVE))
        painter.drawRoundedRect(cover, 12, 12)

        pix = self.cache.get(data.cover_path)
        path = QPainterPath()
        path.addRoundedRect(cover, 12, 12)
        painter.setClipPath(path)
        if pix is not None:
            dpr = pix.devicePixelRatio()
            pw, ph = pix.width() / dpr, pix.height() / dpr
            target = QRectF(cover.left() + (COVER_W - pw) / 2, cover.top() + (COVER_H - ph) / 2, pw, ph)
            painter.drawPixmap(target, pix, QRectF(0, 0, pix.width(), pix.height()))
        else:
            painter.setPen(QColor(theme.TEXT_FAINT))
            painter.drawText(cover, Qt.AlignCenter, "无封面")

        # ---- 下载进度遮罩 ----
        if data.progress is not None:
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(0, 0, 0, 130))
            painter.drawRect(cover)
            font = QFont(painter.font())
            font.setPixelSize(26)
            font.setBold(True)
            painter.setFont(font)
            painter.setPen(QColor("white"))
            painter.drawText(cover.adjusted(0, -14, 0, -14), Qt.AlignCenter, f"{data.progress}%")
            bar = QRectF(cover.left() + 16, cover.bottom() - 18, COVER_W - 32, 6)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255, 255, 255, 60))
            painter.drawRoundedRect(bar, 3, 3)
            painter.setBrush(QColor(theme.ACCENT))
            painter.drawRoundedRect(QRectF(bar.left(), bar.top(), bar.width() * data.progress / 100, bar.height()), 3, 3)

        painter.setClipping(False)

        # ---- 边框 ----
        border_color = QColor(theme.ACCENT) if selected else (QColor("#4a505b") if hovered else QColor(theme.BORDER))
        pen = painter.pen()
        pen.setColor(border_color)
        pen.setWidthF(2.0 if (selected or hovered) else 1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawRoundedRect(cover.adjusted(0.5, 0.5, -0.5, -0.5), 12, 12)

        # ---- 名字（最多两行）与角标 ----
        text_rect = QRectF(rect.left() + 8, cover.bottom() + 8, rect.width() - 16, TITLE_H)
        font = QFont(painter.font())
        font.setPixelSize(14)
        painter.setFont(font)
        painter.setPen(QColor(theme.TEXT))
        self._draw_wrapped(painter, data.title or data.key, text_rect, 2)

        if data.badge or data.status_text:
            font.setPixelSize(12)
            painter.setFont(font)
            painter.setPen(QColor(theme.ACCENT_HOVER if data.progress is not None else theme.TEXT_MUTED))
            badge = data.status_text or data.badge or ""
            badge_rect = QRectF(text_rect.left(), text_rect.bottom() - 2, text_rect.width(), 18)
            if data.warning:
                painter.setPen(QColor(theme.DANGER))
            painter.drawText(badge_rect, Qt.AlignHCenter | Qt.AlignTop,
                             QFontMetrics(font).elidedText(badge, Qt.ElideRight, int(badge_rect.width())))
        painter.restore()

    @staticmethod
    def _draw_wrapped(painter: QPainter, text: str, rect: QRectF, max_lines: int) -> None:
        fm = QFontMetrics(painter.font())
        words = text.split(" ")
        lines: list[str] = []
        current = ""
        # 中文没有空格：按字符也能折行，所以逐字/逐词混合处理
        tokens: list[str] = []
        for word in words:
            if fm.horizontalAdvance(word) <= rect.width():
                tokens.append(word)
            else:
                tokens.extend(list(word))
        for i, token in enumerate(tokens):
            sep = " " if (i > 0 and not tokens[i - 1].endswith(" ") and token not in ("", " ")) else ""
            candidate = current + sep + token
            if current and fm.horizontalAdvance(candidate) > rect.width():
                lines.append(current.rstrip())
                current = token
            else:
                current = candidate
        if current:
            lines.append(current.rstrip())
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            last = lines[-1]
            lines[-1] = fm.elidedText(last, Qt.ElideRight, int(rect.width()))
        line_h = fm.height()
        y = rect.top() + fm.ascent()
        for line in lines:
            painter.drawText(QPointF(rect.left(), y), line)
            y += line_h


class CoverGrid(QListWidget):
    """封面网格。"""

    item_activated = Signal(str)                       # key
    context_requested = Signal(str, object)           # key, 全局坐标

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setViewMode(QListWidget.IconMode)
        self.setResizeMode(QListWidget.Adjust)
        self.setMovement(QListWidget.Static)
        self.setWrapping(True)
        self.setWordWrap(False)
        self.setUniformItemSizes(True)
        self.setSpacing(4)
        self.setSelectionMode(QListWidget.SingleSelection)
        self.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setFrameShape(QListWidget.NoFrame)
        self.setViewportMargins(8, 4, 8, 16)
        self.setMouseTracking(True)
        self.delegate = CoverDelegate(self)
        self.setItemDelegate(self.delegate)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.itemClicked.connect(self._on_clicked)
        self.customContextMenuRequested.connect(self._on_context_menu)

    def set_items(self, items: list[CoverItem]) -> None:
        self.clear()
        for item in items:
            list_item = QListWidgetItem()
            list_item.setData(ROLE_ITEM, item)
            list_item.setSizeHint(QSize(CELL_W, CELL_H))
            self.addItem(list_item)

    def update_item(self, item: CoverItem) -> None:
        """更新 key 相同的单元；不存在时追加。"""
        for i in range(self.count()):
            list_item = self.item(i)
            data: CoverItem = list_item.data(ROLE_ITEM)
            if data.key == item.key:
                list_item.setData(ROLE_ITEM, item)
                self.viewport().update()
                return
        list_item = QListWidgetItem()
        list_item.setData(ROLE_ITEM, item)
        list_item.setSizeHint(QSize(CELL_W, CELL_H))
        self.addItem(list_item)

    def remove_item(self, key: str) -> None:
        for i in range(self.count()):
            list_item = self.item(i)
            if list_item.data(ROLE_ITEM).key == key:
                self.takeItem(i)
                return

    def find_item(self, key: str) -> CoverItem | None:
        for i in range(self.count()):
            list_item = self.item(i)
            if list_item.data(ROLE_ITEM).key == key:
                return list_item.data(ROLE_ITEM)
        return None

    def _on_clicked(self, list_item: QListWidgetItem) -> None:
        data: CoverItem = list_item.data(ROLE_ITEM)
        if data is not None:
            self.item_activated.emit(data.key)

    def _on_context_menu(self, pos: object) -> None:
        list_item = self.itemAt(pos)
        if list_item is None:
            return
        data: CoverItem = list_item.data(ROLE_ITEM)
        if data is not None:
            self.context_requested.emit(data.key, self.viewport().mapToGlobal(pos))
