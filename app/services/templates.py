from __future__ import annotations

import json
import uuid
from typing import Any

from app.database import Database
from app.schemas import HouseholdTemplates, RoutineTemplate
from app.services.events import EventBroker

TEMPLATES_SETTINGS_KEY = "household_templates"

DEFAULT_SHOPPING: list[str] = [
    "买生抽",
    "买鲜牛奶",
    "买鸡蛋",
    "买纸尿裤",
    "买垃圾袋",
    "买大米",
    "买抽纸",
    "买洗衣液",
]

DEFAULT_ROUTINES: list[dict[str, Any]] = [
    {
        "id": "water-filter",
        "title": "净水器换滤芯",
        "hint": "每 180 天",
        "type": "event",
        "recurrence_type": "interval_days",
        "recurrence_val": "180",
        "due_time": "10:00",
        "due_day_offset": 0,
        "keep_active_on_complete": False,
    },
    {
        "id": "ac-clean",
        "title": "空调清洗",
        "hint": "每 180 天",
        "type": "event",
        "recurrence_type": "interval_days",
        "recurrence_val": "180",
        "due_time": "10:00",
        "due_day_offset": 0,
        "keep_active_on_complete": False,
    },
    {
        "id": "utilities",
        "title": "水电燃气充值",
        "hint": "每月 1 日",
        "type": "event",
        "recurrence_type": "monthly",
        "recurrence_val": "1",
        "due_time": "09:00",
        "due_day_offset": 0,
        "keep_active_on_complete": False,
    },
    {
        "id": "pet-deworm",
        "title": "宠物驱虫",
        "hint": "每 30 天",
        "type": "event",
        "recurrence_type": "interval_days",
        "recurrence_val": "30",
        "due_time": "19:00",
        "due_day_offset": 0,
        "keep_active_on_complete": False,
    },
    {
        "id": "vaccine",
        "title": "儿保 / 疫苗接种",
        "hint": "明天 09:30 · 播报",
        "type": "event",
        "recurrence_type": "none",
        "due_time": "09:30",
        "remind_time": "08:30",
        "due_day_offset": 1,
        "keep_active_on_complete": False,
    },
    {
        "id": "car-insurance",
        "title": "车险续保与年检",
        "hint": "倒计时 · 提前 30 天",
        "type": "countdown",
        "recurrence_type": "yearly",
        "countdown_mode": "down",
        "remind_before_days": 30,
        "keep_active_on_complete": False,
    },
    {
        "id": "elder-med",
        "title": "老人降压药",
        "hint": "每天 · 08:00 播报",
        "type": "event",
        "recurrence_type": "daily",
        "due_time": "08:00",
        "remind_time": "08:00",
        "due_day_offset": 0,
        "keep_active_on_complete": False,
    },
    {
        "id": "baby-feed",
        "title": "宝宝喂奶",
        "hint": "每天 · 多次计次",
        "type": "event",
        "recurrence_type": "daily",
        "due_time": "07:00",
        "due_day_offset": 0,
        "keep_active_on_complete": True,
    },
]


def default_templates() -> HouseholdTemplates:
    return HouseholdTemplates(
        shopping=list(DEFAULT_SHOPPING),
        routines=[RoutineTemplate(**item) for item in DEFAULT_ROUTINES],
        is_custom=False,
    )


class TemplateService:
    def __init__(self, database: Database, broker: EventBroker) -> None:
        self.database = database
        self.broker = broker

    def get(self) -> HouseholdTemplates:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?",
                (TEMPLATES_SETTINGS_KEY,),
            ).fetchone()
        if row is None:
            return default_templates()
        try:
            raw = json.loads(row["value"])
            parsed = HouseholdTemplates(**raw)
            return parsed.model_copy(update={"is_custom": True})
        except Exception:
            return default_templates()

    def save(self, payload: HouseholdTemplates) -> HouseholdTemplates:
        normalized_routines: list[RoutineTemplate] = []
        seen_ids: set[str] = set()
        for routine in payload.routines:
            rid = routine.id.strip() or uuid.uuid4().hex[:8]
            if rid in seen_ids:
                rid = uuid.uuid4().hex[:8]
            seen_ids.add(rid)
            hint = routine.hint.strip()
            if not hint:
                hint = self._auto_hint(routine)
            normalized_routines.append(
                routine.model_copy(update={"id": rid, "hint": hint})
            )
        saved = HouseholdTemplates(
            shopping=payload.shopping,
            routines=normalized_routines,
            is_custom=True,
        )
        encoded = json.dumps(
            {
                "shopping": saved.shopping,
                "routines": [r.model_dump() for r in saved.routines],
            },
            ensure_ascii=False,
        )
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (TEMPLATES_SETTINGS_KEY, encoded),
            )
        self.broker.publish("templates_changed")
        return saved

    def reset(self) -> HouseholdTemplates:
        with self.database.connection() as conn:
            conn.execute(
                "DELETE FROM app_settings WHERE key = ?",
                (TEMPLATES_SETTINGS_KEY,),
            )
        self.broker.publish("templates_changed")
        return default_templates()

    @staticmethod
    def _auto_hint(routine: RoutineTemplate) -> str:
        if routine.type == "countdown":
            return (
                f"倒计时 · 提前 {routine.remind_before_days} 天"
                if routine.remind_before_days > 0
                else "倒计时"
            )
        if routine.keep_active_on_complete:
            return "每天 · 多次计次" if routine.recurrence_type == "daily" else "多次计次"
        if routine.recurrence_type == "daily":
            return f"每天 · {routine.remind_time} 播报" if routine.remind_time else "每天"
        if routine.recurrence_type == "interval_days" and routine.recurrence_val:
            return f"每 {routine.recurrence_val} 天"
        if routine.recurrence_type == "monthly" and routine.recurrence_val:
            return f"每月 {routine.recurrence_val} 日"
        if routine.recurrence_type == "yearly":
            return "每年"
        if routine.recurrence_type == "weekly":
            return "每周"
        return "单次日程"
