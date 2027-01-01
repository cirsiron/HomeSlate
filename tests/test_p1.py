from __future__ import annotations

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from app.schemas import ItemCreate
from app.services.parcel_parser import parse_parcel_code
from app.time_utils import iso_datetime, now_local

TZ = ZoneInfo("Asia/Shanghai")


def test_parcel_parser_recognizes_common_stations():
    p1 = parse_parcel_code("【菜鸟驿站】您的包裹已到，凭取件码 12-3-4567 领取")
    assert p1 is not None
    assert p1.code == "12-3-4567"
    assert p1.station == "菜鸟驿站"

    p2 = parse_parcel_code("丰巢快递柜开箱码 A-02-18，请尽快取件")
    assert p2 is not None
    assert p2.code == "A-02-18"
    assert p2.station == "丰巢快递柜"

    p3 = parse_parcel_code("明天下午3点开家长会")
    assert p3 is None


def test_parcel_ingest_direct_add_and_dedup(client):
    sms = "【菜鸟驿站】您的快递已到，取件码 8-2-3319 请在24小时内领取"
    r1 = client.post("/api/ingest", data={"text": sms})
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["intent"] == "parcel_created"
    assert b1["needs_review"] is False
    assert "8-2-3319" in b1["item"]["title"]
    assert "菜鸟驿站" in b1["item"]["title"]

    # Re-forwarding same SMS does not duplicate
    r2 = client.post("/api/ingest", data={"text": sms})
    assert r2.status_code == 200
    assert r2.json()["intent"] == "noop"
    assert len(client.get("/api/items").json()) == 1


def test_quiet_hours_overnight_nap_and_cap(client):
    res = client.put(
        "/api/quiet-hours",
        json={
            "quiet_enabled": True,
            "quiet_start": "22:00",
            "quiet_end": "07:30",
            "nap_enabled": True,
            "nap_start": "13:00",
            "nap_end": "14:30",
            "max_tts_per_hour": 2,
        },
    )
    assert res.status_code == 200
    qh = client.app.state.services.quiet_hours

    assert qh.is_quiet_now(datetime(2027, 1, 2, 23, 15, tzinfo=TZ)) == (True, "night_quiet")
    assert qh.is_quiet_now(datetime(2027, 1, 2, 6, 45, tzinfo=TZ)) == (True, "night_quiet")
    assert qh.is_quiet_now(datetime(2027, 1, 2, 13, 30, tzinfo=TZ)) == (True, "nap_quiet")
    assert qh.is_quiet_now(datetime(2027, 1, 2, 10, 0, tzinfo=TZ)) == (False, None)

    noon = datetime(2027, 1, 2, 10, 0, tzinfo=TZ)
    assert qh.can_send_tts(noon) == (True, None)
    qh.record_tts_sent()
    qh.record_tts_sent()
    assert qh.can_send_tts(noon) == (False, "hourly_cap")


def test_scheduler_skips_tts_during_quiet_hours(client, monkeypatch):
    services = client.app.state.services
    services.quiet_hours.save_config(
        {
            "quiet_enabled": True,
            "quiet_start": "00:00",
            "quiet_end": "23:59",
            "max_tts_per_hour": 4,
        }
    )
    # Create an active due item with remind_at in the past
    past = now_local() - timedelta(minutes=5)
    services.items.create_item(
        ItemCreate(
            type="event",
            title="深夜测试提醒",
            due_at=iso_datetime(past),
            remind_at=iso_datetime(past),
        )
    )
    from app.services.songloft import SongloftClient

    monkeypatch.setattr(SongloftClient, "configured", property(lambda self: True))
    sent_calls: list[str] = []

    async def fake_tts(text: str, **kwargs):
        sent_calls.append(text)
        return True

    monkeypatch.setattr(services.songloft, "send_tts", fake_tts)

    import asyncio

    out = asyncio.run(services.scheduler_service.send_due_reminders(now=now_local()))
    assert out["sent"] == 0
    assert out["skipped"] >= 1
    assert sent_calls == []


def test_email_intake_masks_password_and_plugin_gate(client):
    # Disabled by default
    sync_disabled = client.post("/api/plugins/email-intake/sync")
    assert sync_disabled.status_code == 400

    saved = client.put(
        "/api/plugins/email-intake",
        json={
            "imap_host": "imap.example.com",
            "imap_port": 993,
            "username": "parent@example.com",
            "password": "secret-app-password",
            "folder": "INBOX",
            "sender_filter": "school.edu",
        },
    )
    assert saved.status_code == 200
    body = saved.json()
    assert body["has_password"] is True
    assert "password" not in body
    assert body["sender_filter"] == "school.edu"

    # Toggle email-intake plugin ON and verify GET reflects enabled
    client.patch("/api/plugins/email-intake", json={"enabled": True})
    fetched = client.get("/api/plugins/email-intake").json()
    assert fetched["enabled"] is True
    assert fetched["has_password"] is True
