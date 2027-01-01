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
        "province": "北京市",
        "city": "北京市",
        "district": "朝阳区",
        "adcode": "110105",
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
        mock_get.return_value = _mock_response(temperature=8, remaining=1498)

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
        assert snap["credits_remaining"] == 1498

        # 07:44 -> 仍在 45 分钟缓存期内，不重复请求
        res_fresh = asyncio.run(
            svc.refresh_if_due(datetime(2027, 1, 1, 7, 44, tzinfo=TZ))
        )
        assert res_fresh["updated"] is False
        assert res_fresh["reason"] == "fresh"
        assert mock_get.call_count == 1

        # 07:45 -> 满 45 分钟，重新查询
        mock_get.return_value = _mock_response(temperature=9, remaining=1496)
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
    assert body["alert_window"] == "06:00-12:00"
    assert body["alert_drop_c"] == 6
    assert body["morning_alert"] is None
    assert body["refresh_minutes"] == 45


def test_morning_alert_rain_only_and_window_cutoff(tmp_path: Path) -> None:
    svc = WeatherService(_make_settings(tmp_path))
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        payload = _mock_response(temperature=10, weather="小雨")
        mock_get.return_value = payload
        asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 7, 30, tzinfo=TZ)))

        morning = svc.get_snapshot(datetime(2027, 1, 1, 8, 0, tzinfo=TZ))
        alert = morning["morning_alert"]
        assert alert is not None
        assert alert["kinds"] == ["rain"]
        assert "小雨" in alert["title"]
        assert "带伞" in alert["title"]

        # 12:00 起早间提醒自动收起
        afternoon = svc.get_snapshot(datetime(2027, 1, 1, 12, 0, tzinfo=TZ))
        assert afternoon["morning_alert"] is None

        # 05:59 尚未进入早间提醒窗口
        early = svc.get_snapshot(datetime(2027, 1, 1, 5, 59, tzinfo=TZ))
        assert early["morning_alert"] is None


def test_morning_alert_cooling_vs_yesterday_and_combined_rain(tmp_path: Path) -> None:
    svc = WeatherService(_make_settings(tmp_path))
    request = httpx.Request("GET", "https://uapis.cn/api/v1/misc/weather?forecast=true")

    yesterday_resp = httpx.Response(
        200,
        json={
            "city": "北京市",
            "weather": "晴",
            "temperature": 16,
            "temp_min": 6,
            "temp_max": 18,
            "forecast": [
                {
                    "date": "2026-12-31",
                    "temp_max": 18,
                    "temp_min": 6,
                    "weather_day": "晴",
                    "weather_night": "晴",
                }
            ],
        },
        request=request,
    )
    today_cooling_rain_resp = httpx.Response(
        200,
        json={
            "city": "北京市",
            "weather": "中雨",
            "temperature": 8,
            "temp_min": 2,
            "temp_max": 10,
            "forecast": [
                {
                    "date": "2027-01-01",
                    "temp_max": 10,
                    "temp_min": 2,
                    "weather_day": "中雨",
                    "weather_night": "多云",
                }
            ],
        },
        request=request,
    )

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = yesterday_resp
        asyncio.run(svc.refresh_if_due(datetime(2026, 12, 31, 14, 0, tzinfo=TZ)))

        mock_get.return_value = today_cooling_rain_resp
        asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 7, 15, tzinfo=TZ)))

        snap = svc.get_snapshot(datetime(2027, 1, 1, 8, 30, tzinfo=TZ))
        alert = snap["morning_alert"]
        assert alert is not None
        assert alert["kinds"] == ["cooling", "rain"]
        assert alert["drop_c"] == 8
        assert "降温 8°C" in alert["title"]
        assert "中雨" in alert["title"]
        assert "添衣带伞" in alert["title"]


def test_morning_alert_forecast_tomorrow_cooling_without_history(tmp_path: Path) -> None:
    svc = WeatherService(_make_settings(tmp_path))
    request = httpx.Request("GET", "https://uapis.cn/api/v1/misc/weather?forecast=true")
    resp = httpx.Response(
        200,
        json={
            "city": "北京市",
            "weather": "晴",
            "temperature": 12,
            "temp_min": 4,
            "temp_max": 15,
            "forecast": [
                {
                    "date": "2027-01-01",
                    "temp_max": 15,
                    "temp_min": 4,
                    "weather_day": "晴",
                    "weather_night": "多云",
                },
                {
                    "date": "2027-01-02",
                    "temp_max": 8,
                    "temp_min": 0,
                    "weather_day": "多云",
                    "weather_night": "晴",
                },
            ],
        },
        request=request,
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = resp
        asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 7, 10, tzinfo=TZ)))

        alert = svc.get_snapshot(datetime(2027, 1, 1, 8, 0, tzinfo=TZ))["morning_alert"]
        assert alert is not None
        assert alert["kinds"] == ["cooling"]
        assert alert["drop_c"] == 7
        assert "明日将降温 7°C" in alert["title"]


def test_morning_alert_ignores_mild_weather(tmp_path: Path) -> None:
    svc = WeatherService(_make_settings(tmp_path))
    request = httpx.Request("GET", "https://uapis.cn/api/v1/misc/weather?forecast=true")
    resp = httpx.Response(
        200,
        json={
            "city": "北京市",
            "weather": "晴",
            "temperature": 12,
            "temp_min": 5,
            "temp_max": 15,
            "forecast": [
                {
                    "date": "2027-01-01",
                    "temp_max": 15,
                    "temp_min": 5,
                    "weather_day": "晴",
                    "weather_night": "多云",
                },
                {
                    "date": "2027-01-02",
                    "temp_max": 11,
                    "temp_min": 3,
                    "weather_day": "多云",
                    "weather_night": "晴",
                },
            ],
        },
        request=request,
    )
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_get.return_value = resp
        asyncio.run(svc.refresh_if_due(datetime(2027, 1, 1, 7, 10, tzinfo=TZ)))
        assert svc.get_snapshot(datetime(2027, 1, 1, 8, 0, tzinfo=TZ))["morning_alert"] is None
