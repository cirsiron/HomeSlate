from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings
from app.services.weather import WeatherService

TZ = ZoneInfo("America/New_York")


def _open_meteo_settings(tmp_path: Path, *, unit: str = "F", locale: str = "en") -> Settings:
    return Settings(
        app_locale=locale,
        timezone="America/New_York",
        database_path=tmp_path / "homeslate-test.db",
        uploads_dir=tmp_path / "uploads",
        backup_dir=tmp_path / "backups",
        family_profile_path=tmp_path / "family_profile.yaml",
        weather_cache_path=tmp_path / "weather_cache.json",
        weather_enabled=True,
        weather_provider="open-meteo",
        weather_unit=unit,
        weather_city="Seattle",
        weather_active_start_hour=0,
        weather_active_end_hour=24,
        weather_alert_start_hour=0,
        weather_alert_end_hour=24,
        scheduler_enabled=False,
        feishu_enabled=False,
    )


def test_health_exposes_app_locale(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["locale"] == "zh-CN"


def test_open_meteo_geocode_forecast_fahrenheit_and_english_alert(tmp_path: Path):
    svc = WeatherService(_open_meteo_settings(tmp_path, unit="F", locale="en"))

    geo_resp = httpx.Response(
        200,
        json={"results": [{"name": "Seattle", "latitude": 47.6062, "longitude": -122.3321}]},
        request=httpx.Request("GET", "https://geocoding-api.open-meteo.com/v1/search"),
    )
    forecast_resp = httpx.Response(
        200,
        json={
            "current": {
                "time": "2027-01-01T08:00",
                "temperature_2m": 10.0,
                "relative_humidity_2m": 82,
                "weather_code": 61,
                "wind_speed_10m": 12.0,
            },
            "daily": {
                "time": ["2027-01-01", "2027-01-02"],
                "weather_code": [61, 0],
                "temperature_2m_max": [12.0, 4.0],
                "temperature_2m_min": [6.0, 0.0],
                "sunrise": ["2027-01-01T07:57", "2027-01-02T07:57"],
                "sunset": ["2027-01-01T16:28", "2027-01-02T16:29"],
                "uv_index_max": [1.0, 1.5],
            },
        },
        request=httpx.Request("GET", "https://api.open-meteo.com/v1/forecast"),
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.side_effect = [geo_resp, forecast_resp]
        result = asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 8, 0, tzinfo=TZ)))
        assert result["updated"] is True
        assert mock_get.call_count == 2

    snap = svc.get_snapshot(datetime(2027, 1, 1, 8, 5, tzinfo=TZ))
    assert snap["provider"] == "open-meteo"
    assert snap["unit"] == "F"
    assert snap["city"] == "Seattle"
    assert snap["weather"] == "Light rain"
    # 10°C == 50°F
    assert snap["temperature"] == 50.0
    assert snap["morning_alert"] is not None
    assert "Light rain" in snap["morning_alert"]["title"]
    assert "umbrella" in snap["morning_alert"]["title"]
