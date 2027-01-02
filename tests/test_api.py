from __future__ import annotations

from datetime import datetime, time, timedelta

from app.time_utils import iso_datetime, now_local


def test_crud_board_sse_and_undo(client):
    future = now_local() + timedelta(days=1)
    create = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "带娃体检",
            "due_at": iso_datetime(future.replace(hour=10, minute=0)),
            "recurrence_type": "none",
        },
    )
    assert create.status_code == 201
    event = create.json()
    assert event["status"] == "active"

    highlight = client.post(
        "/api/items",
        json={"type": "highlight", "title": "明早停水", "recurrence_type": "none"},
    )
    assert highlight.status_code == 201

    todo = client.post(
        "/api/items",
        json={"type": "list", "title": "买牛奶", "recurrence_type": "none"},
    )
    assert todo.status_code == 201
    todo_id = todo.json()["id"]

    board = client.get("/api/board").json()
    assert [item["title"] for item in board["events"]] == ["带娃体检"]
    assert [item["title"] for item in board["highlights"]] == ["明早停水"]
    assert [item["title"] for item in board["lists"]] == ["买牛奶"]
    assert board["revision"] >= 3

    completed = client.post(f"/api/items/{todo_id}/complete")
    assert completed.status_code == 200
    assert completed.json()["item"]["status"] == "done"
    token = completed.json()["undo_token"]
    assert client.get("/api/board").json()["lists"] == []

    undone = client.post(f"/api/undo/{token}")
    assert undone.status_code == 200
    assert undone.json()["restored"] is True
    assert undone.json()["item"]["status"] == "active"
    assert len(client.get("/api/board").json()["lists"]) == 1

    updated = client.patch(f"/api/items/{todo_id}", json={"title": "买鲜牛奶"})
    assert updated.status_code == 200
    assert updated.json()["title"] == "买鲜牛奶"

    archived = client.delete(f"/api/items/{todo_id}")
    assert archived.status_code == 200
    assert client.get("/api/board").json()["lists"] == []
    all_items = client.get("/api/items?include_done=true&include_archived=true").json()
    assert any(item["id"] == todo_id and item["status"] == "archived" for item in all_items)

    deleted = client.delete(f"/api/items/{todo_id}?hard=true")
    assert deleted.status_code == 200
    all_items = client.get("/api/items?include_done=true&include_archived=true").json()
    assert all(item["id"] != todo_id for item in all_items)


def test_recurrence_normalization_and_validation(client):
    future = now_local() + timedelta(days=10)
    response = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "例会",
            "due_at": iso_datetime(future.replace(hour=9, minute=0)),
            "recurrence_type": "weekly",
            "recurrence_val": "一、三、五",
        },
    )
    assert response.status_code == 201
    assert response.json()["recurrence_val"] == "1,3,5"

    yearly = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "年度体检",
            "due_at": "2027-05-20T09:00:00",
            "recurrence_type": "yearly",
        },
    )
    assert yearly.status_code == 201
    assert yearly.json()["recurrence_val"] == "05-20"

    invalid = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "错误农历",
            "due_at": "2027-05-20T09:00:00",
            "recurrence_type": "weekly",
            "recurrence_val": "1",
            "is_lunar": True,
        },
    )
    assert invalid.status_code == 422


def test_album_settings_import_and_delete(client):
    settings = client.get("/api/album/settings")
    assert settings.status_code == 200
    assert settings.json()["interval_seconds"] == 10
    assert settings.json()["photos"] == []

    updated = client.put("/api/album/settings", json={"interval_seconds": 15, "photos": []})
    assert updated.status_code == 200
    assert updated.json()["interval_seconds"] == 15

    png = b"\x89PNG\r\n\x1a\nnot-a-real-photo"
    imported = client.post(
        "/api/album/photos",
        files={"files": ("family.png", png, "image/png")},
    )
    assert imported.status_code == 200
    assert imported.json()["imported"] == 1

    settings = client.get("/api/album/settings").json()
    assert len(settings["photos"]) == 1
    photo = settings["photos"][0]
    file_response = client.get(photo["url"])
    assert file_response.status_code == 200

    duplicate = client.post(
        "/api/album/photos",
        files={"files": ("same.png", png, "image/png")},
    )
    assert duplicate.json() == {"imported": 0, "skipped": 1}

    deleted = client.delete(f"/api/album/photos/{photo['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["photos"] == []


def test_calendar_and_spa(client):
    client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "每周采购",
            "due_at": "2027-01-04T09:00:00",
            "recurrence_type": "weekly",
            "recurrence_val": "1",
        },
    )
    calendar = client.get("/api/calendar.ics")
    assert calendar.status_code == 200
    assert "BEGIN:VCALENDAR" in calendar.text
    assert "BEGIN:VEVENT" in calendar.text
    assert "RRULE:FREQ=WEEKLY;BYDAY=MO" in calendar.text

    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["llm_configured"] is False

    page = client.get("/")
    assert page.status_code == 200
    assert "HomeSlate" in page.text


def test_lunar_countdown_created_with_gregorian_anchor(client):
    created = client.post(
        "/api/items",
        json={
            "type": "countdown",
            "title": "妈妈生日",
            "due_at": "2026-09-25T09:00:00",
            "recurrence_type": "yearly",
            "is_lunar": True,
            "remind_before_days": 3,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert body["is_lunar"] is True
    assert body["recurrence_type"] == "yearly"
    assert body["recurrence_val"] == "08-15"
    assert body["countdown_text"]
    assert body["target_date"]



def test_ingest_llm_success_without_item_falls_back(client, monkeypatch):
    from app.schemas import VoiceAction

    class FailingLLM:
        configured = True

        async def parse_action(self, **kwargs):
            return VoiceAction(
                intent="ambiguous",
                tts_reply="好的，已记下明天下午3点带娃体检。",
            )

    services = client.app.state.services
    monkeypatch.setattr(services, "llm", FailingLLM())
    response = client.post("/api/ingest", data={"text": "明天3点带娃体检。"})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "create"
    assert body["item"] is not None
    assert body["item"]["title"] == "带娃体检"
    from app.time_utils import local_date, now_local

    assert body["item"]["due_at"].startswith(
        (local_date(now_local()) + timedelta(days=1)).isoformat()
    )
    assert datetime.fromisoformat(body["item"]["due_at"]).time() == time(3, 0)
