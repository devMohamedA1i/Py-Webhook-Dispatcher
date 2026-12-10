"""SQLite delivery store for outbound webhooks."""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS deliveries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    url TEXT NOT NULL,
    event TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    attempts INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 5,
    response_status INTEGER,
    last_error TEXT NOT NULL DEFAULT '',
    next_attempt_at REAL NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
)
"""


class DeliveryStore:
    def __init__(self, path=":memory:"):
        self.path = str(path)
        self._lock = threading.Lock()
        self._memory = None
        if self.path == ":memory:":
            self._memory = sqlite3.connect(self.path, check_same_thread=False)
            self._memory.row_factory = sqlite3.Row
        conn = self._conn()
        conn.execute(SCHEMA)
        conn.commit()
        if self._memory is None:
            conn.close()

    def _conn(self):
        if self._memory is not None:
            return self._memory
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def enqueue(self, url, event, payload, max_attempts=5, now=None):
        now = time.time() if now is None else float(now)
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                "INSERT INTO deliveries("
                "url,event,payload,max_attempts,next_attempt_at,created_at,updated_at"
                ") VALUES(?,?,?,?,?,?,?)",
                (
                    url,
                    event,
                    json.dumps(payload, sort_keys=True),
                    int(max_attempts),
                    now,
                    now,
                    now,
                ),
            )
            return cur.lastrowid

    def due(self, limit=20, now=None):
        now = time.time() if now is None else float(now)
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM deliveries "
                "WHERE status='pending' AND next_attempt_at<=? "
                "ORDER BY id LIMIT ?",
                (now, int(limit)),
            ).fetchall()
        return [dict(r) for r in rows]

    def mark_attempt(self, delivery_id, status, response_status, error, next_attempt_at, now=None):
        now = time.time() if now is None else float(now)
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE deliveries SET status=?, attempts=attempts+1, "
                "response_status=?, last_error=?, next_attempt_at=?, "
                "updated_at=? WHERE id=?",
                (status, response_status, error, next_attempt_at, now, delivery_id),
            )

    def get(self, delivery_id):
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM deliveries WHERE id=?", (delivery_id,)).fetchone()
        return dict(row) if row else None

    def stats(self):
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT status, COUNT(*) n FROM deliveries GROUP BY status"
            ).fetchall()
        return {r["status"]: r["n"] for r in rows}
