"""用 QPainter 绘制的简洁线性图标，避免引入二进制资源文件。"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap


def _painter(pix: QPixmap, color: str, width: float) -> QPainter:
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    pen = QPen(QColor(color))
    pen.setWidthF(width)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    return p


def _icon(draw, color: str = "#9aa0ab", size: int = 24, width: float = 2.0) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = _painter(pix, color, width)
    draw(p, size)
    p.end()
    return QIcon(pix)


def home_icon(color: str = "#9aa0ab") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        path = QPainterPath()
        path.moveTo(QPointF(3 * u, 11 * u))
        path.lineTo(QPointF(12 * u, 3.5 * u))
        path.lineTo(QPointF(21 * u, 11 * u))
        p.drawPath(path)
        path2 = QPainterPath()
        path2.moveTo(QPointF(5.5 * u, 9.5 * u))
        path2.lineTo(QPointF(5.5 * u, 20 * u))
        path2.lineTo(QPointF(18.5 * u, 20 * u))
        path2.lineTo(QPointF(18.5 * u, 9.5 * u))
        p.drawPath(path2)
    return _icon(draw, color)


def search_icon(color: str = "#9aa0ab") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        p.drawEllipse(QRectF(4 * u, 4 * u, 11 * u, 11 * u))
        p.drawLine(QPointF(14 * u, 14 * u), QPointF(20 * u, 20 * u))
    return _icon(draw, color)


def settings_icon(color: str = "#9aa0ab") -> QIcon:
    """三条滑杆样式的设置图标。"""
    def draw(p: QPainter, s: int):
        u = s / 24
        for y, knob in ((7, 15), (12, 8), (17, 13)):
            p.drawLine(QPointF(4 * u, y * u), QPointF(20 * u, y * u))
            p.setBrush(QColor(color))
            p.drawEllipse(QRectF((knob - 2) * u, (y - 2) * u, 4 * u, 4 * u))
    return _icon(draw, color)


def back_icon(color: str = "#e8e9ec") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        p.drawLine(QPointF(14 * u, 5 * u), QPointF(7 * u, 12 * u))
        p.drawLine(QPointF(7 * u, 12 * u), QPointF(14 * u, 19 * u))
        p.drawLine(QPointF(7 * u, 12 * u), QPointF(20 * u, 12 * u))
    return _icon(draw, color, width=2.2)


def download_icon(color: str = "#ffffff") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        p.drawLine(QPointF(12 * u, 4 * u), QPointF(12 * u, 15 * u))
        p.drawLine(QPointF(7 * u, 10 * u), QPointF(12 * u, 15 * u))
        p.drawLine(QPointF(17 * u, 10 * u), QPointF(12 * u, 15 * u))
        p.drawLine(QPointF(5 * u, 20 * u), QPointF(19 * u, 20 * u))
    return _icon(draw, color, width=2.2)


def play_icon(color: str = "#ffffff") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        path = QPainterPath()
        path.moveTo(QPointF(8 * u, 5 * u))
        path.lineTo(QPointF(19 * u, 12 * u))
        path.lineTo(QPointF(8 * u, 19 * u))
        path.closeSubpath()
        p.setBrush(QColor(color))
        p.setPen(Qt.NoPen)
        p.drawPath(path)
    return _icon(draw, color)


def folder_icon(color: str = "#e8e9ec") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        path = QPainterPath()
        path.moveTo(3 * u, 6 * u)
        path.lineTo(3 * u, 19 * u)
        path.lineTo(21 * u, 19 * u)
        path.lineTo(21 * u, 9 * u)
        path.lineTo(12 * u, 9 * u)
        path.lineTo(9.5 * u, 6 * u)
        path.closeSubpath()
        p.drawPath(path)
    return _icon(draw, color)


def copy_icon(color: str = "#9aa0ab") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        p.drawRoundedRect(QRectF(8 * u, 8 * u, 12 * u, 12 * u), 2 * u, 2 * u)
        p.drawRoundedRect(QRectF(4 * u, 4 * u, 12 * u, 12 * u), 2 * u, 2 * u)
    return _icon(draw, color)


def close_icon(color: str = "#e8e9ec") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        p.drawLine(QPointF(6 * u, 6 * u), QPointF(18 * u, 18 * u))
        p.drawLine(QPointF(18 * u, 6 * u), QPointF(6 * u, 18 * u))
    return _icon(draw, color, width=2.2)


def refresh_icon(color: str = "#9aa0ab") -> QIcon:
    def draw(p: QPainter, s: int):
        u = s / 24
        rect = QRectF(5 * u, 5 * u, 14 * u, 14 * u)
        p.drawArc(rect, 30 * 16, 290 * 16)
        path = QPainterPath()
        path.moveTo(17 * u, 4 * u)
        path.lineTo(19 * u, 9 * u)
        path.lineTo(14 * u, 9.5 * u)
        p.drawPath(path)
    return _icon(draw, color)


def app_icon() -> QIcon:
    """应用图标：圆角方块 + 字母 J。"""
    sizes = [16, 24, 32, 48, 64, 128, 256]
    icon = QIcon()
    for s in sizes:
        pix = QPixmap(s, s)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ef5b7a"))
        p.drawRoundedRect(QRectF(0, 0, s, s), s * 0.22, s * 0.22)
        from PySide6.QtGui import QFont
        font = QFont("Segoe UI", int(s * 0.62))
        font.setBold(True)
        p.setFont(font)
        p.setPen(QColor("white"))
        p.drawText(QRectF(0, 0, s, s), Qt.AlignCenter, "J")
        p.end()
        icon.addPixmap(pix)
    return icon
