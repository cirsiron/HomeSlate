from __future__ import annotations

from datetime import date

from lunar_python import Lunar, Solar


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

