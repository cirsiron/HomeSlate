from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx

from app.config import Settings
from app.services.weather import WeatherService

TZ = ZoneInfo("Asia/Shanghai")


def _make_settings(tmp_path: Path) -> Settings:
    return Settings(
        database_path=tmp_path / "homeslate-test.db",
        uploads_dir=tmp_path / "uploads",
        backup_dir=tmp_path / "backups",
        family_profile_path=tmp_path / "family_profile.yaml",
        weather_cache_path=tmp_path / "weather_cache.json",
        weather_enabled=True,
        weather_refresh_minutes=45,
        weather_active_start_hour=7,
        weather_active_end_hour=23,
        scheduler_enabled=False,
        feishu_enabled=False,
    )


def _mock_response(temperature: int = 8, weather: str = "多云", remaining: int = 1496):
    payload = {
        "province": "浙江省",
        "city": "杭州市",
        "district": "余杭区",
        "adcode": "330110",
        "weather": weather,
        "weather_icon": "101",
        "temperature": temperature,
        "temp_min": 0,
        "temp_max": 11,
        "wind_direction": "东北风",
        "wind_power": "4-5",
        "humidity": 66,
        "report_time": "2026-12-31 20:00:00",
        "forecast": [
            {
                "date": "2026-12-31",
                "week": "星期四",
                "temp_max": 11,
                "temp_min": 0,
                "weather_day": "多云",
                "weather_night": "小雨",
                "sunrise": "06:55",
                "sunset": "17:08",
                "uv_index": 1.3,
            }
        ],
    }
    request = httpx.Request("GET", "https://uapis.cn/api/v1/misc/weather?forecast=true")
    return httpx.Response(
        200,
        json=payload,
        headers={
            "ratelimit": f'"ip-daily";r=1995;t=100,"visitor-quota";r={remaining};uapi-unit="credits";t=100'
        },
        request=request,
    )


def test_active_window_boundaries(tmp_path: Path) -> None:
    svc = WeatherService(_make_settings(tmp_path))
    assert not svc.is_within_active_window(datetime(2026, 12, 31, 6, 59, tzinfo=TZ))
    assert svc.is_within_active_window(datetime(2026, 12, 31, 7, 0, tzinfo=TZ))
    assert svc.is_within_active_window(datetime(2026, 12, 31, 12, 30, tzinfo=TZ))
    assert svc.is_within_active_window(datetime(2026, 12, 31, 22, 59, tzinfo=TZ))
    assert not svc.is_within_active_window(datetime(2026, 12, 31, 23, 0, tzinfo=TZ))
    assert not svc.is_within_active_window(datetime(2026, 12, 31, 2, 15, tzinfo=TZ))


def test_skips_fetch_outside_window_and_respects_45min_cache(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    svc = WeatherService(settings)

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _mock_response(temperature=8, remaining=1496)

        # 23:05 -> 禁止查询
        res_night = asyncio.run(
            svc.refresh_if_due(datetime(2026, 12, 31, 23, 5, tzinfo=TZ))
        )
        assert res_night["updated"] is False
        assert res_night["reason"] == "outside_window"
        assert mock_get.call_count == 0

        # 07:00 -> 首次查询
        res_morning = asyncio.run(
            svc.refresh_if_due(datetime(2027, 1, 1, 7, 0, tzinfo=TZ))
        )
        assert res_morning["updated"] is True
        assert mock_get.call_count == 1
        snap = svc.get_snapshot(datetime(2027, 1, 1, 7, 10, tzinfo=TZ))
        assert snap["available"] is True
        assert snap["temperature"] == 8
        assert snap["temp_min"] == 0
        assert snap["temp_max"] == 11
        assert snap["credits_remaining"] == 1496

        # 07:44 -> 仍在 45 分钟缓存期内，不重复请求
        res_fresh = asyncio.run(
            svc.refresh_if_due(datetime(2027, 1, 1, 7, 44, tzinfo=TZ))
        )
        assert res_fresh["updated"] is False
        assert res_fresh["reason"] == "fresh"
        assert mock_get.call_count == 1

        # 07:45 -> 满 45 分钟，重新查询
        mock_get.return_value = _mock_response(temperature=9, remaining=1494)
        res_next = asyncio.run(
            svc.refresh_if_due(datetime(2027, 1, 1, 7, 45, tzinfo=TZ))
        )
        assert res_next["updated"] is True
        assert mock_get.call_count == 2
        assert svc.get_snapshot(datetime(2027, 1, 1, 7, 45, tzinfo=TZ))["temperature"] == 9


def test_error_preserves_existing_cache(tmp_path: Path) -> None:
    settings = _make_settings(tmp_path)
    svc = WeatherService(settings)

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = _mock_response(temperature=10, remaining=1490)
        asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 8, 0, tzinfo=TZ)))

        mock_get.side_effect = httpx.ConnectError("network down")
        res = asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 9, 0, tzinfo=TZ)))
        assert res["updated"] is False
        assert res["reason"] == "error"
        assert svc.get_snapshot(datetime(2027, 1, 1, 9, 0, tzinfo=TZ))["temperature"] == 10


def test_weather_api_endpoint_reads_cache(client) -> None:
    response = client.get("/api/weather")
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is False
    assert body["active_window"] == "07:00-23:00"
    assert body["refresh_minutes"] == 45
