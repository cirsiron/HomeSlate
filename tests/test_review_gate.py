from __future__ import annotations

from datetime import timedelta

from app.schemas import ItemCreate, NewItemSchema, VoiceAction
from app.services.llm import LLMService
from app.services.review_gate import assess_review_gate, title_similarity
from app.time_utils import iso_datetime, now_local


def test_title_similarity_and_reschedule_detection():
    assert title_similarity("社区儿保体检", "社区儿保体检改到周五") > 0.55
    assert title_similarity("买牛奶", "更换净水器滤芯") < 0.3


def test_low_risk_list_goes_straight_to_board(client):
    resp = client.post("/api/ingest", data={"text": "买生抽"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["needs_review"] is False
    assert body["item"] is not None
    assert body["item"]["title"] == "生抽" or "生抽" in body["item"]["title"]
    assert body["item"]["source_channel"] == "admin"
    assert client.get("/api/pending/count").json()["pending"] == 0


def test_medical_dosage_triggers_pending_gate_and_approve_with_override(client):
    resp = client.post("/api/ingest", data={"text": "布洛芬混悬液 每次5ml 退烧"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["needs_review"] is True
    assert body["intent"] == "pending_review"
    assert body["item"] is None
    pending = body["pending_action"]
    assert pending["risk_level"] == "high"
    assert "medical_dosage" in pending["reasons"]

    # Board & health report pending_count = 1
    assert client.get("/api/board").json()["pending_count"] == 1
    assert client.get("/api/health").json()["pending_count"] == 1

    # No item on active board yet
    assert client.get("/api/items").json() == []

    # Approve with inline parent edit (fix title)
    approved = client.post(
        f"/api/pending/{pending['id']}/approve",
        json={"mode": "apply", "payload": {"title": "布洛芬混悬液（4ml）", "keep_active_on_complete": True}},
    )
    assert approved.status_code == 200
    item = approved.json()["item"]
    assert item["title"] == "布洛芬混悬液（4ml）"
    assert item["keep_active_on_complete"] is True
    assert item["source_channel"] == "admin"
    assert "布洛芬" in (item["source_raw"] or "")
    assert client.get("/api/pending/count").json()["pending"] == 0


def test_reschedule_merge_diff_apply_and_keep_both(client):
    now = now_local()
    orig_due = iso_datetime((now + timedelta(days=2)).replace(hour=14, minute=0, second=0, microsecond=0))
    created = client.post(
        "/api/items",
        json={
            "type": "event",
            "title": "社区儿保体检",
            "due_at": orig_due,
            "recurrence_type": "none",
        },
    )
    assert created.status_code == 201
    target_id = created.json()["id"]

    # Reschedule phrase hits dedup & reschedule gate
    resched = client.post(
        "/api/ingest",
        data={"text": "社区儿保体检改到明天上午9点"},
    )
    assert resched.status_code == 200
    body = resched.json()
    assert body["needs_review"] is True
    pending = body["pending_action"]
    assert pending["action_kind"] == "update"
    assert pending["target_item_id"] == target_id
    assert "reschedule_detected" in pending["reasons"]
    assert any(d["field"] == "due_at" for d in pending["diff"])

    # Approve as merge update -> count stays 1, due_at updated
    merged = client.post(f"/api/pending/{pending['id']}/approve", json={"mode": "apply"})
    assert merged.status_code == 200
    assert merged.json()["item"]["id"] == target_id
    items_after = client.get("/api/items").json()
    assert len(items_after) == 1
    assert items_after[0]["title"] == "社区儿保体检"
    assert "09:00" in items_after[0]["due_at"]

    # Second duplicate approved with keep_both -> count becomes 2
    dup2 = client.post("/api/ingest", data={"text": "社区儿保体检"})
    assert dup2.json()["needs_review"] is True
    kept = client.post(
        f"/api/pending/{dup2.json()['pending_action']['id']}/approve",
        json={"mode": "keep_both"},
    )
    assert kept.status_code == 200
    assert len(client.get("/api/items").json()) == 2


def test_image_ingest_provenance_and_dismiss(client, monkeypatch):
    async def fake_parse(**kwargs):
        return VoiceAction(
            intent="create",
            new_item=NewItemSchema(
                type="event",
                title="疫苗接种",
                due_at=iso_datetime((now_local() + timedelta(days=3)).replace(hour=10, minute=0)),
                keep_active_on_complete=False,
            ),
            tts_reply="已识别疫苗接种",
        )

    monkeypatch.setattr(LLMService, "configured", property(lambda self: True))
    monkeypatch.setattr(client.app.state.services.llm, "parse_action", fake_parse)

    resp = client.post(
        "/api/ingest",
        data={"text": "社区通知"},
        files={"image": ("notice.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["needs_review"] is True
    pending = body["pending_action"]
    assert "image_extract" in pending["reasons"]
    filename = pending["source_image"]
    assert filename and "/" not in filename

    # Safe image serving
    img_resp = client.get(f"/api/uploads/{filename}")
    assert img_resp.status_code == 200
    assert img_resp.content.startswith(b"\x89PNG")

    # Reject path traversal
    bad = client.get("/api/uploads/..secret.png")
    assert bad.status_code == 400

    # Dismiss leaves board empty
    dismissed = client.post(f"/api/pending/{pending['id']}/dismiss")
    assert dismissed.status_code == 200
    assert dismissed.json()["status"] == "dismissed"
    assert client.get("/api/items").json() == []
    assert client.get("/api/pending/count").json()["pending"] == 0


def test_pure_assess_gate_defaults():
    now = now_local()
    decision = assess_review_gate(
        ItemCreate(type="list", title="牛奶").model_dump(),
        [],
        raw_text="买牛奶",
    )
    assert decision.needs_review is False
