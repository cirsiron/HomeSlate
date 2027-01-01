from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timedelta
from typing import Any

import httpx

from app.config import Settings
from app.services.events import EventBroker
from app.time_utils import iso_datetime, local_date, now_local, parse_datetime

logger = logging.getLogger(__name__)

_QUOTA_RE = re.compile(r'"visitor-quota";\s*r=(\d+)')


def _parse_credits_remaining(headers: httpx.Headers) -> int | None:
    raw = headers.get("ratelimit") or headers.get("RateLimit")
    if not raw:
        return None
    match = _QUOTA_RE.search(raw)
    if not match:
        return None
    try:
        return int(match.group(1))
    except ValueError:
        return None


def _safe_int(value: Any) -> int | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _safe_float(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _pick_precip_condition(conditions: list[str]) -> tuple[str | None, str | None]:
    """Return (kind, matched_condition) where kind is 'snow' | 'rain' | None."""
    snow_match: str | None = None
    rain_match: str | None = None
    for raw in conditions:
        text = str(raw or "").strip()
        if not text or "无雨" in text or "无雪" in text or "雨停" in text:
            continue
        if any(k in text for k in ("雪", "冰雹", "冻雨")):
            snow_match = snow_match or text
        elif "雨" in text:
            rain_match = rain_match or text
    if snow_match:
        return "snow", snow_match
    if rain_match:
        return "rain", rain_match
    return None, None


class WeatherService:
    def __init__(self, settings: Settings, broker: EventBroker | None = None) -> None:
        self.settings = settings
        self.broker = broker
        self._lock = asyncio.Lock()
        self._cache: dict[str, Any] | None = self._load_cache()

    @property
    def enabled(self) -> bool:
        return bool(self.settings.weather_enabled)

    @property
    def active_window_label(self) -> str:
        return f"{self.settings.weather_active_start_hour:02d}:00-{self.settings.weather_active_end_hour:02d}:00"

    @property
    def alert_window_label(self) -> str:
        return f"{self.settings.weather_alert_start_hour:02d}:00-{self.settings.weather_alert_end_hour:02d}:00"

    def is_within_alert_window(self, now: datetime | None = None) -> bool:
        current = now or now_local()
        start = self.settings.weather_alert_start_hour
        end = self.settings.weather_alert_end_hour
        hour = current.hour
        if start == end:
            return True
        if start < end:
            return start <= hour < end
        return hour >= start or hour < end

    def is_within_active_window(self, now: datetime | None = None) -> bool:
        current = now or now_local()
        start = self.settings.weather_active_start_hour
        end = self.settings.weather_active_end_hour
        hour = current.hour
        if start == end:
            return True
        if start < end:
            return start <= hour < end
        return hour >= start or hour < end

    def is_stale(self, now: datetime | None = None) -> bool:
        if not self._cache:
            return True
        fetched_at = parse_datetime(self._cache.get("fetched_at"))
        if fetched_at is None:
            return True
        current = now or now_local()
        interval = timedelta(minutes=max(1, self.settings.weather_refresh_minutes))
        return (current - fetched_at) >= interval

    def get_snapshot(self, now: datetime | None = None) -> dict[str, Any]:
        current = now or now_local()
        in_window = self.is_within_active_window(current)
        if not self._cache or not isinstance(self._cache.get("data"), dict):
            return {
                "available": False,
                "stale": True,
                "in_active_window": in_window,
                "fetched_at": None,
                "report_time": None,
                "refresh_minutes": self.settings.weather_refresh_minutes,
                "active_window": self.active_window_label,
                "alert_window": self.alert_window_label,
                "alert_drop_c": self.settings.weather_alert_drop_c,
                "morning_alert": None,
                "credits_remaining": None,
                "forecast": [],
            }

        data = self._cache["data"]
        forecast_raw = data.get("forecast")
        forecast = []
        if isinstance(forecast_raw, list):
            for entry in forecast_raw[:7]:
                if not isinstance(entry, dict) or not entry.get("date"):
                    continue
                forecast.append(
                    {
                        "date": str(entry.get("date")),
                        "week": entry.get("week"),
                        "temp_max": entry.get("temp_max"),
                        "temp_min": entry.get("temp_min"),
                        "weather_day": entry.get("weather_day"),
                        "weather_night": entry.get("weather_night"),
                        "sunrise": entry.get("sunrise"),
                        "sunset": entry.get("sunset"),
                        "uv_index": entry.get("uv_index"),
                    }
                )

        morning_alert = self._compute_morning_alert(data, forecast, current)
        return {
            "available": True,
            "stale": self.is_stale(current),
            "in_active_window": in_window,
            "fetched_at": self._cache.get("fetched_at"),
            "report_time": data.get("report_time"),
            "refresh_minutes": self.settings.weather_refresh_minutes,
            "active_window": self.active_window_label,
            "alert_window": self.alert_window_label,
            "alert_drop_c": self.settings.weather_alert_drop_c,
            "morning_alert": morning_alert,
            "credits_remaining": _safe_int(self._cache.get("credits_remaining")),
            "province": data.get("province"),
            "city": data.get("city"),
            "district": data.get("district"),
            "adcode": data.get("adcode"),
            "weather": data.get("weather"),
            "weather_icon": str(data["weather_icon"]) if data.get("weather_icon") is not None else None,
            "temperature": data.get("temperature"),
            "temp_min": data.get("temp_min"),
            "temp_max": data.get("temp_max"),
            "wind_direction": data.get("wind_direction"),
            "wind_power": data.get("wind_power"),
            "humidity": data.get("humidity"),
            "forecast": forecast,
        }

    async def refresh_if_due(
        self,
        now: datetime | None = None,
        *,
        force: bool = False,
    ) -> dict[str, Any]:
        current = now or now_local()
        if not self.enabled:
            return {"updated": False, "reason": "disabled"}
        if not force and not self.is_within_active_window(current):
            return {"updated": False, "reason": "outside_window"}
        if not force and not self.is_stale(current):
            return {"updated": False, "reason": "fresh"}

        async with self._lock:
            current = now or now_local()
            if not force and not self.is_within_active_window(current):
                return {"updated": False, "reason": "outside_window"}
            if not force and not self.is_stale(current):
                return {"updated": False, "reason": "fresh"}

            params: dict[str, str] = {"forecast": "true"}
            if self.settings.weather_adcode:
                params["adcode"] = self.settings.weather_adcode.strip()
            elif self.settings.weather_city:
                params["city"] = self.settings.weather_city.strip()

            headers: dict[str, str] = {}
            if self.settings.weather_api_key:
                headers["Authorization"] = f"Bearer {self.settings.weather_api_key.strip()}"

            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    response = await client.get(
                        self.settings.weather_api_url,
                        params=params,
                        headers=headers,
                    )
                    response.raise_for_status()
                    payload = response.json()
            except Exception as exc:
                logger.warning("获取天气失败，继续使用缓存: %s", exc)
                return {"updated": False, "reason": "error", "error": str(exc)}

            if not isinstance(payload, dict) or payload.get("temperature") is None:
                logger.warning("天气接口返回异常数据结构: %s", payload)
                return {"updated": False, "reason": "invalid_payload"}

            credits_remaining = _parse_credits_remaining(response.headers)
            fetched_at = iso_datetime(current)
            history = self._updated_history(payload, current)
            record = {
                "fetched_at": fetched_at,
                "credits_remaining": credits_remaining,
                "daily_history": history,
                "data": payload,
            }
            self._cache = record
            self._save_cache(record)

            logger.info(
                "天气已更新：%s%s %s %s° (%s°/%s°)，剩余积分=%s",
                payload.get("city") or "",
                payload.get("district") or "",
                payload.get("weather") or "",
                payload.get("temperature"),
                payload.get("temp_min"),
                payload.get("temp_max"),
                credits_remaining,
            )
            if self.broker is not None:
                self.broker.publish(
                    "weather_updated",
                    fetched_at=fetched_at,
                    city=payload.get("city"),
                )
            return {"updated": True, "reason": "ok", "fetched_at": fetched_at}

    def _updated_history(
        self, payload: dict[str, Any], current: datetime
    ) -> dict[str, dict[str, Any]]:
        raw_history = (
            self._cache.get("daily_history")
            if isinstance(self._cache, dict)
            and isinstance(self._cache.get("daily_history"), dict)
            else {}
        )
        history: dict[str, dict[str, Any]] = {
            str(k): dict(v) for k, v in raw_history.items() if isinstance(v, dict)
        }
        today_str = local_date(current).isoformat()
        t_min = _safe_float(payload.get("temp_min"))
        t_max = _safe_float(payload.get("temp_max"))
        if t_min is not None or t_max is not None:
            history[today_str] = {
                "temp_min": t_min,
                "temp_max": t_max,
                "weather": payload.get("weather"),
            }
        # 只保留最近 7 天，避免缓存膨胀
        keep_keys = sorted(history.keys())[-7:]
        return {k: history[k] for k in keep_keys}

    def _compute_morning_alert(
        self,
        data: dict[str, Any],
        forecast: list[dict[str, Any]],
        current: datetime,
    ) -> dict[str, Any] | None:
        if not self.settings.weather_alert_enabled:
            return None
        if not self.is_within_alert_window(current):
            return None

        today = local_date(current)
        today_str = today.isoformat()
        yesterday_str = (today - timedelta(days=1)).isoformat()
        tomorrow_str = (today + timedelta(days=1)).isoformat()

        by_date = {str(entry.get("date")): entry for entry in forecast if entry.get("date")}
        today_fc = by_date.get(today_str)
        tomorrow_fc = by_date.get(tomorrow_str)

        today_max = _safe_float(data.get("temp_max"))
        if today_max is None and today_fc:
            today_max = _safe_float(today_fc.get("temp_max"))
        today_min = _safe_float(data.get("temp_min"))
        if today_min is None and today_fc:
            today_min = _safe_float(today_fc.get("temp_min"))

        history = (
            self._cache.get("daily_history")
            if isinstance(self._cache, dict)
            and isinstance(self._cache.get("daily_history"), dict)
            else {}
        )
        yesterday_temps = history.get(yesterday_str) or by_date.get(yesterday_str) or {}
        y_max = _safe_float(yesterday_temps.get("temp_max"))
        y_min = _safe_float(yesterday_temps.get("temp_min"))

        threshold = max(1, int(self.settings.weather_alert_drop_c))
        drop_c: int | None = None
        drop_scope: str | None = None  # "max" | "min" | "tomorrow"

        drop_max = (y_max - today_max) if (y_max is not None and today_max is not None) else 0.0
        drop_min = (y_min - today_min) if (y_min is not None and today_min is not None) else 0.0
        if max(drop_max, drop_min) >= threshold:
            if drop_max >= drop_min:
                drop_c = int(round(drop_max))
                drop_scope = "max"
            else:
                drop_c = int(round(drop_min))
                drop_scope = "min"
        elif tomorrow_fc and today_max is not None:
            tom_max = _safe_float(tomorrow_fc.get("temp_max"))
            if tom_max is not None and (today_max - tom_max) >= threshold:
                drop_c = int(round(today_max - tom_max))
                drop_scope = "tomorrow"

        precip_candidates = [str(data.get("weather") or "")]
        if today_fc:
            precip_candidates.append(str(today_fc.get("weather_day") or ""))
            precip_candidates.append(str(today_fc.get("weather_night") or ""))
        precip_kind, precip_cond = _pick_precip_condition(precip_candidates)

        kinds: list[str] = []
        if drop_c is not None:
            kinds.append("cooling")
        if precip_kind is not None:
            kinds.append(precip_kind)
        if not kinds:
            return None

        temp_range = ""
        if today_min is not None and today_max is not None:
            temp_range = f"（{int(round(today_min))}°/{int(round(today_max))}°）"

        if drop_scope in ("max", "min") and precip_kind == "snow":
            title = f"今日较昨日降温 {drop_c}°C 且有{precip_cond}{temp_range}，注意防滑保暖"
        elif drop_scope in ("max", "min") and precip_kind == "rain":
            title = f"今日较昨日降温 {drop_c}°C 且有{precip_cond}{temp_range}，出门记得添衣带伞"
        elif drop_scope == "max":
            title = f"今日最高温较昨日降温 {drop_c}°C{temp_range}，出门记得添衣"
        elif drop_scope == "min":
            title = f"早晚较昨日降温 {drop_c}°C{temp_range}，出门注意保暖"
        elif drop_scope == "tomorrow" and precip_kind == "snow":
            title = f"今日有{precip_cond}，明日将降温 {drop_c}°C，注意防滑并备厚衣"
        elif drop_scope == "tomorrow" and precip_kind == "rain":
            title = f"今日有{precip_cond}，明日将降温 {drop_c}°C，记得带伞并备厚衣"
        elif drop_scope == "tomorrow":
            title = f"明日将降温 {drop_c}°C{temp_range}，提前备好厚外套"
        elif precip_kind == "snow":
            title = f"今日有{precip_cond}{temp_range}，出门注意防滑保暖"
        else:
            title = f"今日有{precip_cond}{temp_range}，出门记得带伞"

        return {
            "id": f"weather:{today_str}:{'+'.join(kinds)}",
            "title": title,
            "kinds": kinds,
            "drop_c": drop_c,
            "condition": precip_cond,
        }

    def _load_cache(self) -> dict[str, Any] | None:
        path = self.settings.weather_cache_path
        if not path.is_file():
            return None
        try:
            content = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(content, dict) and isinstance(content.get("data"), dict):
                return content
        except Exception as exc:
            logger.warning("读取天气缓存失败: %s", exc)
        return None

    def _save_cache(self, record: dict[str, Any]) -> None:
        path = self.settings.weather_cache_path
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            tmp = path.with_suffix(".json.tmp")
            tmp.write_text(
                json.dumps(record, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(path)
        except OSError as exc:
            logger.warning("写入天气缓存失败: %s", exc)
