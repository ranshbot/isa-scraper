"""SQLite database operations for ISA scraper."""
import sqlite3
from pathlib import Path
from typing import Optional


CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS publications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT UNIQUE NOT NULL,
    title TEXT,
    pub_date TEXT,
    category TEXT,
    pub_type TEXT,
    source_page TEXT,
    file_path TEXT,
    file_hash_sha256 TEXT,
    content_type TEXT,
    file_size INTEGER,
    scraped_at TEXT DEFAULT (datetime('now')),
    UNIQUE(file_hash_sha256)
);
"""


class Database:
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute(CREATE_TABLE)
        self.conn.commit()

    def close(self):
        self.conn.close()

    def url_exists(self, url: str) -> bool:
        row = self.conn.execute("SELECT 1 FROM publications WHERE url = ?", (url,)).fetchone()
        return row is not None

    def hash_exists(self, file_hash: str) -> Optional[str]:
        """Returns file_path if hash exists, else None."""
        row = self.conn.execute(
            "SELECT file_path FROM publications WHERE file_hash_sha256 = ?", (file_hash,)
        ).fetchone()
        return row["file_path"] if row else None

    def insert(self, **kwargs) -> bool:
        """Insert a publication. Returns True if inserted, False if duplicate."""
        cols = ", ".join(kwargs.keys())
        placeholders = ", ".join(["?"] * len(kwargs))
        try:
            self.conn.execute(
                f"INSERT INTO publications ({cols}) VALUES ({placeholders})",
                list(kwargs.values()),
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM publications").fetchone()[0]

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()
