"""
打包成独立 exe（无需安装 Python）：

    .venv\\Scripts\\python.exe tools\\build.py

产物在 dist\\JMDownloader\\JMDownloader.exe（文件夹版，启动快）。
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

APP_NAME = "JMDownloader"
ICON_PATH = ROOT / "jm_downloader" / "resources" / "app.ico"


def make_icon() -> Path:
    """用程序里的图标绘制逻辑生成 .ico 文件。"""
    from PySide6.QtGui import QPixmap, QPainter, QColor, QFont
    from PySide6.QtCore import Qt, QRectF
    from PySide6.QtWidgets import QApplication
    from PIL import Image

    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    QApplication.instance() or QApplication([])
    size = 256
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#ef5b7a"))
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)
    font = QFont("Segoe UI", int(size * 0.62))
    font.setBold(True)
    p.setFont(font)
    p.setPen(QColor("white"))
    p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, "J")
    p.end()
    png = ICON_PATH.with_suffix(".png")
    pix.save(str(png))
    with Image.open(png) as im:
        im.save(ICON_PATH, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    png.unlink(missing_ok=True)
    return ICON_PATH


DIST_APP_DIR = ROOT / "dist" / APP_NAME
# exe 同级目录里属于用户的数据：仓库记录 / 封面 / 设置（data\）和下载位置配置（option.yml）
USER_DATA = ("data", "option.yml")
BACKUP_DIR = ROOT / "build" / "_dist_user_data_backup"


def _move(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.is_dir():
        shutil.rmtree(dst)
    elif dst.exists():
        dst.unlink()
    shutil.move(str(src), str(dst))


def backup_user_data() -> None:
    """PyInstaller 的 --noconfirm 会先清空 dist\\JMDownloader，所以先把用户数据挪到安全的地方。"""
    if BACKUP_DIR.exists():
        shutil.rmtree(BACKUP_DIR)
    for name in USER_DATA:
        src = DIST_APP_DIR / name
        if src.exists():
            _move(src, BACKUP_DIR / name)
            print(f"已备份 {src} → {BACKUP_DIR / name}")


def restore_user_data() -> None:
    for name in USER_DATA:
        src = BACKUP_DIR / name
        if src.exists():
            _move(src, DIST_APP_DIR / name)
            print(f"已恢复 {DIST_APP_DIR / name}")


def main() -> int:
    icon = make_icon()
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm",
        "--windowed",
        "--name", APP_NAME,
        "--icon", str(icon),
        "--add-data", f"{icon}{sep}jm_downloader/resources",
        "--collect-submodules", "jmcomic",
        "--collect-submodules", "common",
        "--collect-submodules", "commonX",
        "--hidden-import", "PIL._tkinter_finder",
        "--distpath", str(ROOT / "dist"),
        "--workpath", str(ROOT / "build"),
        "--specpath", str(ROOT / "build"),
        str(ROOT / "main.py"),
    ]
    print(" ".join(cmd))
    try:
        backup_user_data()
    except (OSError, shutil.Error) as e:
        print(f"无法备份 dist 里的用户数据（JMDownloader.exe 可能正在运行）：{e}")
        return 1
    try:
        code = subprocess.call(cmd, cwd=str(ROOT))
    finally:
        # 无论构建成功与否都把仓库数据放回去
        restore_user_data()
    return code


if __name__ == "__main__":
    sys.exit(main())
