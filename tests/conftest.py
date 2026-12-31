from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        database_path=tmp_path / "homeslate-test.db",
        uploads_dir=tmp_path / "uploads",
        backup_dir=tmp_path / "backups",
        family_profile_path=tmp_path / "family_profile.yaml",
        weather_cache_path=tmp_path / "weather_cache.json",
        weather_enabled=False,
        scheduler_enabled=False,
        feishu_enabled=False,
        songloft_base_url="http://127.0.0.1:58091",
        songloft_token=None,
        llm_api_base=None,
        llm_api_key=None,
    )


@pytest.fixture
def app(settings: Settings):
    return create_app(settings)


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client

