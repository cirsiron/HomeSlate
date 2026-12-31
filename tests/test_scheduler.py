from __future__ import annotations

import gzip
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from app.container import build_services
from app.schemas import ItemCreate
from app.services.songloft import SongloftClient
from app.time_utils import iso_datetime

TZ = ZoneInfo("Asia/Shanghai")


@pytest.mark.asyncio
async def test_daily_rotation_archives_and_resets(settings):
    services = build_services(settings)
    now = datetime(2027, 1, 1, 0, 5, tzinfo=TZ)

    services.items.create_item(
        ItemCreate(
            type="event",
            title="昨天体检",
            due_at="2026-12-31T10:00:00+08:00",
        )
    )
    daily = services.items.create_item(
        ItemCreate(
            type="list",
            title="吃维生素",
            due_at="2026-12-31T09:00:00+08:00",
            recurrence_type="daily",
        )
    )
    services.items.complete_item(daily["id"], undo_scope="test")

    result = await services.scheduler_service.run_daily_rotation(now)
    assert result["archived"] == 1
    assert result["rolled"] == 1

    all_items = services.repository.list_items(
        include_done=True, include_archived=True
    )
    expired = next(item for item in all_items if item["title"] == "昨天体检")
    assert expired["status"] == "archived"
    vitamin = next(item for item in all_items if item["title"] == "吃维生素")
    assert vitamin["status"] == "active"
    assert vitamin["due_at"] == "2027-01-01T09:00:00+08:00"


@pytest.mark.asyncio
async def test_countdown_alert_schedules_morning_tts_and_reminder_scan(settings, monkeypatch):
    services = build_services(settings)
    now = datetime(2027, 5, 18, 0, 5, tzinfo=TZ)
    services.items.create_item(
        ItemCreate(
            type="countdown",
            title="结婚纪念日",
            due_at="2018-05-20T09:00:00+08:00",
            recurrence_type="yearly",
            recurrence_val="05-20",
            remind_before_days=3,
        )
    )
    await services.scheduler_service.run_daily_rotation(now)
    item = services.repository.list_items(status="active")[0]
    assert item["remind_at"] == "2027-05-18T08:30:00+08:00"

    sent = []

    async def fake_tts(text, *, account_id=None, device_id=None):
        sent.append(text)
        return True

    monkeypatch.setattr(SongloftClient, "configured", property(lambda self: True))
    monkeypatch.setattr(services.songloft, "send_tts", fake_tts)

    early = await services.scheduler_service.send_due_reminders(
        datetime(2027, 5, 18, 8, 0, tzinfo=TZ)
    )
    assert early["sent"] == 0
    due = await services.scheduler_service.send_due_reminders(
        datetime(2027, 5, 18, 8, 31, tzinfo=TZ)
    )
    assert due["sent"] == 1
    assert "结婚纪念日" in sent[0]
    again = await services.scheduler_service.send_due_reminders(
        datetime(2027, 5, 18, 8, 32, tzinfo=TZ)
    )
    assert again["sent"] == 0


@pytest.mark.asyncio
async def test_backup_creates_gzip_database(settings):
    services = build_services(settings)
    services.items.create_item(
        ItemCreate(type="list", title="测试备份", recurrence_type="none")
    )
    backup_path = await services.scheduler_service.backup_database(
        datetime(2027, 1, 1, 3, 0, tzinfo=TZ)
    )
    assert backup_path is not None
    path = Path(backup_path)
    assert path.exists()
    with gzip.open(path, "rb") as file:
        assert file.read(16).startswith(b"SQLite format 3")

