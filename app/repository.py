from __future__ import annotations

import sqlite3
from typing import Any

from app.database import Database

ITEM_COLUMNS = (
    "id",
    "type",
    "title",
    "due_at",
    "remind_at",
    "recurrence_type",
    "recurrence_val",
    "is_lunar",
    "countdown_mode",
    "remind_before_days",
    "status",
    "source_raw",
    "created_at",
    "updated_at",
    "completed_at",
    "archived_at",
    "remind_notified_at",
)


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class ItemRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, item_id: str) -> dict[str, Any] | None:
        with self.database.connection() as conn:
            row = conn.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        return row_to_dict(row)

    def list_items(
        self,
        *,
        status: str | None = None,
        include_done: bool = False,
        include_archived: bool = False,
        item_type: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if status is not None:
            clauses.append("status = ?")
            params.append(status)
        else:
            allowed = ["active"]
            if include_done:
                allowed.append("done")
            if include_archived:
                allowed.append("archived")
            placeholders = ",".join("?" for _ in allowed)
            clauses.append(f"status IN ({placeholders})")
            params.extend(allowed)
        if item_type is not None:
            clauses.append("type = ?")
            params.append(item_type)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM items {where} ORDER BY created_at ASC"
        with self.database.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def insert(self, data: dict[str, Any]) -> dict[str, Any]:
        columns = [column for column in ITEM_COLUMNS if column in data]
        placeholders = ",".join("?" for _ in columns)
        sql = f"INSERT INTO items ({','.join(columns)}) VALUES ({placeholders})"
        with self.database.connection() as conn:
            conn.execute(sql, [data[column] for column in columns])
        return data

    def restore_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        columns = [column for column in ITEM_COLUMNS if column in snapshot]
        placeholders = ",".join("?" for _ in columns)
        sql = f"INSERT OR REPLACE INTO items ({','.join(columns)}) VALUES ({placeholders})"
        with self.database.connection() as conn:
            conn.execute(sql, [snapshot[column] for column in columns])
        return snapshot

    def update(self, item_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        allowed = set(ITEM_COLUMNS) - {"id", "created_at"}
        fields = {key: value for key, value in changes.items() if key in allowed}
        if not fields:
            return self.get(item_id)
        assignments = ", ".join(f"{key} = ?" for key in fields)
        params = [*fields.values(), item_id]
        with self.database.connection() as conn:
            cursor = conn.execute(
                f"UPDATE items SET {assignments} WHERE id = ?",
                params,
            )
            if cursor.rowcount == 0:
                return None
        return self.get(item_id)

    def delete(self, item_id: str) -> bool:
        with self.database.connection() as conn:
            cursor = conn.execute("DELETE FROM items WHERE id = ?", (item_id,))
            return cursor.rowcount > 0

    def count_active(self) -> int:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count FROM items WHERE status = 'active'"
            ).fetchone()
        return int(row["count"]) if row else 0

