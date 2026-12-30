"""SQLite local download history store for UniGrab."""

from __future__ import annotations

import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional


class HistoryStore:
    def __init__(self, db_path: Optional[Path] = None) -> None:
        self.db_path = db_path or (Path.home() / ".unigrab" / "history.db")
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS jobs (
                    id TEXT PRIMARY KEY,
                    url TEXT NOT NULL,
                    mode TEXT NOT NULL,
                    quality TEXT NOT NULL,
                    platform TEXT NOT NULL,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    progress REAL NOT NULL DEFAULT 0,
                    speed TEXT NOT NULL DEFAULT '0 B/s',
                    eta TEXT NOT NULL DEFAULT '--',
                    downloaded_bytes INTEGER NOT NULL DEFAULT 0,
                    total_bytes INTEGER NOT NULL DEFAULT 0,
                    filename TEXT NOT NULL DEFAULT '',
                    filepath TEXT NOT NULL DEFAULT '',
                    error TEXT NOT NULL DEFAULT '',
                    created_at REAL NOT NULL
                )
                """
            )
            conn.commit()

    def upsert_job(self, job: Dict[str, Any]) -> None:
        with self._lock, self._connect() as conn:
            conn.execute(
                """
                INSERT INTO jobs (
                    id, url, mode, quality, platform, title, status,
                    progress, speed, eta, downloaded_bytes, total_bytes,
                    filename, filepath, error, created_at
                ) VALUES (
                    :id, :url, :mode, :quality, :platform, :title, :status,
                    :progress, :speed, :eta, :downloaded_bytes, :total_bytes,
                    :filename, :filepath, :error, :created_at
                )
                ON CONFLICT(id) DO UPDATE SET
                    title=excluded.title,
                    status=excluded.status,
                    progress=excluded.progress,
                    speed=excluded.speed,
                    eta=excluded.eta,
                    downloaded_bytes=excluded.downloaded_bytes,
                    total_bytes=excluded.total_bytes,
                    filename=excluded.filename,
                    filepath=excluded.filepath,
                    error=excluded.error
                """,
                job,
            )
            conn.commit()

    def load_jobs(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self._lock, self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM jobs ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
            return [dict(r) for r in rows]

    def clear_inactive(self) -> None:
        with self._lock, self._connect() as conn:
            conn.execute("DELETE FROM jobs WHERE status NOT IN ('queued', 'downloading', 'paused')")
            conn.commit()
