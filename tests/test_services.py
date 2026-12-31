from __future__ import annotations

import json

import pytest

from app.services.events import EventBroker
from app.services.feishu import parse_feishu_event


@pytest.mark.asyncio
async def test_event_broker_publishes_revision():
    broker = EventBroker()
    queue = broker.subscribe()
    revision = broker.publish("items_changed", reason="test")
    event = await queue.get()
    assert revision == 1
    assert event["type"] == "items_changed"
    assert event["revision"] == 1
    broker.unsubscribe(queue)


def test_parse_feishu_text_image_and_ignore_app():
    text_payload = {
        "event": {
            "sender": {"sender_type": "user"},
            "message": {
                "message_id": "m1",
                "message_type": "text",
                "chat_id": "c1",
                "content": json.dumps({"text": "@_user_1 明天交水费"}, ensure_ascii=False),
            },
        }
    }
    incoming = parse_feishu_event(text_payload)
    assert incoming is not None
    assert incoming.text == "明天交水费"

    image_payload = {
        "event": {
            "sender": {"sender_type": "user"},
            "message": {
                "message_id": "m2",
                "message_type": "image",
                "content": json.dumps({"image_key": "img_123"}),
            },
        }
    }
    image = parse_feishu_event(image_payload)
    assert image is not None
    assert image.image_key == "img_123"

    app_payload = {
        "event": {
            "sender": {"sender_type": "app"},
            "message": {
                "message_id": "m3",
                "message_type": "text",
                "content": json.dumps({"text": "bot"}),
            },
        }
    }
    assert parse_feishu_event(app_payload) is None

