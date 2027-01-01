from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS items (
    id                      TEXT PRIMARY KEY,
    type                    TEXT NOT NULL,
    title                   TEXT NOT NULL,
    due_at                  DATETIME,
    remind_at               DATETIME,
    recurrence_type         TEXT NOT NULL DEFAULT 'none',
    recurrence_val          TEXT,
    is_lunar                INTEGER NOT NULL DEFAULT 0,
    countdown_mode          TEXT NOT NULL DEFAULT 'down',
    remind_before_days      INTEGER NOT NULL DEFAULT 0,
    keep_active_on_complete INTEGER NOT NULL DEFAULT 0,
    status                  TEXT NOT NULL DEFAULT 'active',
    source_raw              TEXT,
    source_image            TEXT,
    source_channel          TEXT,
    created_at              DATETIME NOT NULL,
    updated_at              DATETIME NOT NULL,
    completed_at            DATETIME,
    archived_at             DATETIME,
    remind_notified_at      DATETIME
);

CREATE INDEX IF NOT EXISTS idx_items_status ON items(status);
CREATE INDEX IF NOT EXISTS idx_items_due_at ON items(due_at);
CREATE INDEX IF NOT EXISTS idx_items_remind_at ON items(remind_at);

CREATE TABLE IF NOT EXISTS completion_logs (
    id           TEXT PRIMARY KEY,
    item_id      TEXT NOT NULL,
    item_title   TEXT NOT NULL,
    item_type    TEXT NOT NULL,
    completed_at DATETIME NOT NULL,
    source       TEXT NOT NULL DEFAULT 'tablet',
    reverted_at  DATETIME,
    note         TEXT
);

CREATE INDEX IF NOT EXISTS idx_completion_logs_at ON completion_logs(completed_at);
CREATE INDEX IF NOT EXISTS idx_completion_logs_item ON completion_logs(item_id);

CREATE TABLE IF NOT EXISTS app_settings (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS album_photos (
    id            TEXT PRIMARY KEY,
    digest        TEXT NOT NULL UNIQUE,
    filename      TEXT NOT NULL UNIQUE,
    original_name TEXT NOT NULL,
    imported_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS pending_actions (
    id             TEXT PRIMARY KEY,
    action_kind    TEXT NOT NULL,
    target_item_id TEXT,
    payload_json   TEXT NOT NULL,
    reasons_json   TEXT NOT NULL,
    risk_level     TEXT NOT NULL DEFAULT 'medium',
    source_raw     TEXT,
    source_image   TEXT,
    source_channel TEXT NOT NULL DEFAULT 'admin',
    status         TEXT NOT NULL DEFAULT 'pending',
    created_at     DATETIME NOT NULL,
    resolved_at    DATETIME
);

CREATE INDEX IF NOT EXISTS idx_pending_status ON pending_actions(status);
"""


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)

    def init(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.connection() as conn:
            conn.executescript(SCHEMA_SQL)
            columns = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(items)").fetchall()
            }
            if "keep_active_on_complete" not in columns:
                conn.execute(
                    "ALTER TABLE items ADD COLUMN keep_active_on_complete "
                    "INTEGER NOT NULL DEFAULT 0"
                )
            if "source_image" not in columns:
                conn.execute("ALTER TABLE items ADD COLUMN source_image TEXT")
            if "source_channel" not in columns:
                conn.execute("ALTER TABLE items ADD COLUMN source_channel TEXT")
        with sqlite3.connect(self.path) as conn:
            conn.execute("PRAGMA journal_mode=WAL")

    @contextmanager
    def connection(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def backup(self, destination: Path | str) -> Path:
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self.path) as source, sqlite3.connect(destination) as target:
            source.backup(target)
        return destination

