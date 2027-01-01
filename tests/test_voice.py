from __future__ import annotations

from datetime import timedelta

from app.schemas import VoiceAction
from app.services.llm import LLMService
from app.time_utils import iso_datetime, now_local


def webhook_payload(question: str, timestamp_ms: int = 1, device_id: str = "dev1"):
    return {
        "account_id": "acc1",
        "device_id": device_id,
        "device_name": "客厅音箱",
        "messages": [
            {
                "account_id": "acc1",
                "device_id": device_id,
                "message": {
                    "timestamp_ms": timestamp_ms,
                    "response": {"answer": [{"question": question, "content": "好"}]},
                },
            }
        ],
    }


def test_webhook_ignores_untriggered_and_deduplicates(client):
    payload = webhook_payload("今天天气怎么样", 10)
    first = client.post("/api/xiaoai/webhook", json=payload)
    assert first.status_code == 200
    assert first.json()["accepted"] == 0
    assert first.json()["ignored"] == 1

    trigger_payload = webhook_payload("小黑板记一下买牛奶", 11)
    accepted = client.post("/api/xiaoai/webhook", json=trigger_payload)
    assert accepted.json()["accepted"] == 1
    duplicate = client.post("/api/xiaoai/webhook", json=trigger_payload)
    assert duplicate.json()["accepted"] == 0
    assert duplicate.json()["duplicates"] == 1


def test_voice_create_complete_once_undo_and_delete_rule(client):
    created = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("小黑板记一下每周一三五吃维生素", 20),
    )
    assert created.json()["accepted"] == 1
    item = client.get("/api/items").json()[0]
    assert item["title"] == "吃维生素"
    assert item["recurrence_type"] == "weekly"
    assert item["recurrence_val"] == "1,3,5"
    assert item["type"] == "list"

    completed = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("小黑板完成了吃维生素", 21),
    )
    assert completed.json()["accepted"] == 1
    item = client.get("/api/items?include_done=true").json()[0]
    assert item["status"] == "done"
    assert item["recurrence_type"] == "weekly"

    undone = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("小黑板撤销上一条", 22),
    )
    assert undone.json()["accepted"] == 1
    item = client.get("/api/items?include_done=true").json()[0]
    assert item["status"] == "active"

    deleted = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("小黑板取消吃维生素", 23),
    )
    assert deleted.json()["accepted"] == 1
    item = client.get("/api/items?include_done=true&include_archived=true").json()[0]
    assert item["status"] == "archived"

    undone = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("小黑板撤销上一条", 24),
    )
    assert undone.json()["accepted"] == 1
    item = client.get("/api/items?include_done=true&include_archived=true").json()[0]
    assert item["status"] == "active"


def test_voice_creates_interval_and_lunar_countdown(client):
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板记一下每3天浇花", 30),
    )
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板记一下农历八月十五妈妈生日", 31),
    )
    items = client.get("/api/items").json()
    flower = next(item for item in items if item["title"] == "浇花")
    assert flower["recurrence_type"] == "interval_days"
    assert flower["recurrence_val"] == "3"
    birthday = next(item for item in items if item["title"] == "妈妈生日")
    assert birthday["type"] == "countdown"
    assert birthday["is_lunar"] is True
    assert birthday["recurrence_type"] == "yearly"
    assert birthday["recurrence_val"] == "08-15"
    assert birthday["countdown_text"]


def test_voice_complete_does_not_archive_and_marks_done(client, monkeypatch):
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板记一下每3天浇花", 40),
    )
    item = client.get("/api/items").json()[0]
    calls = []

    async def fake_tts(text, *, account_id=None, device_id=None):
        calls.append((text, account_id, device_id))
        return True

    monkeypatch.setattr(client.app.state.services.songloft, "send_tts", fake_tts)
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板完成了浇花", 41),
    )
    updated = client.get("/api/items?include_done=true").json()[0]
    assert updated["status"] == "done"
    assert updated["recurrence_type"] == "interval_days"
    assert updated["recurrence_val"] == "3"
    assert calls
    assert len(calls[0][0]) <= 30
    assert calls[0][1] == "acc1"
    assert calls[0][2] == "dev1"
    assert item["id"] == updated["id"]


def test_voice_ambiguous_and_llm_guardrails(client, monkeypatch):
    client.post(
        "/api/items",
        json={"type": "list", "title": "交水费", "recurrence_type": "none"},
    )
    client.post(
        "/api/items",
        json={"type": "list", "title": "交水费通知", "recurrence_type": "none"},
    )
    ambiguous = client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板完成了水费", 52),
    )
    assert ambiguous.json()["accepted"] == 1
    active = client.get("/api/items").json()
    assert all(item["status"] == "active" for item in active)

    async def malicious_action(**kwargs):
        return VoiceAction(
            intent="complete_once",
            target_item_id="not-a-real-id",
            tts_reply="已完成",
        )

    monkeypatch.setattr(
        LLMService,
        "configured",
        property(lambda self: True),
    )
    monkeypatch.setattr(client.app.state.services.llm, "parse_action", malicious_action)
    before = client.get("/api/items?include_done=true").json()
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板完成了交水费", 53),
    )
    after = client.get("/api/items?include_done=true").json()
    assert all(item["status"] == "active" for item in after)
    assert len(before) == len(after)

    target = next(
        item["id"]
        for item in client.get("/api/items").json()
        if item["title"] == "交水费"
    )

    async def dangerous_delete(**kwargs):
        return VoiceAction(
            intent="delete_rule",
            target_item_id=target,
            tts_reply="已删除",
        )

    monkeypatch.setattr(client.app.state.services.llm, "parse_action", dangerous_delete)
    client.post(
        "/api/xiaoai/webhook",
        json=webhook_payload("看板完成了交水费", 54),
    )
    item = next(
        item
        for item in client.get("/api/items?include_done=true").json()
        if item["title"] == "交水费"
    )
    assert item["status"] == "done"


def test_ingest_text_and_image_without_llm(client):
    tomorrow = (now_local() + timedelta(days=1)).date()
    text = f"{tomorrow.month}月{tomorrow.day}日下午3点交水费"
    response = client.post("/api/ingest", data={"text": text})
    assert response.status_code == 200
    body = response.json()
    assert body["intent"] == "create"
    assert body["item"]["title"] == "交水费"

    image_response = client.post(
        "/api/ingest",
        data={"text": ""},
        files={"image": ("notice.jpg", b"fake-image-bytes", "image/jpeg")},
    )
    assert image_response.status_code == 503

