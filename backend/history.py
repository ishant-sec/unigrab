"""SQLite persistent download history, search/filter/sort, and JSON/CSV export."""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .config import DATA_DIR


class HistoryStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = (db_path or (DATA_DIR / "history.db")).resolve()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS downloads (
                    id TEXT PRIMARY KEY,
                    filename TEXT NOT NULL DEFAULT '',
                    platform TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'video',
                    quality TEXT NOT NULL DEFAULT '720',
                    file_format TEXT NOT NULL DEFAULT 'mp4',
                    title TEXT NOT NULL DEFAULT '',
                    thumbnail TEXT NOT NULL DEFAULT '',
                    file_size INTEGER NOT NULL DEFAULT 0,
                    downloaded_bytes INTEGER NOT NULL DEFAULT 0,
                    status TEXT NOT NULL DEFAULT 'queued',
                    progress REAL NOT NULL DEFAULT 0.0,
                    speed TEXT NOT NULL DEFAULT '0 B/s',
                    eta TEXT NOT NULL DEFAULT '--',
                    filepath TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    retries_left INTEGER NOT NULL DEFAULT 0,
                    requested_by TEXT NOT NULL DEFAULT '127.0.0.1',
                    created_at REAL NOT NULL,
                    completed_at REAL
                )
                """
            )
            try:
                conn.execute("ALTER TABLE downloads ADD COLUMN requested_by TEXT NOT NULL DEFAULT '127.0.0.1'")
            except Exception:
                pass
            conn.commit()

    def upsert(self, item: Dict[str, Any]) -> None:
        payload = {"requested_by": "127.0.0.1", **item}
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO downloads (
                    id, filename, platform, url, mode, quality, file_format, title,
                    thumbnail, file_size, downloaded_bytes, status, progress, speed,
                    eta, filepath, error, retries_left, requested_by, created_at, completed_at
                ) VALUES (
                    :id, :filename, :platform, :url, :mode, :quality, :file_format, :title,
                    :thumbnail, :file_size, :downloaded_bytes, :status, :progress, :speed,
                    :eta, :filepath, :error, :retries_left, :requested_by, :created_at, :completed_at
                )
                ON CONFLICT(id) DO UPDATE SET
                    filename=excluded.filename,
                    file_format=excluded.file_format,
                    title=excluded.title,
                    thumbnail=excluded.thumbnail,
                    file_size=excluded.file_size,
                    downloaded_bytes=excluded.downloaded_bytes,
                    status=excluded.status,
                    progress=excluded.progress,
                    speed=excluded.speed,
                    eta=excluded.eta,
                    filepath=excluded.filepath,
                    error=excluded.error,
                    retries_left=excluded.retries_left,
                    requested_by=excluded.requested_by,
                    completed_at=excluded.completed_at
                """,
                payload,
            )
            conn.commit()

    def list_items(
        self,
        status: Optional[str] = None,
        search: Optional[str] = None,
        sort: str = "newest",
        limit: int = 100,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if status and status != "all":
            clauses.append("LOWER(status) = ?")
            params.append(status.lower())
        if search:
            clauses.append("(LOWER(title) LIKE ? OR LOWER(filename) LIKE ? OR LOWER(platform) LIKE ?)")
            q = f"%{search.lower()}%"
            params.extend([q, q, q])
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        order = {
            "newest": "created_at DESC",
            "oldest": "created_at ASC",
            "largest": "file_size DESC",
            "name": "LOWER(filename) ASC",
        }.get(sort, "created_at DESC")

        with self._lock, self._connect() as conn:
            rows = conn.execute(
                f"SELECT * FROM downloads {where} ORDER BY {order} LIMIT ?",
                (*params, limit),
            ).fetchall()
            return [dict(r) for r in rows]

    def get(self, item_id: str) -> Optional[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            row = conn.execute("SELECT * FROM downloads WHERE id = ?", (item_id,)).fetchone()
            return dict(row) if row else None

    def delete(self, item_id: str) -> bool:
        with self._lock, self._connect() as conn:
            cur = conn.execute("DELETE FROM downloads WHERE id = ?", (item_id,))
            conn.commit()
            return cur.rowcount > 0

    def clear_inactive(self) -> int:
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM downloads WHERE status NOT IN ('queued', 'downloading', 'paused', 'processing')"
            )
            conn.commit()
            return cur.rowcount

    def prune_older_than(self, days: int) -> int:
        cutoff = time.time() - (days * 86400)
        with self._lock, self._connect() as conn:
            cur = conn.execute(
                "DELETE FROM downloads WHERE created_at < ? AND status IN ('completed', 'failed', 'cancelled')",
                (cutoff,),
            )
            conn.commit()
            return cur.rowcount

    def export_json(self) -> str:
        return json.dumps(self.list_items(limit=500), indent=2)

    def export_csv(self) -> str:
        items = self.list_items(limit=500)
        buf = io.StringIO()
        fields = ["id", "filename", "platform", "mode", "quality", "file_format", "file_size", "status", "progress", "filepath", "created_at", "completed_at"]
        writer = csv.DictWriter(buf, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in items:
            writer.writerow(row)
        return buf.getvalue()
