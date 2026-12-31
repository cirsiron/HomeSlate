from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from app.domain.countdown import annotate_countdown
from app.domain.recurrence import (
    effective_month_day,
    parse_weekdays,
    yearly_month_day,
)
from app.time_utils import iso_datetime, now_local, parse_datetime

WEEKDAY_CODES = {
    1: "MO",
    2: "TU",
    3: "WE",
    4: "TH",
    5: "FR",
    6: "SA",
    7: "SU",
}


def _escape_text(value: str) -> str:
    return (
        value.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace(",", "\\,")
        .replace(";", "\\;")
    )


def _format_dt(value: datetime, *, all_day: bool = False) -> str:
    if all_day:
        return value.date().strftime("%Y%m%d")
    return value.strftime("%Y%m%dT%H%M%S")


def _rrule_for(item: dict[str, Any]) -> str | None:
    recurrence_type = item.get("recurrence_type") or "none"
    if recurrence_type == "daily":
        return "FREQ=DAILY"
    if recurrence_type == "weekly":
        weekdays = parse_weekdays(item.get("recurrence_val"))
        if weekdays:
            return "FREQ=WEEKLY;BYDAY=" + ",".join(WEEKDAY_CODES[d] for d in weekdays)
    if recurrence_type == "monthly":
        raw = item.get("recurrence_val")
        if raw and str(raw).isdigit():
            return f"FREQ=MONTHLY;BYMONTHDAY={int(str(raw))}"
    if recurrence_type == "yearly":
        if item.get("is_lunar"):
            return None
        month_day = yearly_month_day(item)
        if month_day:
            month, day = month_day
            due = parse_datetime(item.get("due_at"))
            if due:
                day = effective_month_day(due.year, month, day)
            return f"FREQ=YEARLY;BYMONTH={month};BYMONTHDAY={day}"
    if recurrence_type == "interval_days":
        raw = item.get("recurrence_val")
        if raw and str(raw).isdigit():
            return f"FREQ=DAILY;INTERVAL={max(int(str(raw)), 1)}"
    return None


def build_ics(items: list[dict[str, Any]], *, now: datetime | None = None) -> str:
    now = now or now_local()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//HomeSlate//Family Dashboard//ZH",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:HomeSlate",
        "REFRESH-INTERVAL;VALUE=DURATION:PT30M",
        "X-PUBLISHED-TTL:PT30M",
    ]
    for item in items:
        if item.get("status") != "active":
            continue
        due = parse_datetime(item.get("due_at"))
        if due is None:
            continue
        if item.get("type") == "countdown":
            annotated = annotate_countdown(item, now)
            target_date = annotated.get("target_date")
            if target_date:
                try:
                    due = datetime.fromisoformat(target_date).replace(
                        tzinfo=due.tzinfo
                    )
                except ValueError:
                    pass
        all_day = item.get("type") in ("countdown", "highlight")
        lines.append("BEGIN:VEVENT")
        lines.append(f"UID:{item['id']}@homeslate.local")
        lines.append(f"DTSTAMP:{stamp}")
        if all_day:
            lines.append(f"DTSTART;VALUE=DATE:{_format_dt(due, all_day=True)}")
        else:
            lines.append(f"DTSTART;TZID=Asia/Shanghai:{_format_dt(due)}")
        rrule = _rrule_for(item)
        if rrule:
            lines.append(f"RRULE:{rrule}")
        lines.append(f"SUMMARY:{_escape_text(str(item.get('title') or ''))}")
        lines.append("DESCRIPTION:来自 HomeSlate 家庭看板")
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"

