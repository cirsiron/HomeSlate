from __future__ import annotations

from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from app.domain.countdown import annotate_countdown
from app.domain.lunar_dates import next_lunar_date, solar_to_lunar
from app.domain.recurrence import (
    matches_date,
    next_due_datetime,
    next_occurrence_date,
    rollover_fields,
)
from app.time_utils import iso_datetime

TZ = ZoneInfo("Asia/Shanghai")


def item(**overrides):
    base = {
        "id": "x",
        "type": "event",
        "title": "测试",
        "due_at": "2026-12-31T09:00:00+08:00",
        "remind_at": None,
        "recurrence_type": "none",
        "recurrence_val": None,
        "is_lunar": 0,
        "countdown_mode": "down",
        "remind_before_days": 0,
        "status": "active",
        "completed_at": None,
    }
    base.update(overrides)
    return base


def test_weekly_monthly_and_interval_next_dates():
    weekly = item(recurrence_type="weekly", recurrence_val="1,3,5")
    assert next_occurrence_date(weekly, date(2026, 12, 31)) == date(2027, 1, 1)

    monthly = item(recurrence_type="monthly", recurrence_val="31")
    assert next_occurrence_date(monthly, date(2027, 2, 1)) == date(2027, 2, 28)

    interval = item(
        recurrence_type="interval_days",
        recurrence_val="3",
        due_at="2026-12-31T09:00:00+08:00",
    )
    assert next_occurrence_date(interval, date(2027, 1, 1)) == date(2027, 1, 3)


def test_yearly_public_and_lunar_dates():
    yearly = item(recurrence_type="yearly", recurrence_val="02-29")
    assert next_occurrence_date(yearly, date(2027, 1, 1)) == date(2027, 2, 28)

    lunar = item(
        type="countdown",
        recurrence_type="yearly",
        recurrence_val="08-15",
        is_lunar=1,
        due_at=None,
    )
    assert solar_to_lunar(date(2026, 9, 25))[1:] == (8, 15)
    assert matches_date(lunar, date(2026, 9, 25))
    assert next_lunar_date(8, 15, date(2026, 12, 31)) == date(2027, 9, 15)
    assert next_occurrence_date(lunar, date(2026, 12, 31)) == date(2027, 9, 15)


def test_rollover_daily_resets_while_weekly_keeps_done_until_due():
    now = datetime(2027, 1, 1, 0, 5, tzinfo=TZ)
    daily = item(
        type="list",
        recurrence_type="daily",
        status="done",
        due_at="2026-12-31T09:00:00+08:00",
        completed_at="2026-12-31T12:00:00+08:00",
    )
    changed = rollover_fields(daily, now)
    assert changed["status"] == "active"
    assert changed["due_at"] == "2027-01-01T09:00:00+08:00"
    assert changed["completed_at"] is None

    weekly = item(
        type="list",
        recurrence_type="weekly",
        recurrence_val="1,3",
        status="done",
        due_at="2026-12-30T09:00:00+08:00",
        completed_at="2026-12-30T10:00:00+08:00",
    )
    changed_weekly = rollover_fields(weekly, now)
    assert "status" not in changed_weekly
    assert changed_weekly["due_at"] == "2027-01-04T09:00:00+08:00"


def test_interval_rollover_resets_on_due_day():
    now = datetime(2027, 1, 3, 0, 5, tzinfo=TZ)
    interval = item(
        type="list",
        recurrence_type="interval_days",
        recurrence_val="3",
        status="done",
        due_at="2026-12-31T09:00:00+08:00",
        completed_at="2026-12-31T10:00:00+08:00",
    )
    changed = rollover_fields(interval, now)
    assert changed["status"] == "active"
    assert changed["due_at"] == "2027-01-03T09:00:00+08:00"


def test_countdown_down_up_and_alert_window():
    now = datetime(2027, 5, 18, 9, 0, tzinfo=TZ)
    down = item(
        type="countdown",
        due_at="2027-05-20T00:00:00+08:00",
        recurrence_type="yearly",
        recurrence_val="05-20",
        remind_before_days=3,
        is_lunar=0,
    )
    annotated = annotate_countdown(down, now)
    assert annotated["days_delta"] == 2
    assert annotated["countdown_text"] == "还有 2 天"
    assert annotated["alert_active"] is True
    assert annotated["target_date"] == "2027-05-20"

    up = item(
        type="countdown",
        due_at="2020-05-20T00:00:00+08:00",
        recurrence_type="yearly",
        recurrence_val="05-20",
        countdown_mode="up",
    )
    annotated_up = annotate_countdown(up, now)
    assert annotated_up["days_delta"] > 0
    assert annotated_up["countdown_text"].startswith("已过去")
    assert annotated_up["alert_active"] is False


def test_next_due_datetime_preserves_clock():
    weekly = item(
        type="event",
        recurrence_type="weekly",
        recurrence_val="5",
        due_at="2026-12-31T15:30:00+08:00",
    )
    due = next_due_datetime(weekly, datetime(2027, 1, 1, 8, 0, tzinfo=TZ))
    assert due is not None
    assert due.date() == date(2027, 1, 1)
    assert due.time() == time(15, 30)

