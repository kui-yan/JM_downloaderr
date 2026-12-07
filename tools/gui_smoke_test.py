"""
GUI 冒烟测试：离屏启动主窗口，依次进入各个页面并截图到 tools/shots/。

    .venv\\Scripts\\python.exe tools\\gui_smoke_test.py [--platform offscreen|windows]
"""

from __future__ import annotations

import os
import sys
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


def main() -> int:
    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    from jm_downloader.gui import theme
    app.setStyleSheet(theme.build_qss())
    from jm_downloader.gui.main_window import MainWindow

    window = MainWindow()
    window.resize(1280, 820)
    window.show()
    wait(400)

    # 1. 仓库页
    shot(window, "01_library")

    # 2. 详情页（仓库模式）
    albums = window.library_page._albums
    assert albums, "仓库为空，请先下载测试本子"
    album = albums[0]
    window.open_library_album(album)
    shot(window, "02_detail_library")

    # 3. 阅读页
    window.detail_page.primary_btn.click()
    ok = wait_until(lambda: not window.reader_page.overlay.isVisible(), timeout=30)
    check(ok, "阅读页加载遮罩已隐藏")
    print("[reader] overlay hidden:", ok, "pages:", len(window.reader_page.canvas.pages))
    shot(window, "03_reader_top")
    canvas = window.reader_page.canvas
    canvas.go_to_page(3)
    wait(900)
    print("[reader] current page:", canvas.current_page() + 1)
    shot(window, "04_reader_page4")
    canvas.go_to_page(len(canvas.pages) - 1)
    wait(1500)
    print("[reader] last page current:", canvas.current_page() + 1, "/", len(canvas.pages))
    shot(window, "05_reader_last")
    window.go_back()
    window.go_back()

    # 4. 搜索页
    window.show_section("search")
    shot(window, "06_search_empty")
    window.search_page.input.setText("JM1493634")
    window.search_page.search()
    ok = wait_until(lambda: window.search_page.grid.count() > 0 and not window.search_page._searching, timeout=60)
    print("[search] results:", window.search_page.grid.count(), ok)
    wait(300)
    shot(window, "07_search_results")
    if not window.settings.history_expanded:
        window.search_page._toggle_history()
        wait(200)
        shot(window, "07b_search_history")

    # 5. 详情页（搜索模式）
    key = window.search_page.grid.item(0).data(Qt.UserRole + 1).key
    window.search_page._on_open(key)
    shot(window, "08_detail_search")
    # 通过界面触发一次下载（已在仓库中 → 重新下载，已存在的图片会被跳过，很快完成）
    window.detail_page.primary_btn.click()
    wait(300)
    shot(window, "08a_detail_downloading")
    ok = wait_until(lambda: not window.downloads.active_ids(), timeout=180)
    check(ok, "界面触发的下载任务结束")
    print("[download] finished, library count:", len(window.library_page._albums))
    shot(window, "08b_detail_after_download")
    window.go_back()

    # 6. 设置页
    window.show_section("settings")
    shot(window, "09_settings")
    test_settings_flows(window)

    # 7. 小本子：进入阅读前全部加载
    test_small_album_reader()

    window.close()
    wait(300)
    print("done")
    return 0


def test_settings_flows(window) -> None:
    """用桩替换文件/确认对话框，走一遍导出漫画架、导出本子、清除缓存。"""
    import json
    from PySide6.QtWidgets import QFileDialog, QMessageBox
    from jm_downloader.gui.pages import settings_page as sp
    from jm_downloader.core import search_cache

    out_dir = SHOTS.parent / "export"
    out_dir.mkdir(exist_ok=True)
    page = window.settings_page

    # 导出漫画架（JSON）
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (str(out_dir / "shelf.json"), "JSON"))
    page._export_shelf()
    data = json.loads((out_dir / "shelf.json").read_text("utf-8"))
    print("[settings] shelf json:", len(data), "条")

    # 导出本子（桩掉选择对话框，导出到临时目录，用第 1 章前 3 页做的小本子）
    import shutil
    import tempfile
    from jm_downloader.core import library
    from jm_downloader.core.settings import get_download_dir
    tmp = Path(tempfile.mkdtemp(prefix="jm_export_ui_"))
    small_base = tmp / "downloads"
    small_dir = small_base / "界面测试小本子"
    (small_dir / "第1话 测试").mkdir(parents=True)
    base = get_download_dir()
    album = library.get_album("1493634")
    pages = album.chapter_dirs(base)
    from jm_downloader.core.files import list_images
    for i, p in enumerate(list_images(pages[0])[:3]):
        shutil.copy(p, small_dir / "第1话 测试" / f"{i + 1}.png")
    small = library.Album(id="999001", name="界面测试小本子", title="t", dir="界面测试小本子",
                         chapters=["第1话 测试"], page_count=3)
    sp.ExportAlbumsDialog.run = staticmethod(lambda albums, last_dir, parent=None: ([small], False, out_dir))
    sp.get_download_dir = lambda: small_base
    try:
        page._export_albums()
        ok = wait_until(lambda: not page._busy, timeout=60)
        produced = (out_dir / "界面测试小本子.7z").is_file()
        print("[settings] export 7z:", ok, produced)
        check(produced, "导出本子生成 .7z")
    finally:
        sp.get_download_dir = get_download_dir
        shutil.rmtree(tmp, ignore_errors=True)

    # 清除缓存
    before = search_cache.cache_size_bytes()
    QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)
    page._clear_cache()
    after = search_cache.cache_size_bytes()
    print("[settings] cache:", before, "->", after)
    check(after == 0, "缓存已清空")
    # 搜索结果卡片应刷新为无封面状态
    entry = window.search_page._entries.get("1493634")
    print("[settings] search entry has_cover:", entry.has_cover if entry else None)


def test_small_album_reader() -> None:
    """20 页的小本子：应在全部页面加载完成后才进入阅读。"""
    from jm_downloader.core import library
    from jm_downloader.core.settings import get_download_dir
    from jm_downloader.core.files import list_images
    from jm_downloader.gui.pages.reader_page import ReaderCanvas

    album = library.get_album("1493634")
    if album is None:
        return
    pages = list_images(album.chapter_dirs(get_download_dir())[0])[:20]
    canvas = ReaderCanvas()
    canvas.resize(1000, 700)
    canvas.show()
    got = []
    canvas.loading_progress.connect(lambda d, t, r: got.append((d, t, r)))
    canvas.load(pages)
    ok = wait_until(lambda: bool(got) and got[-1][2], timeout=30)
    print("[reader small] ready:", ok, got[-1] if got else None, "preload_all:", canvas._preload_all,
          "cached:", len(canvas._cache))
    check(ok and len(canvas._cache) == 20, "小本子全部加载完成")
    shot(canvas, "10_reader_small")
    canvas.shutdown()


if __name__ == "__main__":
    sys.exit(main())
