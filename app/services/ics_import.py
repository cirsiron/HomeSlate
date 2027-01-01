from __future__ import annotations

import json
import logging
import re
import uuid
from datetime import date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings
from app.database import Database
from app.services.events import EventBroker
from app.time_utils import iso_datetime, local_date, now_local

logger = logging.getLogger(__name__)

ICS_FEEDS_KEY = "plugin_ics_feeds"
ICS_CACHE_KEY = "plugin_ics_events_cache"


def _unfold_ics_lines(raw: str) -> list[str]:
    lines: list[str] = []
    for line in raw.replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line)
    return lines


def _unescape_ics_text(value: str) -> str:
    return (
        value.replace("\\n", " ")
        .replace("\\N", " ")
        .replace("\\,", ",")
        .replace("\\;", ";")
        .replace("\\\\", "\\")
        .strip()
    )


def _parse_ics_dt(raw_key: str, raw_val: str, tz: ZoneInfo) -> tuple[datetime | None, bool]:
    val = raw_val.strip()
    if "VALUE=DATE" in raw_key.upper() or re.fullmatch(r"\d{8}", val):
        try:
            d = date(int(val[0:4]), int(val[4:6]), int(val[6:8]))
            return datetime.combine(d, time(0, 0), tzinfo=tz), True
        except ValueError:
            return None, True
    if val.endswith("Z") and len(val) >= 16:
        try:
            dt = datetime.strptime(val[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=ZoneInfo("UTC"))
            return dt.astimezone(tz), False
        except ValueError:
            return None, False
    match = re.fullmatch(r"(\d{8}T\d{6})", val)
    if match:
        tz_match = re.search(r"TZID=([^;:]+)", raw_key, re.IGNORECASE)
        src_tz = tz
        if tz_match:
            try:
                src_tz = ZoneInfo(tz_match.group(1).strip())
            except Exception:
                src_tz = tz
        try:
            dt = datetime.strptime(match.group(1), "%Y%m%dT%H%M%S").replace(tzinfo=src_tz)
            return dt.astimezone(tz), False
        except ValueError:
            return None, False
    return None, False


def parse_ics_events(
    raw_text: str,
    *,
    window_start: date,
    window_end: date,
    tz_name: str = "Asia/Shanghai",
    feed_id: str,
    member: str,
    color: str,
) -> list[dict[str, Any]]:
    tz = ZoneInfo(tz_name)
    lines = _unfold_ics_lines(raw_text)
    events: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in lines:
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT" and current is not None:
            title = str(current.get("summary") or "").strip()
            dt: datetime | None = current.get("dtstart")
            all_day = bool(current.get("all_day"))
            rrule = str(current.get("rrule") or "").upper()
            if title and dt is not None:
                event_dates: list[date] = []
                if window_start <= dt.date() <= window_end:
                    event_dates.append(dt.date())
                elif "FREQ=DAILY" in rrule and dt.date() <= window_end:
                    for offset in range((window_end - window_start).days + 1):
                        d = window_start + timedelta(days=offset)
                        if d >= dt.date():
                            event_dates.append(d)
                elif "FREQ=WEEKLY" in rrule and dt.date() <= window_end:
                    for offset in range((window_end - window_start).days + 1):
                        d = window_start + timedelta(days=offset)
                        if d >= dt.date() and d.weekday() == dt.date().weekday():
                            event_dates.append(d)
                for occ_date in event_dates:
                    occ_dt = datetime.combine(
                        occ_date,
                        time(0, 0) if all_day else dt.timetz().replace(tzinfo=None),
                        tzinfo=tz,
                    )
                    events.append(
                        {
                            "id": f"ext:{feed_id}:{current.get('uid') or title}:{occ_date.isoformat()}",
                            "title": title,
                            "due_at": iso_datetime(occ_dt, tz_name),
                            "all_day": all_day,
                            "member": member,
                            "color": color,
                            "feed_id": feed_id,
                        }
                    )
            current = None
            continue
        if current is None or ":" not in line:
            continue
        key, value = line.split(":", 1)
        upper_key = key.upper()
        if upper_key == "SUMMARY" or upper_key.startswith("SUMMARY;"):
            current["summary"] = _unescape_ics_text(value)
        elif upper_key == "UID":
            current["uid"] = value.strip()[:60]
        elif upper_key == "RRULE":
            current["rrule"] = value.strip()
        elif upper_key == "DTSTART" or upper_key.startswith("DTSTART;"):
            dt, all_day = _parse_ics_dt(key, value, tz)
            current["dtstart"] = dt
            current["all_day"] = all_day

    events.sort(key=lambda e: str(e.get("due_at") or ""))
    return events


class IcsImportService:
    """Manages up to 5 read-only external .ics feeds with member names and colors."""

    def __init__(
        self,
        settings: Settings,
        database: Database,
        broker: EventBroker,
    ) -> None:
        self.settings = settings
        self.database = database
        self.broker = broker

    def list_feeds(self) -> list[dict[str, str]]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (ICS_FEEDS_KEY,)
            ).fetchone()
        if row is None:
            return []
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, list):
                return [f for f in raw if isinstance(f, dict) and f.get("url")]
        except Exception:
            pass
        return []

    def save_feeds(self, feeds: list[dict[str, str]]) -> list[dict[str, str]]:
        cleaned: list[dict[str, str]] = []
        for item in feeds[:5]:
            url = str(item.get("url") or "").strip()
            if not url.startswith(("http://", "https://")):
                raise ValueError(f"ICS URL 必须以 http:// 或 https:// 开头: {url}")
            cleaned.append(
                {
                    "id": str(item.get("id") or uuid.uuid4().hex[:8]),
                    "name": str(item.get("name") or "Calendar").strip()[:40],
                    "color": str(item.get("color") or "#3b82f6").strip()[:20],
                    "url": url[:500],
                }
            )
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (ICS_FEEDS_KEY, json.dumps(cleaned, ensure_ascii=False)),
            )
        self.broker.publish("plugins_changed", plugin_id="ics-import")
        return cleaned

    def cached_events(self) -> list[dict[str, Any]]:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (ICS_CACHE_KEY,)
            ).fetchone()
        if row is None:
            return []
        try:
            raw = json.loads(row["value"])
            if isinstance(raw, list):
                return raw
        except Exception:
            pass
        return []

    async def sync_all(self) -> dict[str, Any]:
        feeds = self.list_feeds()
        today = local_date(now_local())
        window_end = today + timedelta(days=6)
        collected: list[dict[str, Any]] = []
        errors: list[str] = []
        async with httpx.AsyncClient(timeout=10.0, follow_redirects=True) as client:
            for feed in feeds:
                try:
                    resp = await client.get(feed["url"])
                    resp.raise_for_status()
                    parsed = parse_ics_events(
                        resp.text,
                        window_start=today,
                        window_end=window_end,
                        tz_name=self.settings.timezone,
                        feed_id=feed["id"],
                        member=feed["name"],
                        color=feed["color"],
                    )
                    collected.extend(parsed)
                except Exception as exc:
                    logger.warning("同步外部 ICS 失败 (%s): %s", feed["name"], exc)
                    errors.append(f"{feed['name']}: {exc}")
        collected.sort(key=lambda e: str(e.get("due_at") or ""))
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (ICS_CACHE_KEY, json.dumps(collected, ensure_ascii=False)),
            )
        self.broker.publish("plugins_changed", plugin_id="ics-import")
        return {"count": len(collected), "errors": errors}
