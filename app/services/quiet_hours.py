from __future__ import annotations

import json
import time
from collections import deque
from datetime import datetime
from typing import Any

from app.database import Database
from app.services.events import EventBroker
from app.time_utils import now_local

QUIET_HOURS_KEY = "quiet_hours_config"

DEFAULT_QUIET_HOURS: dict[str, Any] = {
    "quiet_enabled": True,
    "quiet_start": "22:00",
    "quiet_end": "07:30",
    "nap_enabled": False,
    "nap_start": "13:00",
    "nap_end": "14:30",
    "max_tts_per_hour": 4,
    "daypart_focus_default": False,
}


def _to_minutes(hhmm: str) -> int | None:
    parts = str(hhmm or "").strip().split(":")
    if len(parts) != 2:
        return None
    try:
        hour, minute = int(parts[0]), int(parts[1])
    except ValueError:
        return None
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        return None
    return hour * 60 + minute


def _in_window(current_min: int, start_hhmm: str, end_hhmm: str) -> bool:
    start = _to_minutes(start_hhmm)
    end = _to_minutes(end_hhmm)
    if start is None or end is None or start == end:
        return False
    if start < end:
        return start <= current_min < end
    # Overnight window (e.g. 22:00 -> 07:30)
    return current_min >= start or current_min < end


class QuietHoursService:
    def __init__(self, database: Database, broker: EventBroker) -> None:
        self.database = database
        self.broker = broker
        self._tts_timestamps: deque[float] = deque(maxlen=200)

    def get_config(self) -> dict[str, Any]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (QUIET_HOURS_KEY,),
            ).fetchone()
        if row is None:
            return dict(DEFAULT_QUIET_HOURS)
        try:
            stored = json.loads(row["value"])
            if isinstance(stored, dict):
                return {**DEFAULT_QUIET_HOURS, **stored}
        except Exception:
            pass
        return dict(DEFAULT_QUIET_HOURS)

    def save_config(self, updates: dict[str, Any]) -> dict[str, Any]:
        current = self.get_config()
        merged = dict(current)
        for key in (
            "quiet_enabled",
            "nap_enabled",
            "daypart_focus_default",
        ):
            if key in updates and updates[key] is not None:
                merged[key] = bool(updates[key])
        for key in ("quiet_start", "quiet_end", "nap_start", "nap_end"):
            if key in updates and updates[key] is not None:
                val = str(updates[key]).strip()
                if _to_minutes(val) is None:
                    raise ValueError(f"无效的时间格式 {key}: {val}（应为 HH:MM）")
                merged[key] = val
        if "max_tts_per_hour" in updates and updates["max_tts_per_hour"] is not None:
            cap = int(updates["max_tts_per_hour"])
            if not 1 <= cap <= 30:
                raise ValueError("max_tts_per_hour 必须在 1-30 之间")
            merged["max_tts_per_hour"] = cap
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (QUIET_HOURS_KEY, json.dumps(merged, ensure_ascii=False)),
            )
        self.broker.publish("settings_changed", key=QUIET_HOURS_KEY)
        return self.get_state()

    def is_quiet_now(self, now: datetime | None = None) -> tuple[bool, str | None]:
        cfg = self.get_config()
        current = now or now_local()
        mins = current.hour * 60 + current.minute
        if cfg.get("quiet_enabled") and _in_window(mins, cfg["quiet_start"], cfg["quiet_end"]):
            return True, "night_quiet"
        if cfg.get("nap_enabled") and _in_window(mins, cfg["nap_start"], cfg["nap_end"]):
            return True, "nap_quiet"
        return False, None

    def _prune_tts(self, now_ts: float | None = None) -> int:
        ref = now_ts if now_ts is not None else time.time()
        cutoff = ref - 3600.0
        while self._tts_timestamps and self._tts_timestamps[0] < cutoff:
            self._tts_timestamps.popleft()
        return len(self._tts_timestamps)

    def can_send_tts(self, now: datetime | None = None) -> tuple[bool, str | None]:
        quiet, reason = self.is_quiet_now(now)
        if quiet:
            return False, reason
        cfg = self.get_config()
        cap = int(cfg.get("max_tts_per_hour") or 4)
        used = self._prune_tts()
        if used >= cap:
            return False, "hourly_cap"
        return True, None

    def record_tts_sent(self) -> None:
        self._tts_timestamps.append(time.time())

    def get_state(self, now: datetime | None = None) -> dict[str, Any]:
        cfg = self.get_config()
        quiet, reason = self.is_quiet_now(now)
        return {
            **cfg,
            "is_quiet_now": quiet,
            "quiet_reason": reason,
            "tts_sent_last_hour": self._prune_tts(),
        }
