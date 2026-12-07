"""轻提示（Toast）：在主窗口底部居中显示一条消息，几秒后自动消失。"""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath
from PySide6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QWidget

from jm_downloader.gui import theme


class Toast(QWidget):
    def __init__(self, parent: QWidget):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.label = QLabel(self)
        self.label.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px; background: transparent;")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(18, 10, 18, 10)
        layout.addWidget(self.label)
        self._effect = QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self._effect)
        self._timer = QTimer(singleShot=True, interval=2600, timeout=self._fade_out)
        self._anim = QPropertyAnimation(self._effect, b"opacity", duration=180, startValue=0.0, endValue=1.0)
        self.hide()

    def show_message(self, text: str, kind: str = "info") -> None:
        color = {"error": theme.DANGER, "success": theme.SUCCESS}.get(kind, theme.ACCENT)
        self._kind = kind
        self._accent = color
        self.label.setText(text)
        self.adjustSize()
        self._place()
        self._effect.setOpacity(0.0)
        self.show()
        self.raise_()
        self._anim.setDirection(QPropertyAnimation.Forward)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.start()
        self._timer.start()

    def _fade_out(self) -> None:
        self._anim.setDirection(QPropertyAnimation.Backward)
        self._anim.finished.connect(self._after_fade, Qt.UniqueConnection)
        self._anim.start()

    def _after_fade(self) -> None:
        self.hide()

    def _place(self) -> None:
        parent = self.parentWidget()
        if parent is None:
            return
        width = self.width()
        x = (parent.width() - width) // 2
        y = parent.height() - self.height() - 36
        self.move(max(12, x), max(12, y))

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 12, 12)
        p.fillPath(path, QColor(45, 49, 58, 240))
        p.setPen(QColor(theme.BORDER))
        p.drawPath(path)
        # 左侧色条
        accent = getattr(self, "_accent", theme.ACCENT)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(accent))
        bar = QRectF(rect.left() + 1, rect.top() + rect.height() / 2 - 9, 4, 18)
        p.drawRoundedRect(bar, 2, 2)
        p.end()
