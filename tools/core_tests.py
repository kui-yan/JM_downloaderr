"""
core 层测试（不涉及界面）：

    .venv\\Scripts\\python.exe tools\\core_tests.py
"""

from __future__ import annotations

import json
import contextlib
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jm_downloader.paths import ensure_dirs  # noqa: E402

ensure_dirs()

from jm_downloader.core import exporter, files, library, storage  # noqa: E402
from jm_downloader.core import jm  # noqa: E402
from jm_downloader.core.settings import get_download_dir, set_download_dir  # noqa: E402


def check(cond: bool, message: str) -> None:
    print(("  ✓ " if cond else "  ✗ ") + message)
    if not cond:
        raise SystemExit(f"测试失败: {message}")


def test_natural_sort() -> None:
    print("[1] 自然排序")
    names = ["10.png", "2.png", "1.png", "00003.png", "00012.png", "1.jpg"]
    ordered = sorted(names, key=lambda n: files.natural_key(n))
    print("   ", ordered)
    check(ordered == ["1.jpg", "1.png", "2.png", "00003.png", "10.png", "00012.png"], "1,2,3,10,12 顺序正确")
    chapter_dirs = ["第10话 a", "第2话 b", "第1话 c", "第16话 d"]
    ordered_dirs = sorted(chapter_dirs, key=lambda n: files.natural_key(n))
    check(ordered_dirs == ["第1话 c", "第2话 b", "第10话 a", "第16话 d"], "章节文件夹按数字排序")


def test_ids() -> None:
    print("[2] 车牌号解析")
    check(jm.extract_album_ids("JM1493634, 123 jm456") == ["1493634", "123", "456"], "多车牌号提取")
    check(jm.normalize_album_id("jm00") is None, "非法车牌号返回 None")
    check(jm.normalize_album_id("JM12345") == "12345", "JM 前缀去掉")


@contextlib.contextmanager
def temp_library():
    """使用临时的数据库、封面目录和下载目录，不碰真实的仓库记录。"""
    tmp = Path(tempfile.mkdtemp(prefix="jm_lib_"))
    db_file, covers_dir = library.DB_FILE, library.COVERS_DIR
    original_dir = get_download_dir()
    library.DB_FILE = tmp / "library.db"
    library.COVERS_DIR = tmp / "covers"
    library.COVERS_DIR.mkdir(parents=True)
    library.init_db()
    set_download_dir(tmp / "downloads")
    try:
        yield tmp
    finally:
        library.DB_FILE, library.COVERS_DIR = db_file, covers_dir
        set_download_dir(original_dir)
        shutil.rmtree(tmp, ignore_errors=True)


def make_image(path: Path, size=(64, 96)) -> None:
    from PIL import Image

    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 80, 100)).save(path)


def test_album_listing() -> None:
    print("[3] 页面枚举（临时目录 + 临时数据库）")
    with temp_library():
        base = get_download_dir()
        album_dir = base / "多章本子"
        for chapter in ("第1话 开头", "第2话 继续"):
            for i in (1, 2, 10):
                make_image(album_dir / chapter / f"{i:05d}.png")
        album = library.Album(id="1493634", name="多章本子", title="多章本子", dir="多章本子",
                              chapters=["第1话 开头", "第2话 继续"], chapter_count=2, page_count=6)
        library.upsert_album(album)
        pages = files.list_album_pages(base, album.album_dir(base), album.chapters)
        check(len(pages) == 6, f"页面数 {len(pages)}")
        check([p.name for p in pages[:3]] == ["00001.png", "00002.png", "00010.png"], "章节内按自然顺序")
        check(album.chapters[1] in pages[3].parts and pages[3].name == "00001.png", "第 2 章紧随其后")
        missing = library.Album(id="0", name="x", title="x", dir="不存在的文件夹")
        check(files.list_album_pages(base, missing.album_dir(base), []) == [], "缺失文件夹返回空列表")


def test_rebuild_from_disk() -> None:
    print("[4] 从下载目录重建仓库")
    with temp_library():
        base = get_download_dir()
        # a) 带 album.json 的本子（从别处拷来的）
        meta_dir = base / "带元数据的本子"
        for chapter in ("第1话 甲", "第2话 乙"):
            make_image(meta_dir / chapter / "00001.png")
        (meta_dir / "album.json").write_text(json.dumps({
            "id": "123456", "name": "带元数据的本子", "title": "原始标题", "dir": "带元数据的本子",
            "chapters": ["第1话 甲", "第2话 乙"], "chapter_count": 2, "page_count": 2,
        }, ensure_ascii=False), "utf-8")
        # b) 没有元数据的本地文件夹
        local_dir = base / "本地本子"
        for i in (1, 2, 10):
            make_image(local_dir / f"{i}.png")
        # c) 空文件夹和普通文件应被跳过
        (base / "空文件夹").mkdir()
        (base / "说明.txt").write_text("not an album", "utf-8")

        count = library.rebuild_from_disk(base)
        check(count == 2, f"登记了 2 本（实际 {count}）")
        albums = {a.name: a for a in library.list_albums()}
        meta_album = albums["带元数据的本子"]
        check(meta_album.id == "123456" and meta_album.title == "原始标题", "车牌号与标题来自 album.json")
        check(meta_album.chapters == ["第1话 甲", "第2话 乙"] and meta_album.page_count == 2, "章节结构来自 album.json")
        check(meta_album.cover_path and Path(meta_album.cover_path).is_file(), "封面缩略图已生成")
        local_album = albums["本地本子"]
        check(local_album.is_local and local_album.jm_id == "本地", "没有元数据的文件夹记为本地本子")
        check(local_album.id.startswith("local-") and local_album.page_count == 3, "本地本子 id 稳定、页数正确")
        check((local_dir / "album.json").is_file(), "重建时为本地本子补写了 album.json")

        # 再次重建：不重复、添加时间保留
        added_before = meta_album.added_at
        count = library.rebuild_from_disk(base)
        check(count == 2 and len(library.list_albums()) == 2, "重复重建不会产生重复记录")
        check(library.get_album("123456").added_at == added_before, "重复重建保留最初的添加时间")

        removed = library.clear_albums()
        check(removed == 2 and library.list_albums() == [], "清空仓库只删记录")
        check((local_dir / "1.png").is_file() and (meta_dir / "album.json").is_file(), "清空仓库不删文件")


