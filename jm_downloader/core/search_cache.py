"""搜索页缓存：车牌号 → (本子名, 封面)。

搜索页不会去禁漫官网搜索，只按车牌号查询：第一次查某个车牌时，通过下载逻辑
获取本子名并下载第一页图片作为封面，保存到这里；之后再查同一车牌就直接用缓存。
「设置 → 清除缓存」清掉的也是这里（不会动下载目录里的本子）。
"""

from __future__ import annotations

import json
import threading
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from jm_downloader.core.files import make_thumbnail
from jm_downloader.paths import SEARCH_CACHE_DIR

_lock = threading.Lock()


@dataclass
class SearchEntry:
    album_id: str
    name: str          # 本子文件夹名
    title: str         # 网站原始标题
    chapter_count: int = 1
    page_count: int = 0
    has_cover: bool = False
    cached_at: str = ""

    @property
    def jm_id(self) -> str:
        return f"JM{self.album_id}"


def _meta_path(album_id: str) -> Path:
    return SEARCH_CACHE_DIR / f"{album_id}.json"


def _cover_path(album_id: str) -> Path:
    return SEARCH_CACHE_DIR / f"{album_id}.jpg"


def cover_file(album_id: str) -> Path:
    return _cover_path(album_id)


def get(album_id: str) -> SearchEntry | None:
    with _lock:
        meta = _meta_path(album_id)
        if not meta.is_file():
            return None
        try:
            data = json.loads(meta.read_text("utf-8"))
        except (OSError, ValueError):
            return None
    data.pop("jm_id", None)
    entry = SearchEntry(**{k: v for k, v in data.items() if k in SearchEntry.__dataclass_fields__})
    entry.album_id = album_id
    entry.has_cover = _cover_path(album_id).is_file()
    return entry


def put(album_id: str, name: str, title: str, cover_src: Path | None,
        chapter_count: int = 1, page_count: int = 0) -> SearchEntry:
    """写入一条缓存。cover_src 为 None 或转换失败时只缓存文字信息。"""
    with _lock:
        SEARCH_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        has_cover = False
        if cover_src is not None and cover_src.is_file():
            try:
                has_cover = make_thumbnail(cover_src, _cover_path(album_id))
            finally:
                try:
                    cover_src.unlink()
                except OSError:
                    pass
        entry = SearchEntry(
            album_id=album_id,
            name=name,
            title=title,
            chapter_count=chapter_count,
            page_count=page_count,
            has_cover=has_cover,
            cached_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        )
        _meta_path(album_id).write_text(json.dumps(asdict(entry), ensure_ascii=False, indent=2), "utf-8")
        return entry


def cached_ids() -> list[str]:
    with _lock:
        if not SEARCH_CACHE_DIR.is_dir():
            return []
        return sorted({p.stem for p in SEARCH_CACHE_DIR.glob("*.json")})


def cache_size_bytes() -> int:
    total = 0
    if not SEARCH_CACHE_DIR.is_dir():
        return 0
    for p in SEARCH_CACHE_DIR.iterdir():
        try:
            if p.is_file():
                total += p.stat().st_size
        except OSError:
            continue
    return total


def clear() -> int:
    """删除全部搜索缓存（仅限 data/cache 目录内的文件），返回删除的文件数。"""
    removed = 0
    with _lock:
        for p in SEARCH_CACHE_DIR.glob("*"):
            try:
                if p.is_file():
                    p.unlink()
                    removed += 1
            except OSError:
                continue
    return removed
