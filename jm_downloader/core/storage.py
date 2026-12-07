"""下载目录迁移与缓存清理。"""

from __future__ import annotations

import logging
import shutil
from pathlib import Path
from typing import Callable

from jm_downloader.core import search_cache
from jm_downloader.core.files import is_subdirectory
from jm_downloader.core.library import Album
from jm_downloader.core.settings import get_download_dir, set_download_dir

log = logging.getLogger("storage")

MoveCallback = Callable[[str, str], None]   # (当前正在搬的本子名, 状态文本)


class MoveError(Exception):
    pass


def _merge_move(src: Path, dst: Path) -> None:
    """把 src 移动到 dst；若 dst 已存在，则把 src 里的内容合并进去（同名文件视为同一文件）。"""
    if not dst.exists():
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(src), str(dst))
        return
    if src.is_dir():
        for child in list(src.iterdir()):
            _merge_move(child, dst / child.name)
        try:
            src.rmdir()
        except OSError:
            pass
    else:
        shutil.move(str(src), str(dst))


def album_root_dirs(album: Album) -> list[str]:
    """
    该本子在下载根目录下占据的顶层文件夹（相对路径）。

    正常情况下一个本子只有一个文件夹；若用户把 dir_rule 改成了 Bd_Ptitle 这种
    「每章一个平级文件夹」的规则，则每章各算一个。
    """
    if album.dir in ("", "."):
        return [c for c in album.chapters if c and not c.startswith(("/", "\\"))]
    return [album.dir]


def move_download_dir(new_base: Path, albums: list[Album],
                      on_progress: MoveCallback | None = None) -> list[str]:
    """
    修改下载位置：把所有已下载本子的文件夹搬到新目录，并写入 option.yml。

    :returns: 搬迁过程中出现的问题描述（为空表示全部成功）
    """
    old_base = get_download_dir()
    new_base = Path(new_base)
    problems: list[str] = []

    if is_subdirectory(new_base, old_base):
        raise MoveError("新位置不能在当前下载目录的内部")
    try:
        new_base.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise MoveError(f"无法创建新目录: {e}") from e

    total = max(1, len(albums))
    for index, album in enumerate(albums, start=1):
        label = f"({index}/{total}) {album.name}"
        if on_progress:
            on_progress(album.name, label)
        for rel in album_root_dirs(album):
            src = old_base / rel
            if not src.exists():
                continue
            try:
                _merge_move(src, new_base / rel)
            except (OSError, shutil.Error) as e:
                problems.append(f"{album.name}: {e}")
                log.warning("移动 %s 失败: %s", src, e)

    set_download_dir(new_base)
    return problems


def clear_cache() -> int:
    """清除软件自身缓存（搜索页的封面和本子名缓存），返回删除的文件数。"""
    return search_cache.clear()
