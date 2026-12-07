"""仓库（SQLite）：记录已下载本子的元信息。

仓库中的一个条目 = 一个本子（按车牌号唯一）。
图片本身保存在下载目录里由 jmcomic 创建的文件夹中，这里只记录它们的相对路径，
这样「修改下载位置」时只需要搬文件夹、不用改数据库。
"""

from __future__ import annotations

import json
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from jm_downloader.paths import DB_FILE

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS albums (
    id            TEXT PRIMARY KEY,   -- 车牌号（纯数字，不含 JM 前缀）
    name          TEXT NOT NULL,      -- 本子文件夹名（仓库页显示的名字）
    title         TEXT NOT NULL,      -- 网站上的原始标题
    dir           TEXT NOT NULL,      -- 本子文件夹（相对下载根目录，'.' 表示就是根目录）
    chapters      TEXT NOT NULL,      -- JSON 数组：各章节文件夹（相对 dir，按顺序）
    chapter_count INTEGER NOT NULL DEFAULT 1,
    page_count    INTEGER NOT NULL DEFAULT 0,
    cover_path    TEXT,               -- 缩略图（data/covers/{id}.jpg）
    added_at      TEXT NOT NULL
)
"""


@dataclass
class Album:
    id: str
    name: str
    title: str
    dir: str
    chapters: list[str] = field(default_factory=list)
    chapter_count: int = 1
    page_count: int = 0
    cover_path: str | None = None
    added_at: str = ""

    @property
    def jm_id(self) -> str:
        """带 JM 前缀的车牌号，用于显示。"""
        return f"JM{self.id}"

    def album_dir(self, base_dir: Path) -> Path:
        return base_dir if self.dir in ("", ".") else base_dir / self.dir

    def chapter_dirs(self, base_dir: Path) -> list[Path]:
        """按顺序返回所有章节文件夹。单章本子返回 [本子文件夹]。"""
        root = self.album_dir(base_dir)
        if not self.chapters:
            return [root]
        return [root / ch for ch in self.chapters]


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_FILE, timeout=10)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _lock:
        DB_FILE.parent.mkdir(parents=True, exist_ok=True)
        conn = _connect()
        try:
            conn.executescript(SCHEMA)
            conn.commit()
        finally:
            conn.close()


def _row_to_album(row: sqlite3.Row) -> Album:
    try:
        chapters = json.loads(row["chapters"] or "[]")
    except ValueError:
        chapters = []
    return Album(
        id=row["id"],
        name=row["name"],
        title=row["title"],
        dir=row["dir"],
        chapters=[str(c) for c in chapters],
        chapter_count=row["chapter_count"],
        page_count=row["page_count"],
        cover_path=row["cover_path"],
        added_at=row["added_at"],
    )


def upsert_album(album: Album) -> None:
    """新增或更新一个本子；重复下载时保留最初的添加时间。"""
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with _lock:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO albums (id, name, title, dir, chapters, chapter_count, page_count, cover_path, added_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    name = excluded.name,
                    title = excluded.title,
                    dir = excluded.dir,
                    chapters = excluded.chapters,
                    chapter_count = excluded.chapter_count,
                    page_count = excluded.page_count,
                    cover_path = excluded.cover_path
                """,
                (
                    album.id,
                    album.name,
                    album.title,
                    album.dir,
                    json.dumps(album.chapters, ensure_ascii=False),
                    album.chapter_count,
                    album.page_count,
                    album.cover_path,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()


def get_album(album_id: str) -> Album | None:
    with _lock:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM albums WHERE id = ?", (album_id,)).fetchone()
        finally:
            conn.close()
    return _row_to_album(row) if row else None


def list_albums() -> list[Album]:
    with _lock:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM albums ORDER BY added_at DESC, id DESC").fetchall()
        finally:
            conn.close()
    return [_row_to_album(r) for r in rows]


def remove_album(album_id: str) -> None:
    """仅移除仓库记录，不删除下载目录里的文件。"""
    with _lock:
        conn = _connect()
        try:
            conn.execute("DELETE FROM albums WHERE id = ?", (album_id,))
            conn.commit()
        finally:
            conn.close()


def count_albums() -> int:
    with _lock:
        conn = _connect()
        try:
            return int(conn.execute("SELECT COUNT(*) FROM albums").fetchone()[0])
        finally:
            conn.close()


# 模块被 import 时自动建表
init_db()
