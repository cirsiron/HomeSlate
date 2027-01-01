from __future__ import annotations

import json
from datetime import date, timedelta
from typing import Any

from app.database import Database
from app.services.events import EventBroker
from app.time_utils import local_date, now_local

MEAL_PLAN_KEY = "plugin_meal_plan"


class MealPlanService:
    """Stores a lightweight 7-day / weekday dinner plan in app_settings."""

    def __init__(self, database: Database, broker: EventBroker) -> None:
        self.database = database
        self.broker = broker

    def _read_all(self) -> dict[str, str]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (MEAL_PLAN_KEY,),
            ).fetchone()
        if row is None:
            return {}
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, dict):
                return {str(k): str(v).strip() for k, v in raw.items() if str(v).strip()}
        except Exception:
            pass
        return {}

    def _write_all(self, data: dict[str, str]) -> None:
        # Keep only recent/future 30 days to prevent unbounded growth
        cutoff = (local_date(now_local()) - timedelta(days=14)).isoformat()
        cleaned = {
            k: v.strip()[:100]
            for k, v in data.items()
            if v.strip() and k >= cutoff
        }
        encoded = json.dumps(cleaned, ensure_ascii=False)
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (MEAL_PLAN_KEY, encoded),
            )
        self.broker.publish("plugins_changed", plugin_id="meal-plan")

    def get_week(self, start: date | None = None) -> list[dict[str, str]]:
        base = start or local_date(now_local())
        stored = self._read_all()
        return [
            {
                "date": (base + timedelta(days=offset)).isoformat(),
                "meal": stored.get((base + timedelta(days=offset)).isoformat(), ""),
            }
            for offset in range(7)
        ]

    def set_meals(self, entries: list[dict[str, str]]) -> list[dict[str, str]]:
        current = self._read_all()
        for entry in entries:
            day_key = str(entry.get("date") or "").strip()[:10]
            meal = str(entry.get("meal") or "").strip()[:100]
            if not day_key:
                continue
            if meal:
                current[day_key] = meal
            else:
                current.pop(day_key, None)
        self._write_all(current)
        return self.get_week()

    def today_meal(self, today: date | None = None) -> str | None:
        key = (today or local_date(now_local())).isoformat()
        meal = self._read_all().get(key)
        return meal or None