def test_download_dir_paths() -> None:
    print("[5] 下载位置的相对路径")
    from jm_downloader.paths import APP_DIR
    from jm_downloader.core.settings import _resolve_download_dir, _stored_download_dir

    check(_resolve_download_dir("downloads") == APP_DIR / "downloads", "相对路径相对项目根目录")
    check(_resolve_download_dir(str(APP_DIR / "a" / "b")) == APP_DIR / "a" / "b", "绝对路径原样解析")
    check(_stored_download_dir(APP_DIR / "downloads" / "x") == "downloads/x", "项目内的目录存成相对路径")
    outside = Path(tempfile.gettempdir()) / "jm_outside"
    check(Path(_stored_download_dir(outside)).is_absolute(), "项目外的目录存成绝对路径")


def test_export_shelf(albums: list[library.Album]) -> None:
    print("[6] 导出漫画架")
    tmp = Path(tempfile.mkdtemp(prefix="jm_shelf_"))
    j = exporter.export_shelf(albums, tmp / "shelf.json")
    data = json.loads(j.read_text("utf-8"))
    check(data and data[0]["id"] == albums[0].id and data[0]["name"] == albums[0].name, "JSON 名单与车牌号一一对应")
    c = exporter.export_shelf(albums, tmp / "shelf.csv")
    check(c.read_text("utf-8-sig").splitlines()[0] == "车牌号,名字", "CSV 表头")
    t = exporter.export_shelf(albums, tmp / "shelf.txt")
    check(t.read_text("utf-8").startswith(f"JM{albums[0].id}\t"), "TXT 制表符分隔")
    shutil.rmtree(tmp, ignore_errors=True)


def test_export_7z() -> None:
    print("[7] 导出本子（7z）")
    import py7zr
    tmp = Path(tempfile.mkdtemp(prefix="jm_7z_"))
    base = tmp / "downloads"
    album_dir = base / "测试本子"
    (album_dir / "第1话 测试").mkdir(parents=True)
    src = Path("E:/download/Comic")
    sample = sorted(src.rglob("00001.png"))[:1]
    for i in range(3):
        shutil.copy(sample[0], album_dir / "第1话 测试" / f"{i + 1}.png")
    album = library.Album(id="999", name="测试本子", title="t", dir="测试本子", chapters=["第1话 测试"])

    out = tmp / "out"
    produced = exporter.export_albums([album], base, out, compress=False)
    check(len(produced) == 1 and produced[0].name == "测试本子.7z", "仅打包模式生成 .7z")
    with py7zr.SevenZipFile(produced[0]) as z:
        names = z.getnames()
    check(sorted(names) == ["测试本子", "测试本子/第1话 测试"] + sorted(f"测试本子/第1话 测试/{i}.png" for i in (1, 2, 3)),
          f"压缩包内容正确: {sorted(names)}")

    produced = exporter.export_albums([album], base, out / "lzma", compress=True)
    check(len(produced) == 1, "LZMA2 压缩模式生成 .7z")
    shutil.rmtree(tmp, ignore_errors=True)


def test_move_download_dir() -> None:
    print("[8] 修改下载位置（在临时目录里模拟）")
    tmp = Path(tempfile.mkdtemp(prefix="jm_move_"))
    old_base = tmp / "old"
    new_base = tmp / "new"
    album_dir = old_base / "测试本子"
    (album_dir / "第1话 测试").mkdir(parents=True)
    (album_dir / "第1话 测试" / "1.png").write_bytes(b"x")
    (album_dir / "第1话 测试" / "2.png").write_bytes(b"x")
    album = library.Album(id="1", name="测试本子", title="t", dir="测试本子", chapters=["第1话 测试"])

    original = get_download_dir()
    try:
        set_download_dir(old_base)
        problems = storage.move_download_dir(new_base, [album])
        check(not problems, f"无错误: {problems}")
        check((new_base / "测试本子" / "第1话 测试" / "1.png").is_file(), "文件已移动到新位置")
        check(not (old_base / "测试本子").exists(), "旧位置已清空")
        check(get_download_dir().resolve() == new_base.resolve(), "option.yml 已更新")
        # 再次移动回旧位置（目标已存在同名文件夹时合并）
        set_download_dir(old_base)
        storage.move_download_dir(new_base, [album])
        check((new_base / "测试本子" / "第1话 测试" / "2.png").is_file(), "合并移动成功")
    finally:
        set_download_dir(original)
        shutil.rmtree(tmp, ignore_errors=True)
    check(get_download_dir() == original, "option.yml 已恢复")


if __name__ == "__main__":
    test_natural_sort()
    test_ids()
    test_album_listing()
    test_rebuild_from_disk()
    test_download_dir_paths()
    test_export_shelf([
        library.Album(id="1493634", name="测试本子", title="测试本子", dir="测试本子"),
        library.Album(id="local-abc", name="本地本子", title="本地本子", dir="本地本子"),
    ])
    test_export_7z()
    test_move_download_dir()
    print("\n全部通过")
