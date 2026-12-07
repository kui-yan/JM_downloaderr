"""阅读页：全部页面纵向连续排列，平滑滚动，右上角固定一个书签状的半透明框显示当前页码。"""

from __future__ import annotations

import bisect
import logging
import threading
from pathlib import Path

from PySide6.QtCore import QPoint, QRect, QRectF, QSize, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QAbstractScrollArea, QFrame, QHBoxLayout, QLabel, QProgressBar,
                               QPushButton, QVBoxLayout, QWidget)

from jm_downloader.core.files import list_album_pages
from jm_downloader.gui import icons, theme

log = logging.getLogger("reader")

# 内存预算：缓存中已解码页面的像素总字节数上限（约 900MB）
MEMORY_BUDGET = 900 * 1024 * 1024
# 整本全部加载的预算：估算总字节数不超过该值时，进入阅读前会把全部页面加载完
PRELOAD_ALL_BUDGET = 600 * 1024 * 1024
# 预读范围：视口高度的这个倍数（前后各一份）
PREFETCH_VIEWPORTS = 2.5
WHEEL_SPEED = 1.0       # 鼠标滚轮每格滚动的像素系数（120 * 1.0 = 一格 120 像素）
CHASE = 0.22           # 平滑滚动时每帧向目标靠近的比例


def read_image_size(path: Path) -> tuple[int, int]:
    reader = QImageReader(str(path))
    size = reader.size()
    if not size.isValid():
        image = reader.read()
        size = image.size() if not image.isNull() else QSize(0, 0)
    return (max(1, size.width()), max(1, size.height()))


class SizeReader(QThread):
    """后台读取所有页面的尺寸（用于排版和滚动范围）。"""

    finished_ok = Signal(object)

    def __init__(self, paths: list[Path], parent=None):
        super().__init__(parent)
        self._paths = paths

    def run(self) -> None:
        sizes = []
        for p in self._paths:
            try:
                sizes.append(read_image_size(p))
            except Exception:
                sizes.append((1, 1))
        self.finished_ok.emit(sizes)


class PageLoader(QThread):
    """后台解码线程：按"离当前阅读位置最近"的优先级解码页面。"""

    ready = Signal(int, object, int)   # 页序号, QImage, 布局代号

    def __init__(self, parent=None):
        super().__init__(parent)
        self._lock = threading.Lock()
        self._cond = threading.Condition(self._lock)
        self._pending: dict[int, tuple[Path, int, int]] = {}   # index -> (path, width, height)
        self._center = 0
        self._generation = 0
        self._stop = False

    def request(self, index: int, path: Path, width: int, height: int, center: float) -> None:
        with self._cond:
            self._pending[index] = (path, width, height)
            self._center = center
            self._cond.notify_all()

    def set_center(self, center: float) -> None:
        with self._cond:
            self._center = center

    def reset(self, generation: int) -> None:
        with self._cond:
            self._generation = generation
            self._pending.clear()

    def stop(self) -> None:
        with self._cond:
            self._stop = True
            self._cond.notify_all()
        self.wait(3000)

    def run(self) -> None:
        while True:
            with self._cond:
                while not self._stop and not self._pending:
                    self._cond.wait()
                if self._stop:
                    return
                # 选离阅读中心最近的未完成页面（优先向后的页面）
                index = min(self._pending, key=lambda i: (abs(i - self._center) - (0.25 if i > self._center else 0), i))
                path, width, height = self._pending.pop(index)
                generation = self._generation
            try:
                image = decode_page(path, width, height)
            except Exception as e:
                log.warning("解码页面失败 %s: %s", path, e)
                image = QImage()
            self.ready.emit(index, image, generation)


