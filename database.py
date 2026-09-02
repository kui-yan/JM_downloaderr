import sqlite3
from datetime import date

DB_PATH = "library.db"

def init_db():
    conn = sqlite3.connect(DB_PATH)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS albums (
            id TEXT PRIMARY KEY,
            name TEXT,
            cover_path TEXT,
            added_at TEXT
        )
    """)
    conn.commit()
    conn.close()

def add_album(album_id, name, cover_path):
    conn = sqlite3.connect(DB_PATH)
    conn.execute(
        "INSERT OR REPLACE INTO albums VALUES (?, ?, ?, ?)",
        (album_id, name, cover_path, str(date.today()))
    )
    conn.commit()
    conn.close()

def list_all():
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, name, cover_path FROM albums ORDER BY added_at DESC").fetchall()
    conn.close()
    return rows

def search(keyword):
    conn = sqlite3.connect(DB_PATH)
    rows = conn.execute("SELECT id, name FROM albums WHERE name LIKE ?", (f"%{keyword}%",)).fetchall()
    conn.close()
    return rows