from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.config import get_settings


def tzinfo() -> ZoneInfo:
    return ZoneInfo(get_settings().timezone)


def now_local(tz_name: str | None = None) -> datetime:
    zone = ZoneInfo(tz_name or get_settings().timezone)
    return datetime.now(zone).replace(microsecond=0)


def parse_datetime(
    value: datetime | str | None,
    tz_name: str | None = None,
    *,
    date_only_time: time = time(9, 0),
) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        dt = value
    else:
        raw = str(value).strip()
        if not raw:
            return None
        normalized = raw[:-1] + "+00:00" if raw.endswith("Z") else raw
        try:
            dt = datetime.fromisoformat(normalized)
        except ValueError as exc:
            raise ValueError(f"无法解析时间: {raw}") from exc

    zone = ZoneInfo(tz_name or get_settings().timezone)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=zone)
    else:
        dt = dt.astimezone(zone)

    if not isinstance(value, datetime) and len(str(value).strip()) == 10:
        dt = datetime.combine(dt.date(), date_only_time, tzinfo=zone)
    return dt.replace(microsecond=0)


def iso_datetime(value: datetime | str | None, tz_name: str | None = None) -> str | None:
    dt = parse_datetime(value, tz_name)
    return dt.isoformat(timespec="seconds") if dt else None


def local_date(value: datetime) -> date:
    return value.astimezone(tzinfo()).date()


def start_of_day(day: date) -> datetime:
    return datetime.combine(day, time.min, tzinfo=tzinfo())


def combine_day(day: date, clock: time) -> datetime:
    return datetime.combine(day, clock, tzinfo=tzinfo())


def day_window(days: int, now: datetime | None = None) -> tuple[date, date]:
    today = local_date(now or now_local())
    return today, today + timedelta(days=days - 1)