def decode_page(path: Path, width: int, height: int) -> QImage:
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    image = reader.read()
    if image.isNull():
        raise RuntimeError(f"无法读取图片: {path.name}")
    if image.width() != width or image.height() != height:
        image = image.scaled(width, height, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
    if image.format() != QImage.Format_ARGB32_Premultiplied:
        image = image.convertToFormat(QImage.Format_ARGB32_Premultiplied)
    return image


class ReaderCanvas(QAbstractScrollArea):
    """连续滚动的页面画布。"""

    page_changed = Signal(int, int)   # 当前页（从 1 开始）, 总页数
    loading_progress = Signal(int, int, bool)   # 已加载页数, 需要的页数, 是否可以进入阅读

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        self.setFrameShape(QFrame.NoFrame)

        self.pages: list[Path] = []
        self.sizes: list[tuple[int, int]] = []
        self.tops: list[int] = []
        self.heights: list[int] = []
        self.page_width = 0
        self.content_w = 0
        self.content_h = 0
        self.x_offset = 0

        self._cache: dict[int, QImage] = {}
        self._cache_bytes = 0
        self._fallback: dict[int, QImage] = {}
        self._generation = 0
        self._preload_all = False
        self._initial_wait = True
        self._required: set[int] = set()
        self._current = -1

        # 平滑滚动
        self._target = 0
        self._anim = QTimer(self, interval=16, timeout=self._animate_step)

        self.loader = PageLoader(self)
        self.loader.ready.connect(self._on_page_ready)
        self._loader_started = False

        self._request_timer = QTimer(self, singleShot=True, interval=90, timeout=self._request_window)
        self._resize_timer = QTimer(self, singleShot=True, interval=250, timeout=self._relayout)

    # ---------------- 打开 ----------------
    def load(self, pages: list[Path]) -> None:
        if not self._loader_started:
            self.loader.start()
            self._loader_started = True
        self.pages = pages
        self._cache.clear()
        self._cache_bytes = 0
        self._fallback.clear()
        self._generation += 1
        self.loader.reset(self._generation)
        self.verticalScrollBar().setValue(0)
        self._target = 0
        self._current = -1
        if not pages:
            self.sizes = []
            self._apply_layout()
            return
        self.size_reader = SizeReader(pages, self)
        self.size_reader.finished_ok.connect(self._on_sizes)
        self.size_reader.start()

    def _on_sizes(self, sizes: list[tuple[int, int]]) -> None:
        self.sizes = sizes
        self._apply_layout()

    # ---------------- 排版 ----------------
    def _apply_layout(self) -> None:
        self._generation += 1
        self.loader.reset(self._generation)
        self._cache.clear()
        self._cache_bytes = 0
        viewport_w = max(200, self.viewport().width())
        if self.sizes:
            max_source_w = max(w for w, _ in self.sizes)
            # 适配宽度；但不超过原始最大宽度的 1.25 倍，避免过度放大变糊、浪费内存
            self.page_width = int(min(viewport_w, max_source_w * 1.25))
        else:
            self.page_width = viewport_w
        self.heights = [max(1, round(h * self.page_width / w)) for w, h in self.sizes]
        self.tops = []
        y = 0
        for h in self.heights:
            self.tops.append(y)
            y += h
        self.content_h = y
        self.content_w = viewport_w
        self.x_offset = max(0, (viewport_w - self.page_width) // 2)

        # 全部加载到内存的体积不超过预算时，进入阅读前一次性加载全部页面；否则按窗口预读
        estimated = sum(self.heights) * self.page_width * 4
        self._preload_all = estimated <= PRELOAD_ALL_BUDGET

        bar = self.verticalScrollBar()
        bar.setRange(0, max(0, self.content_h - self.viewport().height()))
        bar.setPageStep(max(1, self.viewport().height()))
        bar.setSingleStep(80)
        self._target = bar.value()
        # 进入阅读前先等首屏（小本子则等全部）页面解码完成
        self._initial_wait = True
        self._request_window()
        self.viewport().update()
        self._update_current()

    def _relayout(self) -> None:
        if not self.pages:
            return
        bar = self.verticalScrollBar()
        ratio = bar.value() / max(1, self.max_scroll())
        self._apply_layout()
        bar.setValue(int(round(ratio * self.max_scroll())))
        self._target = bar.value()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.pages and self.sizes:
            self._resize_timer.start()

    def max_scroll(self) -> int:
        return max(0, self.content_h - self.viewport().height())

    # ---------------- 缓存调度 ----------------
    def _request_window(self) -> None:
        if not self.pages or not self.sizes:
            return
        top = self.verticalScrollBar().value()
        viewport_h = self.viewport().height()
        if self._preload_all:
            first, last = 0, len(self.pages) - 1
        else:
            margin = int(viewport_h * PREFETCH_VIEWPORTS)
            first = self._page_at(max(0, top - margin))
            last = self._page_at(min(self.content_h - 1, top + viewport_h + margin))
        self._required = set(range(first, last + 1))
        center = self._page_at(top + viewport_h / 2)
        self.loader.set_center(center)
        for i in range(first, last + 1):
            if i not in self._cache:
                self.loader.request(i, self.pages[i], self.page_width, self.heights[i], center)
        self._evict()
        if self._initial_wait:
            self._check_initial_ready()

    def _page_at(self, y: float) -> int:
        if not self.tops:
            return 0
        y = max(0, min(y, self.content_h - 1))
        return max(0, bisect.bisect_right(self.tops, int(y)) - 1)

    def _on_page_ready(self, index: int, image: QImage, generation: int) -> None:
        if generation != self._generation:
            return
        if index not in self._required and not self._preload_all:
            return
        if image.isNull():
            return
        old = self._cache.get(index)
        if old is not None:
            self._cache_bytes -= old.sizeInBytes()
        self._cache[index] = image
        self._cache_bytes += image.sizeInBytes()
        self._evict()
        if self._initial_wait:
            self._check_initial_ready()
            return
        self.viewport().update()

    def _evict(self) -> None:
        if self._cache_bytes <= MEMORY_BUDGET or self._preload_all:
            return
        center = self._page_at(self.verticalScrollBar().value() + self.viewport().height() / 2)
        order = sorted(self._cache, key=lambda i: -abs(i - center))
        while self._cache_bytes > MEMORY_BUDGET and len(self._cache) > 2 and order:
            index = order.pop(0)
            if index in self._required:
                continue
            image = self._cache.pop(index)
            self._cache_bytes -= image.sizeInBytes()

    def _check_initial_ready(self) -> None:
        if not self._preload_all:
            # 大本子：首屏可见页面解码完成即可进入
            top = self.verticalScrollBar().value()
            first = self._page_at(top)
            last = self._page_at(top + self.viewport().height())
            ready = all(i in self._cache for i in range(first, last + 1))
        else:
            ready = all(i in self._cache for i in self._required)
        total = len(self._required)
        done = sum(1 for i in self._required if i in self._cache)
        self.loading_progress.emit(done, total, ready)
        if ready:
            self._initial_wait = False
        self.viewport().update()

    # ---------------- 滚动 ----------------
    def scrollContentsBy(self, dx: int, dy: int) -> None:
        self.viewport().update()
        self._update_current()
        if self.pages:
            center = self._page_at(self.verticalScrollBar().value() + self.viewport().height() / 2)
            self.loader.set_center(center)
            self._request_timer.start()

    def _animate_step(self) -> None:
        bar = self.verticalScrollBar()
        value = bar.value()
        diff = self._target - value
        if abs(diff) < 1:
            if int(round(self._target)) != value:
                bar.setValue(int(round(self._target)))
            self._anim.stop()
            return
        step = diff * CHASE
        if abs(step) < 1:          # 保证最后几帧每帧至少前进 1 像素，避免停滞
            step = 1 if diff > 0 else -1
        bar.setValue(int(round(value + step)))

    def _scroll_to(self, target: float) -> None:
        self._target = max(0, min(float(self.max_scroll()), target))
        if not self._anim.isActive():
            self._anim.start()

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta == 0:
            return
        if event.modifiers() & Qt.ControlModifier:
            delta *= 3
        self._scroll_to(self._target - delta * WHEEL_SPEED)
        event.accept()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        viewport_h = self.viewport().height()
        if key in (Qt.Key_Down, Qt.Key_J):
            self._scroll_to(self._target - 90)
        elif key in (Qt.Key_Up, Qt.Key_K):
            self._scroll_to(self._target + 90)
        elif key == Qt.Key_PageDown:
            self._scroll_to(self._target - viewport_h * 0.9)
        elif key == Qt.Key_PageUp:
            self._scroll_to(self._target + viewport_h * 0.9)
        elif key == Qt.Key_Home:
            self._scroll_to(0)
        elif key == Qt.Key_End:
            self._scroll_to(self.max_scroll())
        elif key in (Qt.Key_Right, Qt.Key_D):
            self.go_to_page(self._current + 1)  # type: ignore[operator]
        elif key in (Qt.Key_Left, Qt.Key_A):
            self.go_to_page(self._current - 1)  # type: ignore[operator]
        elif key == Qt.Key_Escape:
            event.ignore()
            return
        else:
            QAbstractScrollArea.keyPressEvent(self, event)
            return
        event.accept()

    def go_to_page(self, page: int) -> None:
        """跳到某页（从 0 开始），让书签的位置落在该页的开头。"""
        if not self.tops:
            return
        page = max(0, min(page, len(self.tops) - 1))
        line = self._reading_line()
        self._scroll_to(max(0, self.tops[page] - line + 1))

    # ---------------- 书签 / 页码 ----------------
    def ribbon_rect(self) -> QRectF:
        vw = self.viewport().width()
        w, h = 72.0, 124.0
        return QRectF(vw - w - 14, 0, w, h)

    def _reading_line(self) -> int:
        """书签底端在视口里的 y 坐标：页面底端高过这条线，就算上一页。"""
        return int(self.ribbon_rect().bottom()) - 2

    def _update_current(self) -> None:
        if not self.tops:
            if self._current != -1:
                self._current = -1
            return
        bar = self.verticalScrollBar()
        if bar.value() >= self.max_scroll() and self.max_scroll() > 0:
            # 已经滚动到最底部：即使书签没有落在最后一页上，也视为最后一页
            current = len(self.tops) - 1
        else:
            y = bar.value() + self._reading_line()
            current = self._page_at(y)
        if current != self._current:
            self._current = current
            self.page_changed.emit(current + 1, len(self.pages))

    def current_page(self) -> int:
        return max(0, self._current)

    # ---------------- 绘制 ----------------
    def paintEvent(self, event) -> None:
        viewport = self.viewport()
        painter = QPainter(viewport)
        painter.fillRect(viewport.rect(), QColor(theme.READER_BG))
        if not self.pages or not self.tops:
            painter.setPen(QColor(theme.TEXT_MUTED))
            painter.drawText(viewport.rect(), Qt.AlignCenter,
                             "这个本子里没有找到图片" if not self.pages else "正在读取页面…")
            painter.end()
            return
        v = self.verticalScrollBar().value()
        painter.translate(0, -v)
        vh = viewport.height()
        first = self._page_at(v)
        last = self._page_at(v + vh)
        for i in range(first, last + 1):
            top = self.tops[i]
            rect = QRect(self.x_offset, top, self.page_width, self.heights[i])
            image = self._cache.get(i)
            if image is not None:
                painter.drawImage(QPoint(rect.x(), rect.y()), image)
            else:
                fallback = self._fallback.get(i)
                if fallback is not None:
                    painter.drawImage(QRectF(rect), fallback, QRectF(fallback.rect()))
                else:
                    painter.fillRect(rect, QColor(theme.SURFACE))
                    painter.setPen(QColor(theme.TEXT_FAINT))
                    font = QFont(painter.font())
                    font.setPixelSize(15)
                    painter.setFont(font)
                    painter.drawText(rect, Qt.AlignCenter, f"第 {i + 1} 页\n加载中…")
        painter.end()

        # 书签（固定在视口右上角）
        painter = QPainter(viewport)
        painter.setRenderHint(QPainter.Antialiasing, True)
        self._draw_ribbon(painter)
        painter.end()

    def _draw_ribbon(self, painter: QPainter) -> None:
        r = self.ribbon_rect()
        path = QPainterPath()
        notch = 18.0
        path.moveTo(r.left(), r.top())
        path.lineTo(r.right(), r.top())
        path.lineTo(r.right(), r.bottom())
        path.lineTo(r.center().x(), r.bottom() - notch)
        path.lineTo(r.left(), r.bottom())
        path.closeSubpath()

        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 70))
        painter.translate(0, 3)
        painter.drawPath(path)
        painter.translate(0, -3)

        painter.setBrush(QColor(239, 91, 122, 205))
        painter.drawPath(path)
        pen = QPen(QColor(255, 255, 255, 90))
        pen.setWidthF(1.2)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(path)

        total = len(self.pages)
        current = self._current + 1 if self._current >= 0 else 1
        font = QFont(painter.font())
        font.setPixelSize(28)
        font.setBold(True)
        painter.setFont(font)
        painter.setPen(QColor("white"))
        painter.drawText(QRectF(r.left(), r.top() + 14, r.width(), 40), Qt.AlignCenter, str(current))
        font.setPixelSize(13)
        font.setBold(False)
        painter.setFont(font)
        painter.setPen(QColor(255, 255, 255, 215))
        painter.drawText(QRectF(r.left(), r.top() + 56, r.width(), 24), Qt.AlignCenter, f"/ {total}")

    def shutdown(self) -> None:
        self._anim.stop()
        self._request_timer.stop()
        self._resize_timer.stop()
        if self._loader_started:
            self.loader.stop()
            self._loader_started = False


