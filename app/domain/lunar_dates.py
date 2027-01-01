from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from lunar_python import Lunar, Solar
from lunar_python.util import HolidayUtil


def solar_to_lunar(value: date) -> tuple[int, int, int]:
    solar = Solar.fromYmd(value.year, value.month, value.day)
    lunar = solar.getLunar()
    return int(lunar.getYear()), int(lunar.getMonth()), int(lunar.getDay())


def lunar_to_solar_date(year: int, month: int, day: int) -> date | None:
    try:
        solar = Lunar.fromYmd(year, month, day).getSolar()
    except Exception:
        return None
    return date(int(solar.getYear()), int(solar.getMonth()), int(solar.getDay()))


def next_lunar_date(month: int, day: int, on_or_after: date) -> date:
    lunar_year, _, _ = solar_to_lunar(on_or_after)
    for candidate_year in range(lunar_year, lunar_year + 3):
        candidate = lunar_to_solar_date(candidate_year, month, day)
        if candidate is not None and candidate >= on_or_after:
            return candidate
    raise ValueError(f"无法计算农历 {month:02d}-{day:02d} 的下一个日期")


def lunar_matches(value: date, month: int, day: int) -> bool:
    _, lunar_month, lunar_day = solar_to_lunar(value)
    return lunar_month == month and lunar_day == day


def day_calendar_meta(value: date) -> dict[str, Any]:
    solar = Solar.fromYmd(value.year, value.month, value.day)
    lunar = solar.getLunar()
    jieqi = str(lunar.getJieQi() or "").strip() or None
    holiday = HolidayUtil.getHoliday(value.year, value.month, value.day)
    holiday_name: str | None = None
    is_workday_override: bool | None = None
    badge: str | None = None
    if holiday is not None:
        holiday_name = str(holiday.getName() or "").strip() or None
        is_work = bool(holiday.isWork())
        is_workday_override = is_work
        badge = "班" if is_work else "休"
    return {
        "date": value.isoformat(),
        "holiday_name": holiday_name,
        "is_workday_override": is_workday_override,
        "badge": badge,
        "solar_term": jieqi,
    }


def upcoming_solar_term(value: date) -> dict[str, Any] | None:
    solar = Solar.fromYmd(value.year, value.month, value.day)
    lunar = solar.getLunar()
    current_name = str(lunar.getJieQi() or "").strip()
    if current_name:
        return {
            "name": current_name,
            "date": value.isoformat(),
            "days_away": 0,
        }
    next_jq = lunar.getNextJieQi(True)
    if next_jq is None:
        return None
    jq_solar = next_jq.getSolar()
    jq_date = date(int(jq_solar.getYear()), int(jq_solar.getMonth()), int(jq_solar.getDay()))
    return {
        "name": str(next_jq.getName() or "").strip(),
        "date": jq_date.isoformat(),
        "days_away": (jq_date - value).days,
    }


def next_holiday_info(value: date, *, max_days: int = 120) -> dict[str, Any] | None:
    for offset in range(max_days + 1):
        candidate = value + timedelta(days=offset)
        holiday = HolidayUtil.getHoliday(candidate.year, candidate.month, candidate.day)
        if holiday is not None and not bool(holiday.isWork()):
            return {
                "name": str(holiday.getName() or "").strip(),
                "date": candidate.isoformat(),
                "days_away": offset,
            }
    return None

