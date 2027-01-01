from __future__ import annotations

import json
import uuid
from typing import Any

from app.database import Database
from app.services.events import EventBroker
from app.time_utils import local_date, now_local

KID_CHORES_KEY = "plugin_kid_chores"


class KidChoresService:
    """Opt-in kid routine/chore tracker with star counts stored in app_settings."""

    def __init__(self, database: Database, broker: EventBroker) -> None:
        self.database = database
        self.broker = broker

    def _default_state(self) -> dict[str, Any]:
        return {
            "stars_total": 0,
            "last_reset_date": local_date(now_local()).isoformat(),
            "chores": [],
        }

    def _read(self) -> dict[str, Any]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (KID_CHORES_KEY,),
            ).fetchone()
        state = self._default_state()
        if row is not None:
            try:
                raw = json.loads(row["value"])
                if isinstance(raw, dict):
                    state = {
                        "stars_total": max(0, int(raw.get("stars_total") or 0)),
                        "last_reset_date": str(raw.get("last_reset_date") or ""),
                        "chores": list(raw.get("chores") or []),
                    }
            except Exception:
                pass
        today_str = local_date(now_local()).isoformat()
        if state["last_reset_date"] != today_str:
            for chore in state["chores"]:
                chore["done_today"] = False
            state["last_reset_date"] = today_str
            self._write(state, publish=False)
        return state

    def _write(self, state: dict[str, Any], *, publish: bool = True) -> None:
        encoded = json.dumps(state, ensure_ascii=False)
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (KID_CHORES_KEY, encoded),
            )
        if publish:
            self.broker.publish("plugins_changed", plugin_id="kid-chores")

    def get_state(self) -> dict[str, Any]:
        return self._read()

    def add_chore(self, *, title: str, assignee: str = "", stars: int = 1) -> dict[str, Any]:
        cleaned = title.strip()[:80]
        if not cleaned:
            raise ValueError("任务标题不能为空")
        state = self._read()
        chore = {
            "id": uuid.uuid4().hex[:10],
            "title": cleaned,
            "assignee": assignee.strip()[:30],
            "stars": max(1, min(10, int(stars))),
            "done_today": False,
        }
        state["chores"].append(chore)
        self._write(state)
        return state

    def toggle_chore(self, chore_id: str) -> dict[str, Any]:
        state = self._read()
        found = False
        for chore in state["chores"]:
            if chore.get("id") == chore_id:
                found = True
                was_done = bool(chore.get("done_today"))
                chore["done_today"] = not was_done
                pts = max(1, int(chore.get("stars") or 1))
                if not was_done:
                    state["stars_total"] = int(state.get("stars_total") or 0) + pts
                else:
                    state["stars_total"] = max(0, int(state.get("stars_total") or 0) - pts)
                break
        if not found:
            raise KeyError(chore_id)
        self._write(state)
        return state

    def delete_chore(self, chore_id: str) -> dict[str, Any]:
        state = self._read()
        before = len(state["chores"])
        state["chores"] = [c for c in state["chores"] if c.get("id") != chore_id]
        if len(state["chores"]) == before:
            raise KeyError(chore_id)
        self._write(state)
        return state

    def reset_stars(self) -> dict[str, Any]:
        state = self._read()
        state["stars_total"] = 0
        self._write(state)
        return state
