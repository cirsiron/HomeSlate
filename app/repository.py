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
    "keep_active_on_complete",
    "status",
    "source_raw",
    "source_image",
    "source_channel",
    "created_at",
    "updated_at",
    "completed_at",
    "archived_at",
    "remind_notified_at",
)

LOG_COLUMNS = (
    "id",
    "item_id",
    "item_title",
    "item_type",
    "completed_at",
    "source",
    "reverted_at",
    "note",
)

PENDING_COLUMNS = (
    "id",
    "action_kind",
    "target_item_id",
    "payload_json",
    "reasons_json",
    "risk_level",
    "source_raw",
    "source_image",
    "source_channel",
    "status",
    "created_at",
    "resolved_at",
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

    def insert_log(self, data: dict[str, Any]) -> dict[str, Any]:
        columns = [column for column in LOG_COLUMNS if column in data]
        placeholders = ",".join("?" for _ in columns)
        sql = f"INSERT INTO completion_logs ({','.join(columns)}) VALUES ({placeholders})"
        with self.database.connection() as conn:
            conn.execute(sql, [data[column] for column in columns])
        return data

    def get_log(self, log_id: str) -> dict[str, Any] | None:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT * FROM completion_logs WHERE id = ?", (log_id,)
            ).fetchone()
        return row_to_dict(row)

    def update_log(self, log_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        allowed = set(LOG_COLUMNS) - {"id", "item_id", "item_title", "item_type"}
        fields = {key: value for key, value in changes.items() if key in allowed}
        if not fields:
            return self.get_log(log_id)
        assignments = ", ".join(f"{key} = ?" for key in fields)
        params = [*fields.values(), log_id]
        with self.database.connection() as conn:
            cursor = conn.execute(
                f"UPDATE completion_logs SET {assignments} WHERE id = ?",
                params,
            )
            if cursor.rowcount == 0:
                return None
        return self.get_log(log_id)

    def revert_log(self, log_id: str, reverted_at: str) -> dict[str, Any] | None:
        with self.database.connection() as conn:
            cursor = conn.execute(
                "UPDATE completion_logs SET reverted_at = ? "
                "WHERE id = ? AND reverted_at IS NULL",
                (reverted_at, log_id),
            )
            if cursor.rowcount == 0:
                return None
        return self.get_log(log_id)

    def delete_log(self, log_id: str) -> bool:
        with self.database.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM completion_logs WHERE id = ?", (log_id,)
            )
            return cursor.rowcount > 0

    def list_logs(
        self,
        *,
        item_id: str | None = None,
        include_reverted: bool = False,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        params: list[Any] = []
        if not include_reverted:
            clauses.append("reverted_at IS NULL")
        if item_id is not None:
            clauses.append("item_id = ?")
            params.append(item_id)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"SELECT * FROM completion_logs {where} ORDER BY completed_at DESC, id DESC"
        with self.database.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def latest_active_log_for_item(self, item_id: str) -> dict[str, Any] | None:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT * FROM completion_logs "
                "WHERE item_id = ? AND reverted_at IS NULL "
                "ORDER BY completed_at DESC, id DESC LIMIT 1",
                (item_id,),
            ).fetchone()
        return row_to_dict(row)

    # --- Pending review actions ---
    def insert_pending(self, data: dict[str, Any]) -> dict[str, Any]:
        columns = [column for column in PENDING_COLUMNS if column in data]
        placeholders = ",".join("?" for _ in columns)
        sql = f"INSERT INTO pending_actions ({','.join(columns)}) VALUES ({placeholders})"
        with self.database.connection() as conn:
            conn.execute(sql, [data[column] for column in columns])
        return data

    def get_pending(self, pending_id: str) -> dict[str, Any] | None:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT * FROM pending_actions WHERE id = ?", (pending_id,)
            ).fetchone()
        return row_to_dict(row)

    def list_pending(self, *, status: str | None = "pending") -> list[dict[str, Any]]:
        if status is not None:
            sql = "SELECT * FROM pending_actions WHERE status = ? ORDER BY created_at DESC"
            params: tuple[Any, ...] = (status,)
        else:
            sql = "SELECT * FROM pending_actions ORDER BY created_at DESC LIMIT 100"
            params = ()
        with self.database.connection() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(row) for row in rows]

    def count_pending(self) -> int:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count FROM pending_actions WHERE status = 'pending'"
            ).fetchone()
        return int(row["count"]) if row else 0

    def update_pending(self, pending_id: str, changes: dict[str, Any]) -> dict[str, Any] | None:
        allowed = set(PENDING_COLUMNS) - {"id", "created_at"}
        fields = {key: value for key, value in changes.items() if key in allowed}
        if not fields:
            return self.get_pending(pending_id)
        assignments = ", ".join(f"{key} = ?" for key in fields)
        params = [*fields.values(), pending_id]
        with self.database.connection() as conn:
            cursor = conn.execute(
                f"UPDATE pending_actions SET {assignments} WHERE id = ?",
                params,
            )
            if cursor.rowcount == 0:
                return None
        return self.get_pending(pending_id)

