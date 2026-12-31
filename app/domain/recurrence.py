from __future__ import annotations

import calendar
import math
import re
from datetime import date, datetime, time, timedelta
from typing import Any

from app.domain.lunar_dates import lunar_matches, next_lunar_date, solar_to_lunar
from app.time_utils import combine_day, iso_datetime, local_date, parse_datetime

DEFAULT_CLOCK = time(9, 0)


def item_clock(item: dict[str, Any]) -> time:
    for field in ("due_at", "remind_at"):
        raw = item.get(field)
        if raw:
            dt = parse_datetime(raw)
            if dt:
                return dt.timetz().replace(tzinfo=None)
    return DEFAULT_CLOCK


def parse_weekdays(value: str | None) -> list[int]:
    if not value:
        return []
    return [int(part) for part in str(value).split(",") if part.strip().isdigit()]


def effective_month_day(year: int, month: int, desired: int) -> int:
    last_day = calendar.monthrange(year, month)[1]
    return min(max(desired, 1), last_day)


def safe_solar_date(year: int, month: int, day: int) -> date:
    if month == 2 and day == 29:
        try:
            return date(year, month, day)
        except ValueError:
            return date(year, 2, 28)
    return date(year, month, day)


def yearly_month_day(item: dict[str, Any]) -> tuple[int, int] | None:
    raw_val = item.get("recurrence_val")
    if raw_val:
        match = re.fullmatch(r"(\d{1,2})-(\d{1,2})", str(raw_val))
        if match:
            return int(match.group(1)), int(match.group(2))
    due = parse_datetime(item.get("due_at"))
    if due is None:
        return None
    if item.get("is_lunar"):
        _, month, day = solar_to_lunar(due.date())
        return month, day
    return due.month, due.day


def matches_date(item: dict[str, Any], target: date) -> bool:
    recurrence_type = item.get("recurrence_type") or "none"
    if recurrence_type == "none":
        return False
    if recurrence_type == "daily":
        return True
    if recurrence_type == "weekly":
        return target.isoweekday() in parse_weekdays(item.get("recurrence_val"))
    if recurrence_type == "monthly":
        raw = item.get("recurrence_val")
        if not raw or not str(raw).isdigit():
            return False
        desired = int(str(raw))
        return target.day == effective_month_day(target.year, target.month, desired)
    if recurrence_type == "yearly":
        month_day = yearly_month_day(item)
        if month_day is None:
            return False
        month, day = month_day
        if item.get("is_lunar"):
            return lunar_matches(target, month, day)
        return (target.month, target.day) == (
            month,
            effective_month_day(target.year, month, day),
        )
    if recurrence_type == "interval_days":
        raw = item.get("recurrence_val")
        if not raw or not str(raw).isdigit():
            return False
        interval = int(str(raw))
        due = parse_datetime(item.get("due_at"))
        anchor = due.date() if due else target
        delta = (target - anchor).days
        return delta >= 0 and delta % max(interval, 1) == 0
    return False


def next_occurrence_date(item: dict[str, Any], on_or_after: date) -> date | None:
    recurrence_type = item.get("recurrence_type") or "none"
    if recurrence_type == "none":
        due = parse_datetime(item.get("due_at"))
        return due.date() if due and due.date() >= on_or_after else None
    if recurrence_type == "daily":
        return on_or_after
    if recurrence_type == "weekly":
        weekdays = set(parse_weekdays(item.get("recurrence_val")))
        if not weekdays:
            return None
        for offset in range(8):
            candidate = on_or_after + timedelta(days=offset)
            if candidate.isoweekday() in weekdays:
                return candidate
        return None
    if recurrence_type == "monthly":
        raw = item.get("recurrence_val")
        if not raw or not str(raw).isdigit():
            return None
        desired = int(str(raw))
        year, month = on_or_after.year, on_or_after.month
        for _ in range(24):
            candidate = date(year, month, effective_month_day(year, month, desired))
            if candidate >= on_or_after:
                return candidate
            if month == 12:
                year, month = year + 1, 1
            else:
                month += 1
        return None
    if recurrence_type == "yearly":
        month_day = yearly_month_day(item)
        if month_day is None:
            return None
        month, day = month_day
        if item.get("is_lunar"):
            return next_lunar_date(month, day, on_or_after)
        for year in range(on_or_after.year, on_or_after.year + 8):
            candidate = safe_solar_date(year, month, day)
            if candidate >= on_or_after:
                return candidate
        return None
    if recurrence_type == "interval_days":
        raw = item.get("recurrence_val")
        if not raw or not str(raw).isdigit():
            return None
        interval = max(int(str(raw)), 1)
        due = parse_datetime(item.get("due_at"))
        anchor = due.date() if due else on_or_after
        if anchor >= on_or_after:
            return anchor
        steps = math.ceil((on_or_after - anchor).days / interval)
        return anchor + timedelta(days=steps * interval)
    return None


def next_due_datetime(item: dict[str, Any], on_or_after: datetime) -> datetime | None:
    target_date = next_occurrence_date(item, local_date(on_or_after))
    if target_date is None:
        return None
    return combine_day(target_date, item_clock(item))


def rollover_fields(item: dict[str, Any], now: datetime) -> dict[str, Any]:
    recurrence_type = item.get("recurrence_type") or "none"
    if recurrence_type == "none" or item.get("status") == "archived":
        return {}
    if item.get("type") == "countdown":
        if item.get("status") == "done":
            return {"status": "active", "completed_at": None}
        return {}

    today = local_date(now)
    hit = matches_date(item, today)
    if hit:
        clock = item_clock(item)
        due_at = iso_datetime(combine_day(today, clock))
        remind_at = item.get("remind_at")
        new_remind_at = None
        if remind_at:
            remind_dt = parse_datetime(remind_at)
            if remind_dt:
                new_remind_at = iso_datetime(combine_day(today, remind_dt.timetz().replace(tzinfo=None)))
        changes: dict[str, Any] = {
            "status": "active",
            "due_at": due_at,
            "completed_at": None,
            "remind_at": new_remind_at,
            "remind_notified_at": None,
        }
    else:
        due = parse_datetime(item.get("due_at"))
        if due is None:
            return {}
        if due.date() >= today:
            return {}
        target = next_occurrence_date(item, today)
        if target is None:
            return {}
        clock = item_clock(item)
        changes = {"due_at": iso_datetime(combine_day(target, clock))}
        remind_at = parse_datetime(item.get("remind_at"))
        if remind_at is not None:
            changes["remind_at"] = iso_datetime(
                combine_day(target, remind_at.timetz().replace(tzinfo=None))
            )
            changes["remind_notified_at"] = None
    return {
        key: value
        for key, value in changes.items()
        if item.get(key) != value
    }

