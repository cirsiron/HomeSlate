from __future__ import annotations

import json
from datetime import date, datetime
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import pytest

from app.domain.lunar_dates import day_calendar_meta, next_holiday_info, upcoming_solar_term
from app.schemas import ItemCreate, NewItemSchema, VoiceAction
from app.services.voice_parser import deterministic_parse, extract_trigger
from app.time_utils import iso_datetime, now_local

TZ = ZoneInfo("Asia/Shanghai")


def test_holiday_makeup_badge_and_solar_term():
    new_year = day_calendar_meta(date(2027, 1, 1))
    assert new_year["badge"] == "休"
    assert new_year["holiday_name"] == "元旦节"

    makeup = day_calendar_meta(date(2027, 1, 31))
    assert makeup["badge"] == "班"
    assert makeup["holiday_name"] == "春节"

    xiaohan = day_calendar_meta(date(2027, 1, 5))
    assert xiaohan["solar_term"] == "小寒"

    upcoming = upcoming_solar_term(date(2027, 1, 1))
    assert upcoming is not None
    assert upcoming["name"] == "小寒"
    assert upcoming["days_away"] == 4

    nxt = next_holiday_info(date(2027, 1, 10))
    assert nxt is not None
    assert nxt["name"] == "春节"


def test_board_includes_calendar_days_and_solar_term(client):
    board = client.get("/api/board").json()
    assert len(board["calendar_days"]) == 7
    assert board["next_solar_term"] is not None
    assert board["next_solar_term"]["name"]


def test_voice_query_triggers_and_answers(client):
    services = client.app.state.services
    now = now_local()

    # 触发词解析（带自然口语提问）
    assert extract_trigger("看板降压药吃了吗") is not None
    assert extract_trigger("看板降压药吃了吗").hint == "query"
    assert extract_trigger("看板查一下今天还有什么事").hint == "query"
    assert extract_trigger("看板今天要带伞吗").hint == "query"

    med = services.items.create_item(
        ItemCreate(
            type="event",
            title="老人降压药",
            due_at=iso_datetime(now.replace(hour=8, minute=0)),
            recurrence_type="daily",
        )
    )
    feed = services.items.create_item(
        ItemCreate(
            type="event",
            title="宝宝喂奶",
            due_at=iso_datetime(now.replace(hour=7, minute=0)),
            recurrence_type="daily",
            keep_active_on_complete=True,
        )
    )
    services.items.create_item(
        ItemCreate(
            type="event",
            title="带娃体检",
            due_at=iso_datetime(now.replace(hour=10, minute=30)),
        )
    )

    # 未完成状态查询
    q1 = deterministic_parse("看板降压药吃了吗", [], now)
    assert q1 is not None and q1.intent == "query"
    r1 = services.voice.execute_action(q1, raw_text="看板降压药吃了吗", undo_scope="v1", active_rows=[])
    assert "还没完成" in r1.reply

    # 完成后再查 -> 明确返回具体时间
    services.items.complete_item(med["id"], source="voice")
    r1_done = services.voice.execute_action(q1, raw_text="看板降压药吃了吗", undo_scope="v1", active_rows=[])
    assert "已完成" in r1_done.reply and ":" in r1_done.reply

    # 多次计次事项查询
    services.items.complete_item(feed["id"], source="tablet")
    services.items.complete_item(feed["id"], source="voice")
    q2 = deterministic_parse("看板今天喂了几次奶", [], now)
    assert q2 is not None and q2.intent == "query"
    # Note: 简化目标词“奶”模糊匹配到“宝宝喂奶”
    r2 = services.voice.execute_action(q2, raw_text="看板今天喂了几次奶", undo_scope="v1", active_rows=[])
    assert "已记2次" in r2.reply

    # 今日待办查询
    q3 = deterministic_parse("看板今天还有什么事", [], now)
    assert q3 is not None and q3.query_kind == "today_agenda"
    r3 = services.voice.execute_action(q3, raw_text="看板今天还有什么事", undo_scope="v1", active_rows=[])
    assert "宝宝喂奶" in r3.reply or "带娃体检" in r3.reply

    # 节假日/调休查询
    q4 = deterministic_parse("看板今天放假吗", [], now)
    assert q4 is not None and q4.query_kind == "next_holiday"
    r4 = services.voice.execute_action(q4, raw_text="看板今天放假吗", undo_scope="v1", active_rows=[])
    assert len(r4.reply) > 0


@pytest.mark.asyncio
async def test_morning_briefing_preview_and_once_per_day(client, monkeypatch):
    services = client.app.state.services
    today = datetime(2027, 1, 1, 8, 30, tzinfo=TZ)

    services.items.create_item(
        ItemCreate(
            type="event",
            title="带娃儿保体检",
            due_at=iso_datetime(today.replace(hour=10, minute=30)),
        )
    )
    # 注入一份天气缓存以测试播报拼接
    services.weather._cache = {
        "fetched_at": iso_datetime(today),
        "credits_remaining": 1400,
        "daily_history": {
            "2026-12-31": {"temp_min": 6, "temp_max": 18, "weather": "晴"},
            "2027-01-01": {"temp_min": 2, "temp_max": 10, "weather": "中雨"},
        },
        "data": {
            "city": "北京市",
            "weather": "中雨",
            "temperature": 6,
            "temp_min": 2,
            "temp_max": 10,
            "forecast": [
                {
                    "date": "2027-01-01",
                    "temp_max": 10,
                    "temp_min": 2,
                    "weather_day": "中雨",
                    "weather_night": "阴",
                }
            ],
        },
    }

    text = services.scheduler_service.build_morning_briefing_text(today)
    assert "早上好" in text
    assert "元旦节" in text
    assert "降温8度" in text
    assert "带娃儿保体检" in text

    preview = client.get("/api/briefing/preview")
    assert preview.status_code == 200
    assert preview.json()["enabled"] is True
    assert preview.json()["time"] == "08:30"

    # 模拟 Songloft 已配置并只发送一次
    monkeypatch.setattr(services.settings, "songloft_token", "demo-token")
    send_mock = AsyncMock(return_value=True)
    monkeypatch.setattr(services.songloft, "send_tts", send_mock)

    first = await services.scheduler_service.send_morning_briefing(today)
    assert first["sent"] is True
    assert send_mock.call_count == 1

    second = await services.scheduler_service.send_morning_briefing(today)
    assert second["sent"] is False
    assert second["reason"] == "already_sent"
    assert send_mock.call_count == 1


def test_medicine_box_create_merges_note_and_keep_active(client):
    services = client.app.state.services
    action = VoiceAction(
        intent="create",
        new_item=NewItemSchema(
            type="event",
            title="布洛芬混悬液",
            note="一次5ml 每4-6小时",
            recurrence_type="daily",
            keep_active_on_complete=True,
        ),
        tts_reply="已记下布洛芬混悬液",
    )
    result = services.voice.execute_action(
        action,
        raw_text="[medicine_box.jpg]",
        undo_scope="h5",
        active_rows=[],
        source="admin",
    )
    assert result.response.intent == "create"
    item = result.response.item
    assert item is not None
    assert item.title == "布洛芬混悬液（一次5ml 每4-6小时）"
    assert item.keep_active_on_complete is True
    assert item.recurrence_type == "daily"
