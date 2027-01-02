from __future__ import annotations

import gzip
import logging
import shutil
from datetime import datetime, time
from pathlib import Path
from typing import Any

import httpx
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from app.config import Settings
from app.database import Database
from app.domain.countdown import annotate_countdown
from app.domain.lunar_dates import day_calendar_meta, upcoming_solar_term
from app.domain.recurrence import rollover_fields
from app.repository import ItemRepository
from app.services.events import EventBroker
from app.services.songloft import SongloftClient
from app.services.weather import WeatherService
from app.time_utils import combine_day, iso_datetime, local_date, now_local, parse_datetime, start_of_day

logger = logging.getLogger(__name__)


class SchedulerService:
    def __init__(
        self,
        *,
        repository: ItemRepository,
        broker: EventBroker,
        database: Database,
        songloft: SongloftClient,
        settings: Settings,
        weather: WeatherService | None = None,
        plugins: Any | None = None,
        quiet_hours: Any | None = None,
    ) -> None:
        self.repository = repository
        self.broker = broker
        self.database = database
        self.songloft = songloft
        self.settings = settings
        self.weather = weather
        self.plugins = plugins
        self.quiet_hours = quiet_hours

    async def run_daily_rotation(self, now: datetime | None = None) -> dict[str, int]:
        now = now or now_local()
        today = local_date(now)
        day_start = start_of_day(today)
        rows = self.repository.list_items(include_done=True, include_archived=True)
        archived = 0
        rolled = 0
        scheduled = 0

        for row in rows:
            current = dict(row)
            if (
                current["status"] in ("active", "done")
                and current["type"] == "event"
                and current["recurrence_type"] == "none"
            ):
                due = parse_datetime(current.get("due_at"))
                if due is not None and due < day_start:
                    updated = self.repository.update(
                        current["id"],
                        {
                            "status": "archived",
                            "archived_at": iso_datetime(now),
                            "updated_at": iso_datetime(now),
                        },
                    )
                    if updated:
                        archived += 1
                    continue

            if (
                current["status"] != "archived"
                and current["recurrence_type"] != "none"
            ):
                fields = rollover_fields(current, now)
                if fields:
                    fields["updated_at"] = iso_datetime(now)
                    updated = self.repository.update(current["id"], fields)
                    if updated:
                        current = updated
                        rolled += 1

            if current["status"] == "active" and current["type"] == "countdown":
                annotated = annotate_countdown(current, now)
                if annotated.get("alert_active"):
                    briefing = combine_day(
                        today,
                        time(
                            self.settings.morning_briefing_hour,
                            self.settings.morning_briefing_minute,
                        ),
                    )
                    remind_at = parse_datetime(current.get("remind_at"))
                    notified_at = parse_datetime(current.get("remind_notified_at"))
                    remind_needs_update = remind_at is None or local_date(remind_at) < today
                    notified_needs_update = (
                        notified_at is None or local_date(notified_at) < today
                    )
                    if now <= briefing and remind_needs_update and notified_needs_update:
                        self.repository.update(
                            current["id"],
                            {
                                "remind_at": iso_datetime(briefing),
                                "remind_notified_at": None,
                                "updated_at": iso_datetime(now),
                            },
                        )
                        scheduled += 1

        total = archived + rolled + scheduled
        if total:
            self.broker.publish(
                "items_changed",
                reason="daily_rotation",
                archived=archived,
                rolled=rolled,
            )
        return {
            "archived": archived,
            "rolled": rolled,
            "scheduled": scheduled,
        }

    async def send_due_reminders(self, now: datetime | None = None) -> dict[str, int]:
        now = now or now_local()
        rows = self.repository.list_items(status="active")
        sent = 0
        skipped = 0
        failed = 0
        for row in rows:
            remind_at = parse_datetime(row.get("remind_at"))
            if remind_at is None or remind_at > now:
                continue
            notified_at = parse_datetime(row.get("remind_notified_at"))
            if notified_at is not None and notified_at >= remind_at:
                continue
            if not self.songloft.configured:
                skipped += 1
                continue
            if self.quiet_hours is not None:
                allowed, reason = self.quiet_hours.can_send_tts(now)
                if not allowed:
                    logger.info("免打扰/频控跳过播报（%s）：%s", reason, row.get("title"))
                    skipped += 1
                    continue
            text = self._reminder_text(row, now)
            ok = await self.songloft.send_tts(text)
            if ok:
                if self.quiet_hours is not None:
                    self.quiet_hours.record_tts_sent()
                self.repository.update(
                    row["id"],
                    {
                        "remind_notified_at": iso_datetime(now),
                        "updated_at": iso_datetime(now),
                    },
                )
                sent += 1
            else:
                failed += 1
        if sent:
            self.broker.publish("items_changed", reason="reminder_sent")
        return {"sent": sent, "skipped": skipped, "failed": failed}

    def _reminder_text(self, row: dict[str, Any], now: datetime) -> str:
        title = str(row.get("title") or "家庭事项")
        if row.get("type") == "countdown":
            annotated = annotate_countdown(row, now)
            countdown_text = annotated.get("countdown_text")
            if countdown_text:
                return f"{title}，{countdown_text}"[:50]
        if row.get("type") == "event":
            return f"{title}，时间到了"[:50]
        return title[:50]

    async def backup_database(self, now: datetime | None = None) -> str | None:
        if not self.settings.backup_enabled:
            return None
        now = now or now_local()
        backup_dir = self.settings.backup_dir
        backup_dir.mkdir(parents=True, exist_ok=True)
        stamp = now.strftime("%Y%m%d-%H%M%S")
        temp_path = backup_dir / f"homeslate-{stamp}.db"
        archive_path = backup_dir / f"homeslate-{stamp}.db.gz"
        try:
            self.database.backup(temp_path)
            with temp_path.open("rb") as source, gzip.open(archive_path, "wb") as target:
                shutil.copyfileobj(source, target)
        finally:
            temp_path.unlink(missing_ok=True)
        cutoff = now.timestamp() - self.settings.backup_keep_days * 86400
        for file in backup_dir.glob("homeslate-*.db.gz"):
            try:
                if file.stat().st_mtime < cutoff:
                    file.unlink()
            except OSError:
                logger.warning("清理旧备份失败: %s", file)
        return str(archive_path)

    async def health_check(self) -> dict[str, Any]:
        healthy, detail = await self.songloft.health_check()
        if not healthy and self.settings.health_alert_webhook:
            await self._send_alert(f"HomeSlate 巡检异常：{detail}")
        return {"healthy": healthy, "detail": detail}

    async def refresh_weather(self, now: datetime | None = None) -> dict[str, Any]:
        if self.plugins is not None and not self.plugins.is_enabled("weather"):
            return {"updated": False, "reason": "plugin_disabled"}
        if self.weather is None:
            return {"updated": False, "reason": "unconfigured"}
        return await self.weather.refresh_if_due(now)

    def build_morning_briefing_text(self, now: datetime | None = None) -> str:
        current = now or now_local()
        today = local_date(current)
        english = (self.settings.app_locale or "").strip().lower().startswith("en")
        parts: list[str] = ["Good morning" if english else "早上好"]

        meta = day_calendar_meta(today)
        if not english:
            if meta.get("badge") == "班":
                parts.append(f"今天{meta.get('holiday_name') or '调休'}上班")
            elif meta.get("badge") == "休" and meta.get("holiday_name"):
                parts.append(f"今天{meta['holiday_name']}")
            term = upcoming_solar_term(today)
            if term and term.get("days_away") == 0:
                parts.append(f"今天{term['name']}")

        if self.weather is not None:
            snap = self.weather.get_snapshot(current)
            if snap.get("available"):
                alert = snap.get("morning_alert")
                cond = str(snap.get("weather") or "")
                t_min = snap.get("temp_min")
                t_max = snap.get("temp_max")
                if english:
                    if alert and alert.get("title"):
                        parts.append(str(alert["title"]))
                    elif cond and t_min is not None and t_max is not None:
                        parts.append(f"{cond}, {int(round(t_min))} to {int(round(t_max))} degrees")
                elif alert and alert.get("kinds"):
                    kinds = alert["kinds"]
                    drop_c = alert.get("drop_c")
                    if "cooling" in kinds and drop_c is not None and any(k in kinds for k in ("rain", "snow")):
                        parts.append(f"降温{drop_c}度有{alert.get('condition') or '雨'}，添衣带伞")
                    elif "cooling" in kinds and drop_c is not None:
                        parts.append(f"降温{drop_c}度，记得添衣")
                    elif "snow" in kinds:
                        parts.append(f"有{alert.get('condition') or '雪'}，注意防滑")
                    elif "rain" in kinds:
                        parts.append(f"有{alert.get('condition') or '雨'}，记得带伞")
                elif cond and t_min is not None and t_max is not None:
                    parts.append(f"{cond}{int(round(t_min))}到{int(round(t_max))}度")

        rows = self.repository.list_items(status="active")
        today_str = today.isoformat()
        today_events = [
            row
            for row in rows
            if row.get("type") == "event"
            and row.get("due_at")
            and str(row["due_at"])[:10] == today_str
        ]
        today_events.sort(key=lambda r: str(r.get("due_at") or ""))
        if today_events:
            first = today_events[0]
            due_str = str(first.get("due_at") or "")
            hhmm = due_str[11:16] if len(due_str) >= 16 else ""
            if english:
                if len(today_events) == 1:
                    parts.append(f"1 item today: {first.get('title')} at {hhmm}")
                else:
                    parts.append(f"{len(today_events)} items today, first is {first.get('title')} at {hhmm}")
            else:
                zh_time = hhmm.replace(":", "点")
                if len(today_events) == 1:
                    parts.append(f"今天{zh_time}{first.get('title')}")
                else:
                    parts.append(f"今天{len(today_events)}件事，先是{zh_time}{first.get('title')}")
        else:
            for row in rows:
                if row.get("type") == "countdown":
                    annotated = annotate_countdown(row, current)
                    if annotated.get("alert_active") and annotated.get("countdown_text"):
                        parts.append(f"{row.get('title')} {annotated['countdown_text']}" if english else f"{row.get('title')}{annotated['countdown_text']}")
                        break

        return (". ".join(parts)[:160]) if english else ("，".join(parts)[:60])

    def _briefing_already_sent(self, today_str: str) -> bool:
        with self.database.connection() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = 'morning_briefing_last_date'"
            ).fetchone()
        return bool(row and row["value"] == today_str)

    def _mark_briefing_sent(self, today_str: str) -> None:
        with self.database.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings(key, value) VALUES ('morning_briefing_last_date', ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (today_str,),
            )

    async def send_morning_briefing(
        self, now: datetime | None = None, *, force: bool = False
    ) -> dict[str, Any]:
        current = now or now_local()
        if self.plugins is not None and not self.plugins.is_enabled("morning-briefing"):
            return {"sent": False, "reason": "plugin_disabled"}
        if not self.settings.morning_briefing_enabled and not force:
            return {"sent": False, "reason": "disabled"}
        today_str = local_date(current).isoformat()
        if not force and self._briefing_already_sent(today_str):
            return {"sent": False, "reason": "already_sent"}
        if not self.songloft.configured:
            return {"sent": False, "reason": "songloft_unconfigured"}
        text = self.build_morning_briefing_text(current)
        ok = await self.songloft.send_tts(text)
        if ok:
            self._mark_briefing_sent(today_str)
            return {"sent": True, "text": text}
        return {"sent": False, "reason": "tts_failed", "text": text}

    async def _send_alert(self, message: str) -> None:
        url = self.settings.health_alert_webhook
        if not url:
            return
        is_feishu = "feishu" in url or "larksuite" in url
        payload = (
            {"msg_type": "text", "content": {"text": message}}
            if is_feishu
            else {"text": message, "message": message}
        )
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.post(url, json=payload)
                response.raise_for_status()
        except Exception as exc:
            logger.warning("发送巡检告警失败: %s", exc)


