"""仓库（SQLite）：记录已下载本子的元信息。

仓库中的一个条目 = 一个本子（按车牌号唯一）。
图片本身保存在下载目录里由 jmcomic 创建的文件夹中，这里只记录它们的相对路径，
这样「修改下载位置」时只需要搬文件夹、不用改数据库。
"""

from __future__ import annotations

import json
import hashlib
import sqlite3
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from jm_downloader.paths import COVERS_DIR, DB_FILE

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
        """带 JM 前缀的车牌号，用于显示；本地本子（拿不到车牌号）返回「本地」。"""
        return f"JM{self.id}" if self.id.isdigit() else "本地"

    @property
    def is_local(self) -> bool:
        """是否为「只有文件夹、没有车牌号」的本地本子（例如手动放进下载目录的）。"""
        return not self.id.isdigit()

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


# ---------------- 本子文件夹自带的元数据（album.json） ----------------

META_FILENAME = "album.json"


def read_album_meta(album_dir: Path) -> dict:
    """读取本子文件夹里的 album.json；不存在或损坏时返回空 dict。"""
    path = Path(album_dir) / META_FILENAME
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text("utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write_album_meta(album_dir: Path, album: Album) -> Path:
    """把本子的车牌号与章节结构写进本子文件夹，方便换设备后重建仓库。"""
    path = Path(album_dir) / META_FILENAME
    data = {
        "id": album.id,
        "name": album.name,
        "title": album.title,
        "dir": album.dir,
        "chapters": list(album.chapters),
        "chapter_count": album.chapter_count,
        "page_count": album.page_count,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf-8")
    tmp.replace(path)
    return path


def _local_album_id(folder_name: str) -> str:
    """没有车牌号的本地本子：用文件夹名的哈希生成一个稳定的 id。"""
    digest = hashlib.sha1(folder_name.encode("utf-8")).hexdigest()[:12]
    return f"local-{digest}"


def clear_albums() -> int:
    """清空仓库记录（不删除下载目录里的文件），返回清掉的条数。"""
    with _lock:
        conn = _connect()
        try:
            count = int(conn.execute("SELECT COUNT(*) FROM albums").fetchone()[0])
            conn.execute("DELETE FROM albums")
            conn.commit()
        finally:
            conn.close()
    return count


def rebuild_from_disk(base_dir: Path, skip_names: set[str] | None = None) -> int:
    """
    扫描下载目录，把磁盘上的本子文件夹重新登记进仓库。

    - 每个一级子文件夹视作一个本子；
    - 优先读取文件夹里的 album.json（车牌号、标题、章节结构）；
    - 没有元数据时按文件夹名生成「本地」条目，章节结构从磁盘推断；
    - 空文件夹（没有图片）自动跳过。

    :returns: 成功登记的本子数量
    """
    from jm_downloader.core.files import list_album_pages, make_thumbnail, scan_album_folder

    base = Path(base_dir)
    base.mkdir(parents=True, exist_ok=True)
    skip = set(skip_names or ())
    count = 0
    for entry in sorted(base.iterdir(), key=lambda p: p.name):
        if not entry.is_dir() or entry.name.startswith(".") or entry.name in skip:
            continue
        meta = read_album_meta(entry)
        chapters, page_count = scan_album_folder(entry)
        if page_count == 0:
            continue
        album_id = str(meta.get("id") or "").strip() or _local_album_id(entry.name)
        meta_chapters = meta.get("chapters")
        if isinstance(meta_chapters, list) and meta_chapters:
            chapters = [str(ch) for ch in meta_chapters]
        chapters = [ch for ch in chapters if ch and ch != "."]
        if len(chapters) <= 1:
            chapters = []

        first_page = None
        for page in list_album_pages(base, entry, chapters):
            if page.is_file():
                first_page = page
                break
        cover_path = COVERS_DIR / f"{album_id}.jpg"
        if first_page is None or not make_thumbnail(first_page, cover_path):
            cover_path = None

        record = Album(
            id=album_id,
            name=entry.name,
            title=str(meta.get("title") or entry.name),
            dir=entry.name,
            chapters=chapters,
            chapter_count=max(1, len(chapters) or 1),
            page_count=page_count,
            cover_path=str(cover_path) if cover_path else None,
        )
        upsert_album(record)
        try:
            write_album_meta(entry, record)
        except OSError:
            pass
        count += 1
    return count


# 模块被 import 时自动建表
init_db()
