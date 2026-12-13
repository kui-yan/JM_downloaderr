"""
GUI 冒烟测试：离屏启动主窗口，依次进入各个页面并截图到 tools/shots/。

全程使用临时的下载目录、数据库、缓存和设置，不会改动真实的仓库与配置。

    .venv\\Scripts\\python.exe tools\\gui_smoke_test.py [--platform offscreen|windows]
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

platform = "offscreen"
if "--platform" in sys.argv:
    platform = sys.argv[sys.argv.index("--platform") + 1]
os.environ.setdefault("QT_QPA_PLATFORM", platform)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

SHOTS = Path(__file__).resolve().parent / "shots"
SHOTS.mkdir(exist_ok=True)

TEST_ALBUM_ID = "1493634"
TEST_ALBUM_NAME = "测试本子"
# 真实的测试本子（如果存在就用它的图片，更接近实际效果；不存在则用生成的图片）
REAL_ALBUM_FIRST_CHAPTER = Path(
    "E:/download/Comic/勇者不休息_용사는 쉴 수 없다_The Hero Cannot Rest/第1话 魔王终焉战斗未止")
PAGE_COUNT = 30


def wait(ms: int) -> None:
    """等待并处理事件。注意：不能用 QTest.qWait，它会一直持有 GIL，导致后台线程无法运行。"""
    app = QApplication.instance()
    end = time.time() + ms / 1000
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def shot(widget, name: str) -> None:
    wait(250)
    pix = widget.grab()
    path = SHOTS / f"{name}.png"
    pix.save(str(path))
    print(f"[shot] {path.name}  {pix.width()}x{pix.height()}")


def wait_until(predicate, timeout: float = 30.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        wait(100)
        if predicate():
            return True
    return False


def check(cond: bool, message: str) -> None:
    print(("  ✓ " if cond else "  ✗ ") + message)
    if not cond:
        raise SystemExit(f"GUI 测试失败: {message}")


@contextlib.contextmanager
def temp_library():
    """临时的下载目录、数据库、封面、缓存和设置文件，测试结束后全部恢复并删除。"""
    from jm_downloader.core import library, search_cache, settings
    from jm_downloader.core import jm as jm_module

    tmp = Path(tempfile.mkdtemp(prefix="jm_gui_"))
    saved = (library.DB_FILE, library.COVERS_DIR, search_cache.SEARCH_CACHE_DIR,
             settings.SETTINGS_FILE, jm_module.COVERS_DIR, settings.get_download_dir())
    library.DB_FILE = tmp / "library.db"
    library.COVERS_DIR = tmp / "covers"
    jm_module.COVERS_DIR = library.COVERS_DIR
    search_cache.SEARCH_CACHE_DIR = tmp / "cache" / "search"
    settings.SETTINGS_FILE = tmp / "settings.json"
    for folder in (library.COVERS_DIR, search_cache.SEARCH_CACHE_DIR):
        folder.mkdir(parents=True)
    library.init_db()
    downloads = tmp / "downloads"
    settings.set_download_dir(downloads)
    try:
        yield tmp, downloads
    finally:
        (library.DB_FILE, library.COVERS_DIR, search_cache.SEARCH_CACHE_DIR,
         settings.SETTINGS_FILE, jm_module.COVERS_DIR) = saved[:5]
        settings.set_download_dir(saved[5])
        shutil.rmtree(tmp, ignore_errors=True)


def make_test_album(downloads: Path) -> "object":
    """在临时下载目录里放一本小本子并登记到（临时）仓库。"""
    from jm_downloader.core import files, library

    album_dir = downloads / TEST_ALBUM_NAME
    chapter = album_dir / "第1话 测试"
    chapter.mkdir(parents=True)
    if REAL_ALBUM_FIRST_CHAPTER.is_dir():
        sources = files.list_images(REAL_ALBUM_FIRST_CHAPTER)[:PAGE_COUNT]
        for i, src in enumerate(sources, start=1):
            shutil.copy(src, chapter / f"{i:05d}.png")
    else:
        from PIL import Image, ImageDraw
        for i in range(1, PAGE_COUNT + 1):
            size = (480, 623) if i == 1 else (720, 1600)
            image = Image.new("RGB", size, (40 + i * 6, 60, 90))
            ImageDraw.Draw(image).text((40, size[1] // 2), f"PAGE {i}", fill="white")
            image.save(chapter / f"{i:05d}.png")
    pages = files.list_images(chapter)
    cover = library.COVERS_DIR / f"{TEST_ALBUM_ID}.jpg"
    files.make_thumbnail(pages[0], cover)
    album = library.Album(
        id=TEST_ALBUM_ID, name=TEST_ALBUM_NAME, title=TEST_ALBUM_NAME, dir=TEST_ALBUM_NAME,
        chapters=["第1话 测试"], chapter_count=1, page_count=len(pages), cover_path=str(cover),
    )
    library.upsert_album(album)
    library.write_album_meta(album_dir, album)
    return album


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    from jm_downloader.gui import theme
    app.setStyleSheet(theme.build_qss())

    from jm_downloader.gui.main_window import MainWindow

    with temp_library() as (tmp, downloads):
        album = make_test_album(downloads)
        window = MainWindow()
        window.resize(1280, 820)
        window.show()
        wait(400)
        check(len(window.library_page._albums) == 1, "临时仓库里有 1 本测试本子")

        # 1. 仓库页
        shot(window, "01_library")

        # 2. 详情页（仓库模式）
        window.open_library_album(album)
        shot(window, "02_detail_library")

        # 3. 阅读页
        window.detail_page.primary_btn.click()
        ok = wait_until(lambda: not window.reader_page.overlay.isVisible(), timeout=30)
        check(ok, "阅读页加载遮罩已隐藏")
        print("[reader] pages:", len(window.reader_page.canvas.pages))
        shot(window, "03_reader_top")
        canvas = window.reader_page.canvas
        canvas.go_to_page(3)
        wait(900)
        check(canvas.current_page() + 1 == 4, f"跳到第 4 页（当前 {canvas.current_page() + 1}）")
        shot(window, "04_reader_page4")
        canvas.go_to_page(len(canvas.pages) - 1)
        wait(1500)
        check(canvas.current_page() + 1 == len(canvas.pages),
              f"最后一页（当前 {canvas.current_page() + 1} / {len(canvas.pages)}）")
        shot(window, "05_reader_last")
        window.go_back()
        window.go_back()

        # 4. 搜索页（测试本子已在临时仓库里，不需要联网）
        window.show_section("search")
        shot(window, "06_search_empty")
        window.search_page.input.setText(f"JM{TEST_ALBUM_ID}")
        window.search_page.search()
        ok = wait_until(lambda: window.search_page.grid.count() > 0 and not window.search_page._searching, timeout=60)
        check(ok and window.search_page.grid.count() == 1, "搜索结果显示 1 条")
        wait(300)
        shot(window, "07_search_results")
        if not window.settings.history_expanded:
            window.search_page._toggle_history()
            wait(200)
            shot(window, "07b_search_history")

        # 5. 详情页（搜索模式）
        window.search_page._on_open(TEST_ALBUM_ID)
        shot(window, "08_detail_search")
        window.go_back()

        # 6. 设置页：导出、清缓存、清空仓库 + 从下载目录重建
        window.show_section("settings")
        shot(window, "09_settings")
        test_settings_flows(window, downloads)

        # 7. 小本子：进入阅读前全部加载
        test_small_album_reader()

        window.close()
        wait(300)
    print("done")
    return 0


def test_settings_flows(window, downloads: Path) -> None:
    """用桩替换文件/确认对话框，走一遍导出漫画架、导出本子、清除缓存、清空仓库、重建仓库。"""
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from jm_downloader.core import library, search_cache
    from jm_downloader.gui.pages import settings_page as sp

    out_dir = SHOTS.parent / "export"
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(exist_ok=True)
    page = window.settings_page

    # 导出漫画架（JSON）
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out_dir / "shelf.json"), "JSON"))
    page._export_shelf()
    data = json.loads((out_dir / "shelf.json").read_text("utf-8"))
    check(len(data) == 1 and data[0]["jm_id"] == f"JM{TEST_ALBUM_ID}", "导出漫画架（名单与车牌号对应）")

    # 导出本子（桩掉选择对话框）
    sp.ExportAlbumsDialog.run = staticmethod(
        lambda albums, last_dir, parent=None: (list(albums), False, out_dir))
    page._export_albums()
    ok = wait_until(lambda: not page._busy, timeout=60)
    check(ok and (out_dir / f"{TEST_ALBUM_NAME}.7z").is_file(), "导出本子生成 .7z")

    # 清除缓存
    search_cache.put(TEST_ALBUM_ID, TEST_ALBUM_NAME, TEST_ALBUM_NAME, None)
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    check(search_cache.cache_size_bytes() > 0, "测试前缓存非空")
    page._clear_cache()
    check(search_cache.cache_size_bytes() == 0, "缓存已清空")

    # 清空仓库（只删记录，不删文件）
    page._clear_library()
    check(len(library.list_albums()) == 0 and len(list(downloads.rglob("*.png"))) > 0, "清空仓库后记录为空、文件保留")
    window.show_section("library")
    shot(window, "10_library_empty")
    check(not window.library_page.empty.isHidden(), "仓库页显示空状态（含“从下载目录恢复”按钮）")

    # 从下载目录恢复（仓库页按钮 → 后台任务）
    window.library_page.rebuild_requested.emit()
    ok = wait_until(lambda: not page._busy and len(library.list_albums()) == 1, timeout=60)
    check(ok, "从下载目录恢复了 1 本")
    restored = library.get_album(TEST_ALBUM_ID)
    check(restored is not None and restored.page_count == PAGE_COUNT, "恢复后的页数正确")
    shot(window, "11_library_restored")


def test_small_album_reader() -> None:
    """30 页的小本子：应在全部页面加载完成后才进入阅读。"""
    from jm_downloader.gui.pages.reader_page import ReaderCanvas

    pages = sorted(REAL_ALBUM_FIRST_CHAPTER.glob("*.png"))[:20] if REAL_ALBUM_FIRST_CHAPTER.is_dir() else []
    if not pages:
        print("[reader small] 跳过（没有真实图片可用）")
        return
    canvas = ReaderCanvas()
    canvas.resize(1000, 700)
    canvas.show()
    got = []
    canvas.loading_progress.connect(lambda d, t, r: got.append((d, t, r)))
    canvas.load(pages)
    ok = wait_until(lambda: bool(got) and got[-1][2], timeout=30)
    print("[reader small] ready:", ok, got[-1] if got else None, "cached:", len(canvas._cache))
    check(ok and len(canvas._cache) == 20, "小本子全部加载完成")
    canvas.shutdown()


if __name__ == "__main__":
    sys.exit(main())