def create_scheduler(service: SchedulerService, settings: Settings) -> AsyncIOScheduler:
    scheduler = AsyncIOScheduler(timezone=settings.timezone)
    common = {"replace_existing": True, "max_instances": 1, "coalesce": True}
    scheduler.add_job(
        service.run_daily_rotation,
        CronTrigger(hour=0, minute=5, timezone=settings.timezone),
        id="daily_rotation",
        misfire_grace_time=300,
        **common,
    )
    scheduler.add_job(
        service.send_due_reminders,
        IntervalTrigger(seconds=60),
        id="due_reminders",
        misfire_grace_time=30,
        **common,
    )
    if settings.weather_enabled:
        scheduler.add_job(
            service.refresh_weather,
            IntervalTrigger(seconds=60),
            id="weather_refresh",
            misfire_grace_time=30,
            **common,
        )
    scheduler.add_job(
        service.backup_database,
        CronTrigger(hour=settings.backup_hour, minute=0, timezone=settings.timezone),
        id="database_backup",
        misfire_grace_time=900,
        **common,
    )
    scheduler.add_job(
        service.health_check,
        CronTrigger(
            hour=settings.health_check_hour,
            minute=0,
            timezone=settings.timezone,
        ),
        id="health_check",
        misfire_grace_time=900,
        **common,
    )
    if settings.morning_briefing_enabled:
        scheduler.add_job(
            service.send_morning_briefing,
            CronTrigger(
                hour=settings.morning_briefing_hour,
                minute=settings.morning_briefing_minute,
                timezone=settings.timezone,
            ),
            id="morning_briefing",
            misfire_grace_time=900,
            **common,
        )
    return scheduler

