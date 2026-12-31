from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import httpx

from app.config import Settings
from app.services.songloft import SongloftClient


def _settings(tmp_path: Path, token: str | None = "test-token") -> Settings:
    return Settings(
        database_path=tmp_path / "homeslate-test.db",
        uploads_dir=tmp_path / "uploads",
        backup_dir=tmp_path / "backups",
        family_profile_path=tmp_path / "family_profile.yaml",
        weather_cache_path=tmp_path / "weather_cache.json",
        songloft_base_url="http://127.0.0.1:58091",
        songloft_token=token,
        scheduler_enabled=False,
        weather_enabled=False,
        feishu_enabled=False,
    )


def test_webhook_api_when_unconfigured(client) -> None:
    resp = client.get("/api/songloft/webhooks")
    assert resp.status_code == 200
    body = resp.json()
    assert body["configured"] is False
    assert body["webhooks"] == []

    post_resp = client.post(
        "/api/songloft/webhooks",
        json={"url": "http://homeslate:8000/api/xiaoai/webhook", "name": "HomeSlate"},
    )
    assert post_resp.status_code == 400


def test_songloft_register_webhook_is_idempotent(tmp_path: Path) -> None:
    client = SongloftClient(_settings(tmp_path))
    req = httpx.Request("GET", "http://127.0.0.1:58091/api/v1/jsplugin/miot/conversation/webhooks")

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get, patch(
        "httpx.AsyncClient.post", new_callable=AsyncMock
    ) as mock_post:
        # Case 1: already registered -> no POST
        mock_get.return_value = httpx.Response(
            200,
            json={"success": True, "data": [{"url": "http://homeslate:8000/api/xiaoai/webhook", "name": "HomeSlate"}]},
            request=req,
        )
        exists, hook = asyncio.run(
            client.register_webhook("http://homeslate:8000/api/xiaoai/webhook/")
        )
        assert exists is True
        assert hook is not None
        assert mock_post.call_count == 0

        # Case 2: not registered -> POST once
        mock_get.return_value = httpx.Response(
            200,
            json={"success": True, "data": []},
            request=req,
        )
        mock_post.return_value = httpx.Response(
            200,
            json={"success": True, "data": {"id": "wh-1", "url": "http://homeslate:8000/api/xiaoai/webhook"}},
            request=httpx.Request("POST", "http://127.0.0.1:58091/api/v1/jsplugin/miot/conversation/webhooks"),
        )
        exists, hook = asyncio.run(
            client.register_webhook("http://homeslate:8000/api/xiaoai/webhook")
        )
        assert exists is False
        assert hook["id"] == "wh-1"
        assert mock_post.call_count == 1