class ReaderPage(QWidget):
    """阅读页：顶部工具条 + 连续滚动画布 + 加载遮罩。"""

    back_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("PageRoot")
        self.album = None
        self.setWindowTitle("阅读")

        # ---- 顶部工具条 ----
        self.back_btn = QPushButton(icons.back_icon(), " 返回")
        self.back_btn.setObjectName("Ghost")
        self.back_btn.setCursor(Qt.PointingHandCursor)
        self.back_btn.clicked.connect(self.back_requested)
        self.title_label = QLabel("")
        self.title_label.setObjectName("Muted")
        self.hint_label = QLabel("滚轮 / ↑↓ 滚动 · ←→ 翻页 · Esc 返回")
        self.hint_label.setObjectName("Faint")
        top = QHBoxLayout()
        top.setContentsMargins(12, 6, 16, 6)
        top.setSpacing(10)
        top.addWidget(self.back_btn)
        top.addWidget(self.title_label, 1)
        top.addWidget(self.hint_label)

        # ---- 画布 ----
        self.canvas = ReaderCanvas()
        self.canvas.page_changed.connect(self._on_page_changed)
        self.canvas.loading_progress.connect(self._on_loading_progress)

        # ---- 加载遮罩 ----
        self.overlay = QWidget(self.canvas.viewport())
        self.overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        overlay_layout = QVBoxLayout(self.overlay)
        overlay_layout.addStretch(1)
        self.loading_label = QLabel("正在加载页面…")
        self.loading_label.setAlignment(Qt.AlignCenter)
        self.loading_bar = QProgressBar()
        self.loading_bar.setFixedWidth(320)
        self.loading_bar.setTextVisible(False)
        self.loading_sub = QLabel("")
        self.loading_sub.setObjectName("Faint")
        self.loading_sub.setAlignment(Qt.AlignCenter)
        wrap = QVBoxLayout()
        wrap.setSpacing(10)
        wrap.addWidget(self.loading_label)
        wrap.addWidget(self.loading_bar)
        wrap.addWidget(self.loading_sub)
        wrap_holder = QWidget()
        wrap_holder.setLayout(wrap)
        wrap_holder.setStyleSheet(f"background: {theme.SURFACE}; border-radius: 14px; padding: 18px 24px;")
        overlay_layout.addWidget(wrap_holder, 0, Qt.AlignHCenter)
        overlay_layout.addStretch(1)
        self.overlay.hide()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        header = QWidget()
        header.setObjectName("Card")
        header.setFixedHeight(50)
        header.setStyleSheet("QWidget#Card { border-radius: 0; border-left: none; border-right: none; border-top: none; }")
        header.setLayout(top)
        layout.addWidget(header)
        layout.addWidget(self.canvas, 1)

    # ---------------- 对外接口 ----------------
    def open_album(self, album, base_dir: Path) -> int:
        """打开一个本子，返回页面数。"""
        self.album = album
        chapters = f"  ·  {album.chapter_count} 章" if album.chapter_count > 1 else ""
        self.title_label.setText(f"{album.name}{chapters}")
        self.hint_label.setText("")
        pages = list_album_pages(base_dir, album.album_dir(base_dir), album.chapters)
        self.overlay.show()
        self.loading_label.setText("正在读取页面列表…" if pages else "没有找到图片文件")
        self.loading_sub.setText("")
        self.loading_bar.setRange(0, 1)
        self.loading_bar.setValue(0)
        self.canvas.load(pages)
        self.canvas.setFocus()
        return len(pages)

    def _on_loading_progress(self, done: int, total: int, ready: bool) -> None:
        if ready:
            self.overlay.hide()
            self.hint_label.setText("滚轮 / ↑↓ 滚动 · ←→ 翻页 · Esc 返回")
            return
        self.loading_label.setText("正在加载全部页面…")
        self.loading_bar.setRange(0, max(1, total))
        self.loading_bar.setValue(done)
        self.loading_sub.setText(f"{done} / {total} 页")

    def _on_page_changed(self, current: int, total: int) -> None:
        self.hint_label.setText(f"第 {current} / {total} 页")

    def keyPressEvent(self, event) -> None:
        if event.key() == Qt.Key_Escape:
            self.back_requested.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def shutdown(self) -> None:
        self.canvas.shutdown()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if self.overlay.isVisible():
            self._place_overlay()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_overlay()

    def _place_overlay(self) -> None:
        self.overlay.setGeometry(self.canvas.viewport().rect())
