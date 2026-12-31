from __future__ import annotations

from datetime import date, datetime
from typing import Any

from app.domain.recurrence import next_occurrence_date
from app.time_utils import local_date, parse_datetime


def countdown_display(days: int, mode: str) -> str:
    if days == 0:
        return "就是今天"
    if mode == "up":
        return f"已过去 {days} 天" if days > 0 else f"还有 {abs(days)} 天"
    return f"还有 {days} 天" if days > 0 else f"已过去 {abs(days)} 天"


def annotate_countdown(item: dict[str, Any], now: datetime) -> dict[str, Any]:
    if item.get("type") != "countdown":
        return item

    today = local_date(now)
    mode = item.get("countdown_mode") or "down"
    recurrence_type = item.get("recurrence_type") or "none"
    due = parse_datetime(item.get("due_at"))
    due_date: date | None = due.date() if due else None
    target_date: date | None = None
    days: int | None = None

    if mode == "down":
        if recurrence_type != "none":
            target_date = next_occurrence_date(item, today)
        else:
            target_date = due_date
        if target_date is not None:
            days = (target_date - today).days
    else:
        if due_date is not None:
            target_date = due_date
            days = (today - due_date).days
        elif recurrence_type != "none":
            target_date = next_occurrence_date(item, today)
            if target_date is not None:
                days = (today - target_date).days

    return {
        **item,
        "days_delta": days,
        "countdown_text": countdown_display(days, mode) if days is not None else None,
        "target_date": target_date.isoformat() if target_date else None,
        "alert_active": bool(
            item.get("status") == "active"
            and mode == "down"
            and days is not None
            and 0 <= days <= int(item.get("remind_before_days") or 0)
        ),
    }

