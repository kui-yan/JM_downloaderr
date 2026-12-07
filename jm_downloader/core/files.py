"""文件层面的工具：页面枚举与排序、缩略图、文件夹扫描。"""

from __future__ import annotations

import re
from pathlib import Path

from PIL import Image

IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".bmp"}

_DIGITS = re.compile(r"(\d+)")


def natural_key(name: str) -> list:
    """
    自然排序键：保证 "2.png" 排在 "10.png" 前面。

    jmcomic 下载下来的文件名可能是 "00001.png"（补零）也可能是 "1.png"（不补零），
    直接按字符串排序时后者会得到 1, 10, 11, ..., 2, 20, ... 的错误顺序，
    所以这里把文件名中的数字段转成整数再比较。
    """
    return [int(part) if part.isdigit() else part.lower() for part in _DIGITS.split(name)]


def is_image(path: Path) -> bool:
    return path.is_file() and path.suffix.lower() in IMAGE_SUFFIXES


def list_images(folder: Path) -> list[Path]:
    """列出文件夹（不递归）里的图片，按自然顺序排序。"""
    if not folder.is_dir():
        return []
    try:
        entries = list(folder.iterdir())
    except OSError:
        return []
    images = [p for p in entries if is_image(p)]
    images.sort(key=lambda p: natural_key(p.name))
    return images


def list_subfolders(folder: Path) -> list[Path]:
    """列出子文件夹，按自然顺序排序。"""
    if not folder.is_dir():
        return []
    try:
        subs = [p for p in folder.iterdir() if p.is_dir()]
    except OSError:
        return []
    subs.sort(key=lambda p: natural_key(p.name))
    return subs


def list_album_pages(base_dir: Path, album_dir: Path, chapters: list[str]) -> list[Path]:
    """
    按阅读顺序返回一个本子的所有页面文件。

    :param album_dir: 本子文件夹
    :param chapters: 章节子文件夹名（相对 album_dir，按顺序）；为空表示单章本子
    """
    if not album_dir.is_dir():
        return []
    if chapters:
        pages: list[Path] = []
        for ch in chapters:
            pages.extend(list_images(album_dir / ch))
        return pages
    top = list_images(album_dir)
    if top:
        return top
    # 兼容：数据库没有章节信息但磁盘上有子文件夹（例如手动放进去的本子）
    pages = []
    for sub in list_subfolders(album_dir):
        pages.extend(list_images(sub))
    return pages


def scan_album_folder(album_dir: Path) -> tuple[list[str], int]:
    """
    扫描磁盘上的本子文件夹，推断章节结构。

    :returns: (章节子文件夹名列表, 页面总数)。单章本子的章节列表为空。
    """
    if not album_dir.is_dir():
        return [], 0
    top = list_images(album_dir)
    if top:
        return [], len(top)
    chapters = []
    total = 0
    for sub in list_subfolders(album_dir):
        n = len(list_images(sub))
        if n:
            chapters.append(sub.name)
            total += n
    return chapters, total


def make_thumbnail(src: Path, dst: Path, max_width: int = 480) -> bool:
    """把图片等比缩小后保存为 JPEG 缩略图；失败时返回 False。"""
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        with Image.open(src) as im:
            im = im.convert("RGB")
            w, h = im.size
            if w > max_width:
                nh = max(1, round(h * max_width / w))
                im = im.resize((max_width, nh), Image.LANCZOS)
            tmp = dst.with_suffix(".tmp.jpg")
            im.save(tmp, format="JPEG", quality=85, optimize=True)
            tmp.replace(dst)
        return True
    except (OSError, ValueError):
        return False


def dir_size_bytes(path: Path) -> int:
    total = 0
    if not path.exists():
        return 0
    for p in path.rglob("*"):
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def is_subdirectory(child: Path, parent: Path) -> bool:
    """判断 child 是否位于 parent 内部（不含 parent 本身）。"""
    try:
        child_r = child.resolve()
        parent_r = parent.resolve()
    except OSError:
        return False
    return child_r != parent_r and parent_r in child_r.parents
