from __future__ import annotations

from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

import httpx

from app.services.ics_import import parse_ics_events
from app.time_utils import local_date, now_local


def test_plugins_list_defaults_and_presets(client):
    res = client.get("/api/plugins")
    assert res.status_code == 200
    body = res.json()
    assert len(body["plugins"]) == 11
    assert len(body["presets"]) == 3
    enabled = set(body["enabled_plugins"])
    # China defaults ON, Global optional plugins OFF
    assert {"calendar-cn", "weather", "care-logs", "home-moments", "templates", "voice-xiaoai"} <= enabled
    assert "kid-chores" not in enabled
    assert "meal-plan" not in enabled
    assert "ics-import" not in enabled

    # Switch to Global Family preset
    global_res = client.post("/api/plugins/preset/global")
    assert global_res.status_code == 200
    g_enabled = set(global_res.json()["enabled_plugins"])
    assert {"weather", "ics-import", "meal-plan", "kid-chores"} <= g_enabled
    assert "calendar-cn" not in g_enabled
    assert "voice-xiaoai" not in g_enabled

    # Board reflects plugin gating immediately
    board = client.get("/api/board").json()
    assert board["calendar_days"] == []
    assert board["next_solar_term"] is None
    assert board["completed_today"] == []
    assert board["kid_chores"] is not None
    assert len(board["meal_plan"]) == 7

    # Xiaoai webhook returns plugin_disabled cleanly when off
    wh = client.post("/api/xiaoai/webhook", json={"messages": []})
    assert wh.status_code == 200
    assert wh.json()["reason"] == "plugin_disabled"

    # Minimal Core preset turns all optional plugins off
    min_res = client.post("/api/plugins/preset/minimal")
    assert min_res.status_code == 200
    assert min_res.json()["enabled_plugins"] == []


def test_meal_plan_plugin_crud_and_board_slot(client):
    client.patch("/api/plugins/meal-plan", json={"enabled": True})
    today = local_date(now_local()).isoformat()
    tomorrow = (local_date(now_local()) + timedelta(days=1)).isoformat()

    updated = client.put(
        "/api/plugins/meal-plan",
        json={
            "entries": [
                {"date": today, "meal": "红烧排骨"},
                {"date": tomorrow, "meal": "番茄牛腩"},
            ]
        },
    )
    assert updated.status_code == 200
    assert updated.json()["today_meal"] == "红烧排骨"

    board = client.get("/api/board").json()
    assert board["today_meal"] == "红烧排骨"
    assert len(board["meal_plan"]) == 7

    # Disable plugin -> hidden from board response
    client.patch("/api/plugins/meal-plan", json={"enabled": False})
    board_off = client.get("/api/board").json()
    assert board_off["today_meal"] is None
    assert board_off["meal_plan"] == []


def test_kid_chores_plugin_stars_and_toggle(client):
    client.patch("/api/plugins/kid-chores", json={"enabled": True})

    added = client.post(
        "/api/plugins/kid-chores",
        json={"title": "Brush teeth", "assignee": "Leo", "stars": 2},
    )
    assert added.status_code == 201
    chore_id = added.json()["chores"][0]["id"]
    assert added.json()["stars_total"] == 0

    toggled_on = client.post(f"/api/plugins/kid-chores/{chore_id}/toggle").json()
    assert toggled_on["stars_total"] == 2
    assert toggled_on["chores"][0]["done_today"] is True

    toggled_off = client.post(f"/api/plugins/kid-chores/{chore_id}/toggle").json()
    assert toggled_off["stars_total"] == 0
    assert toggled_off["chores"][0]["done_today"] is False

    deleted = client.delete(f"/api/plugins/kid-chores/{chore_id}").json()
    assert deleted["chores"] == []


def test_ics_import_parser_and_sync_endpoint(client):
    sample_ics = """BEGIN:VCALENDAR\r
VERSION:2.0\r
BEGIN:VEVENT\r
UID:evt-1\r
DTSTART:20270101T150000\r
SUMMARY:Soccer practice\r
END:VEVENT\r
BEGIN:VEVENT\r
UID:evt-2\r
DTSTART;VALUE=DATE:20270103\r
SUMMARY:School trip\r
END:VEVENT\r
END:VCALENDAR\r
"""
    parsed = parse_ics_events(
        sample_ics,
        window_start=date(2027, 1, 1),
        window_end=date(2027, 1, 7),
        tz_name="Asia/Shanghai",
        feed_id="f1",
        member="Alice",
        color="#3b82f6",
    )
    assert len(parsed) == 2
    assert parsed[0]["title"] == "Soccer practice"
    assert parsed[0]["member"] == "Alice"
    assert parsed[1]["all_day"] is True

    client.patch("/api/plugins/ics-import", json={"enabled": True})
    saved = client.put(
        "/api/plugins/ics-import/feeds",
        json={
            "feeds": [
                {
                    "id": "f1",
                    "name": "Alice",
                    "color": "#3b82f6",
                    "url": "https://example.com/alice.ics",
                }
            ]
        },
    )
    assert saved.status_code == 200

    mock_resp = httpx.Response(
        200,
        text=sample_ics,
        request=httpx.Request("GET", "https://example.com/alice.ics"),
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = mock_resp
        synced = client.post("/api/plugins/ics-import/sync")
        assert synced.status_code == 200
        assert synced.json()["errors"] == []
