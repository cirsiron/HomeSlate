from __future__ import annotations

import hashlib
import shutil
import uuid
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import UploadFile

from app.config import Settings
from app.database import Database
from app.services.events import EventBroker
from app.time_utils import iso_datetime, now_local


MAX_PHOTO_BYTES = 20 * 1024 * 1024
MAX_PHOTO_COUNT = 500
ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}


class AlbumService:
    def __init__(
        self,
        settings: Settings,
        database: Database,
        broker: EventBroker,
    ) -> None:
        self.settings = settings
        self.database = database
        self.broker = broker
        self.album_dir = settings.album_dir

    @property
    def interval_seconds(self) -> int:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'album_interval_seconds'"
            ).fetchone()
        if row is None:
            return 10
        try:
            return max(3, min(3600, int(row["value"])))
        except (TypeError, ValueError):
            return 10

    def set_interval_seconds(self, value: int) -> int:
        normalized = max(3, min(3600, value))
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                ("album_interval_seconds", str(normalized)),
            )
        self.broker.publish("album_changed")
        return normalized

    def list_photos(self) -> list[dict[str, Any]]:
        with self.database.connection() as conn:
            rows = conn.execute(
                """
                SELECT id, original_name, imported_at
                FROM album_photos
                ORDER BY imported_at ASC, id ASC
                """
            ).fetchall()
        return [
            {
                "id": row["id"],
                "original_name": row["original_name"],
                "url": f"/api/album/photos/{row['id']}/file",
                "imported_at": row["imported_at"],
            }
            for row in rows
        ]

    def photo_path(self, photo_id: str) -> Path | None:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT filename FROM album_photos WHERE id = ?", (photo_id,)
            ).fetchone()
        if row is None:
            return None
        return self.album_dir / row["filename"]

    def import_files(self, files: list[UploadFile]) -> dict[str, int]:
        imported = 0
        skipped = 0
        self.album_dir.mkdir(parents=True, exist_ok=True)
        for file in files:
            suffix = Path(file.filename or "").suffix.lower()
            if suffix not in ALLOWED_SUFFIXES:
                skipped += 1
                continue
            content = file.file.read(MAX_PHOTO_BYTES + 1)
            if len(content) > MAX_PHOTO_BYTES:
                skipped += 1
                continue
            digest = hashlib.sha256(content).hexdigest()
            if self._photo_exists(digest) or self._count() >= MAX_PHOTO_COUNT:
                skipped += 1
                continue
            photo_id = uuid.uuid4().hex
            filename = f"{digest}{suffix}"
            destination = self.album_dir / filename
            if not destination.exists():
                with destination.open("wb") as output:
                    shutil.copyfileobj(BytesIO(content), output)
            self._insert(
                photo_id=photo_id,
                digest=digest,
                filename=filename,
                original_name=Path(file.filename or "photo").name,
                imported_at=iso_datetime(now_local()) or "",
            )
            imported += 1
        if imported:
            self.broker.publish("album_changed")
        return {"imported": imported, "skipped": skipped}

    def delete_photo(self, photo_id: str) -> bool:
        path = self.photo_path(photo_id)
        if path is None:
            return False
        with self.database.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM album_photos WHERE id = ?", (photo_id,)
            )
            deleted = cursor.rowcount > 0
        if deleted:
            path.unlink(missing_ok=True)
            self.broker.publish("album_changed")
        return deleted

    def _photo_exists(self, digest: str) -> bool:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT 1 FROM album_photos WHERE digest = ?", (digest,)
            ).fetchone()
        return row is not None

    def _count(self) -> int:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT COUNT(*) AS count FROM album_photos"
            ).fetchone()
        return int(row["count"]) if row else 0

    def _insert(
        self,
        *,
        photo_id: str,
        digest: str,
        filename: str,
        original_name: str,
        imported_at: str,
    ) -> None:
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO album_photos
                (id, digest, filename, original_name, imported_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (photo_id, digest, filename, original_name, imported_at),
            )
