from __future__ import annotations

import sqlite3
from datetime import timedelta
from pathlib import Path

import pytest

from app.database import Database
from app.schemas import VoiceAction
from app.time_utils import iso_datetime, local_date, now_local


def test_completion_log_and_undo_reverts_log(client):
    created = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "吃维生素D3",
            "due_at": iso_datetime(now_local().replace(hour=9, minute=0)),
            "recurrence_type": "daily",
        },
    )
    assert created.status_code == 201
    item_id = created.json()["id"]

    completed = client.post(f"/api/items/{item_id}/complete?source=tablet")
    assert completed.status_code == 200
    body = completed.json()
    assert body["item"]["status"] == "done"
    assert body["log"]["source"] == "tablet"
    assert body["log"]["item_title"] == "吃维生素D3"

    board = client.get("/api/board").json()
    assert len(board["completed_today"]) == 1
    assert board["completed_today"][0]["id"] == body["log"]["id"]

    undone = client.post(f"/api/undo/{body['undo_token']}")
    assert undone.status_code == 200
    assert undone.json()["item"]["status"] == "active"

    board_after = client.get("/api/board").json()
    assert board_after["completed_today"] == []
    assert client.get("/api/logs").json() == []


def test_keep_active_on_complete_multi_dose_and_undo(client):
    now = now_local()
    created = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "宝宝喂奶",
            "due_at": iso_datetime(now.replace(hour=8, minute=0)),
            "recurrence_type": "daily",
            "keep_active_on_complete": True,
        },
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert created.json()["keep_active_on_complete"] is True

    first = client.post(f"/api/items/{item_id}/complete?source=tablet").json()
    assert first["item"]["status"] == "active"
    assert first["item"]["today_count"] == 1
    assert first["item"]["last_completed_at"] == first["log"]["completed_at"]

    second = client.post(f"/api/items/{item_id}/complete?source=voice").json()
    assert second["item"]["status"] == "active"
    assert second["item"]["today_count"] == 2
    assert second["log"]["source"] == "voice"

    board = client.get("/api/board").json()
    assert len(board["events"]) == 1
    assert board["events"][0]["today_count"] == 2
    assert len(board["completed_today"]) == 2

    # 撤销第二次后，仍保留第一次记录且计数回到 1
    client.post(f"/api/undo/{second['undo_token']}")
    board_after = client.get("/api/board").json()
    assert board_after["events"][0]["today_count"] == 1
    assert board_after["events"][0]["last_completed_at"] == first["log"]["completed_at"]
    assert len(board_after["completed_today"]) == 1


def test_log_backfill_edit_delete_and_date_filter(client):
    now = now_local()
    today_str = local_date(now).isoformat()
    yesterday = now - timedelta(days=1)
    yesterday_str = local_date(yesterday).isoformat()

    item = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "退烧药",
            "due_at": iso_datetime(now.replace(hour=10, minute=0)),
            "recurrence_type": "none",
            "keep_active_on_complete": True,
        },
    ).json()

    created_today = client.post(
        "/api/logs",
        json={
            "item_id": item["id"],
            "completed_at": iso_datetime(now.replace(hour=7, minute=30)),
            "source": "admin",
            "note": "5ml",
        },
    )
    assert created_today.status_code == 201
    log_id = created_today.json()["id"]
    assert created_today.json()["note"] == "5ml"

    client.post(
        "/api/logs",
        json={
            "item_id": item["id"],
            "completed_at": iso_datetime(yesterday.replace(hour=22, minute=15)),
            "source": "admin",
            "note": "昨晚",
        },
    )

    today_logs = client.get(f"/api/logs?date={today_str}").json()
    assert len(today_logs) == 1
    assert today_logs[0]["note"] == "5ml"

    yesterday_logs = client.get(f"/api/logs?date={yesterday_str}").json()
    assert len(yesterday_logs) == 1
    assert yesterday_logs[0]["note"] == "昨晚"

    updated = client.patch(
        f"/api/logs/{log_id}",
        json={
            "completed_at": iso_datetime(now.replace(hour=7, minute=45)),
            "note": "6ml",
        },
    )
    assert updated.status_code == 200
    assert updated.json()["note"] == "6ml"
    assert "07:45" in updated.json()["completed_at"]

    deleted = client.delete(f"/api/logs/{log_id}")
    assert deleted.status_code == 200
    assert client.get(f"/api/logs?date={today_str}").json() == []
    # 回滚今日唯一记录后，last_completed_at 自动回到昨晚那条
    items = client.get("/api/items").json()
    assert items[0]["today_count"] == 0
    assert "22:15" in items[0]["last_completed_at"]


