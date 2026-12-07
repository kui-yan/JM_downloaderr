"""图形界面启动：日志、QApplication、主窗口。"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler

from jm_downloader.paths import LOG_DIR, ensure_dirs


def setup_logging(level: int = logging.INFO) -> None:
    """日志写入 data/logs/app.log；jmcomic 的详细日志用 DEBUG 级别。"""
    ensure_dirs()
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    for h in list(root.handlers):
        root.removeHandler(h)
    file_handler = RotatingFileHandler(LOG_DIR / "app.log", maxBytes=2 * 1024 * 1024,
                                       backupCount=3, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s [%(name)s] %(message)s"))
    root.addHandler(file_handler)
    console = logging.StreamHandler(sys.__stdout__ or sys.stdout)
    console.setLevel(level)
    console.setFormatter(logging.Formatter("%(levelname)s %(message)s"))
    root.addHandler(console)
    # 第三方库的日志只记警告
    for name in ("urllib3", "PIL", "py7zr"):
        logging.getLogger(name).setLevel(logging.WARNING)


def _redirect_stdStreams_when_frozen() -> None:
    """打包成无控制台的 exe 后，stdout/stderr 为 None，重定向到文件避免 print 报错。"""
    if not getattr(sys, "frozen", False):
        return
    if sys.stdout is None or sys.stderr is None:
        try:
            log_file = open(LOG_DIR / "stdout.log", "a", encoding="utf-8", buffering=1)
        except OSError:
            return
        if sys.stdout is None:
            sys.stdout = log_file
        if sys.stderr is None:
            sys.stderr = log_file


def run() -> int:
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QPalette
    from PySide6.QtWidgets import QApplication

    from jm_downloader.gui import theme
    from jm_downloader.gui.main_window import MainWindow
    from jm_downloader.option_template import ensure_option_file

    ensure_dirs()
    ensure_option_file()
    setup_logging()
    _redirect_stdStreams_when_frozen()

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("JM Downloader")
    app.setOrganizationName("JM Downloader")
    app.setStyle("Fusion")
    app.setStyleSheet(theme.build_qss())
    palette = app.palette()
    palette.setColor(QPalette.ColorRole.Window, QColor(theme.BG))
    palette.setColor(QPalette.ColorRole.Base, QColor(theme.SURFACE))
    palette.setColor(QPalette.ColorRole.Text, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.Button, QColor(theme.SURFACE_ACTIVE))
    palette.setColor(QPalette.ColorRole.ButtonText, QColor(theme.TEXT))
    palette.setColor(QPalette.ColorRole.Highlight, QColor(theme.ACCENT))
    palette.setColor(QPalette.ColorRole.HighlightedText, QColor("white"))
    app.setPalette(palette)

    window = MainWindow()
    window.show()
    return app.exec()
