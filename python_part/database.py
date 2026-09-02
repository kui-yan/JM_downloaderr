import sqlite3
import threading
from datetime import date

from app_paths import DB_FILE

# 多线程（下载线程 + FastAPI 主线程）写 SQLite 需要锁，避免 "database is locked" 报错
_db_lock = threading.Lock()


def init_db() -> None:
    """创建表结构。模块加载时自动调用一次。"""
    with _db_lock:
        conn = sqlite3.connect(DB_FILE)
        try:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS albums (
                    id TEXT PRIMARY KEY,
                    name TEXT,
                    cover_path TEXT,
                    added_at TEXT
                )
            """)
            conn.commit()
        finally:
            conn.close()


def add_album(album_id: str, name: str, cover_path: str | None) -> None:
    with _db_lock:
        conn = sqlite3.connect(DB_FILE)
        try:
            conn.execute(
                "INSERT OR REPLACE INTO albums VALUES (?, ?, ?, ?)",
                (album_id, name, cover_path, str(date.today())),
            )
            conn.commit()
        finally:
            conn.close()


def list_all() -> list[dict]:
    with _db_lock:
        conn = sqlite3.connect(DB_FILE)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, name, cover_path, added_at FROM albums ORDER BY added_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


def search(keyword: str) -> list[dict]:
    with _db_lock:
        conn = sqlite3.connect(DB_FILE)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT id, name, cover_path, added_at FROM albums WHERE name LIKE ? ORDER BY added_at DESC",
                (f"%{keyword}%",),
            ).fetchall()
            return [dict(r) for r in rows]
        finally:
            conn.close()


# 模块一被 import 就自动建表，不会出现"调用时表还没建"的问题
init_db()