def test_restore_done_item_reverts_latest_today_log(client):
    item = client.post(
        "/api/items",
        json={"type": "list", "title": "吃降压药", "recurrence_type": "none"},
    ).json()
    client.post(f"/api/items/{item['id']}/complete?source=admin")
    assert len(client.get("/api/board").json()["completed_today"]) == 1

    restored = client.patch(f"/api/items/{item['id']}", json={"status": "active"})
    assert restored.status_code == 200
    assert restored.json()["status"] == "active"
    assert client.get("/api/board").json()["completed_today"] == []


def test_legacy_database_migration_adds_column_and_logs_table(tmp_path: Path):
    db_path = tmp_path / "legacy.db"
    conn = sqlite3.connect(db_path)
    conn.execute(
        """
        CREATE TABLE items (
            id TEXT PRIMARY KEY,
            type TEXT NOT NULL,
            title TEXT NOT NULL,
            due_at DATETIME,
            remind_at DATETIME,
            recurrence_type TEXT NOT NULL DEFAULT 'none',
            recurrence_val TEXT,
            is_lunar INTEGER NOT NULL DEFAULT 0,
            countdown_mode TEXT NOT NULL DEFAULT 'down',
            remind_before_days INTEGER NOT NULL DEFAULT 0,
            status TEXT NOT NULL DEFAULT 'active',
            source_raw TEXT,
            created_at DATETIME NOT NULL,
            updated_at DATETIME NOT NULL,
            completed_at DATETIME,
            archived_at DATETIME,
            remind_notified_at DATETIME
        )
        """
    )
    conn.commit()
    conn.close()

    Database(db_path).init()

    conn = sqlite3.connect(db_path)
    cols = {row[1] for row in conn.execute("PRAGMA table_info(items)").fetchall()}
    tables = {
        row[0]
        for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        ).fetchall()
    }
    conn.close()
    assert "keep_active_on_complete" in cols
    assert "completion_logs" in tables


def test_voice_complete_multi_dose_replies_with_time_and_count(client):
    services = client.app.state.services
    now = now_local()
    from app.schemas import ItemCreate

    record = services.items.create_item(
        ItemCreate(
            type="event",
            title="宝宝喂奶",
            due_at=iso_datetime(now.replace(hour=8, minute=0)),
            recurrence_type="daily",
            keep_active_on_complete=True,
        )
    )
    active_rows, _ = services.voice._active_context()
    action = VoiceAction(
        intent="complete_once",
        target_item_id=record["id"],
        tts_reply="已完成宝宝喂奶",
    )
    result = services.voice.execute_action(
        action,
        raw_text="看板完成了宝宝喂奶",
        undo_scope="dev1",
        active_rows=active_rows,
        source="voice",
    )
    assert "今天第1次" in result.reply
    assert result.response.item is not None
    assert result.response.item.status == "active"
    assert result.response.item.today_count == 1
    logs = services.items.list_logs(item_id=record["id"])
    assert len(logs) == 1
    assert logs[0].source == "voice"


@pytest.mark.asyncio
async def test_daily_rotation_preserves_completion_logs(client):
    services = client.app.state.services
    now = now_local()
    from app.schemas import ItemCreate

    record = services.items.create_item(
        ItemCreate(
            type="event",
            title="降压药",
            due_at=iso_datetime(now.replace(hour=8, minute=0)),
            recurrence_type="daily",
        )
    )
    services.items.complete_item(record["id"], source="tablet")
    assert len(services.items.list_logs()) == 1

    tomorrow = now + timedelta(days=1)
    await services.scheduler_service.run_daily_rotation(tomorrow.replace(hour=0, minute=5))

    refreshed = services.items.get_item(record["id"])
    assert refreshed["status"] == "active"
    assert refreshed["completed_at"] is None
    # 历史留痕表不被 00:05 轮转抹掉
    assert len(services.items.list_logs()) == 1
