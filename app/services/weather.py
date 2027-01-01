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
_OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"
_OPEN_METEO_GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"

# WMO weather interpretation codes -> (zh-CN, en)
_WMO_LABELS: dict[int, tuple[str, str]] = {
    0: ("晴", "Clear"),
    1: ("晴间多云", "Mostly clear"),
    2: ("多云", "Partly cloudy"),
    3: ("阴", "Overcast"),
    45: ("雾", "Fog"),
    48: ("雾凇", "Rime fog"),
    51: ("毛毛雨", "Light drizzle"),
    53: ("毛毛雨", "Drizzle"),
    55: ("密毛毛雨", "Dense drizzle"),
    56: ("冻毛毛雨", "Freezing drizzle"),
    57: ("冻雨", "Heavy freezing drizzle"),
    61: ("小雨", "Light rain"),
    63: ("中雨", "Rain"),
    65: ("大雨", "Heavy rain"),
    66: ("冻雨", "Light freezing rain"),
    67: ("强冻雨", "Freezing rain"),
    71: ("小雪", "Light snow"),
    73: ("中雪", "Snow"),
    75: ("大雪", "Heavy snow"),
    77: ("雪粒", "Snow grains"),
    80: ("阵雨", "Rain showers"),
    81: ("强阵雨", "Moderate showers"),
    82: ("暴雨", "Violent showers"),
    85: ("阵雪", "Snow showers"),
    86: ("强阵雪", "Heavy snow showers"),
    95: ("雷阵雨", "Thunderstorm"),
    96: ("雷雨冰雹", "Thunderstorm & hail"),
    99: ("强雷雨冰雹", "Severe thunderstorm"),
}


def _is_en_locale(locale: str) -> bool:
    return (locale or "").strip().lower().startswith("en")


def _wmo_text(code: Any, *, english: bool = False) -> str:
    try:
        idx = int(code)
    except (TypeError, ValueError):
        return "Cloudy" if english else "多云"
    pair = _WMO_LABELS.get(idx, ("多云", "Cloudy"))
    return pair[1] if english else pair[0]


def _convert_temp(value: Any, unit: str) -> Any:
    if value is None or isinstance(value, bool):
        return None
    if unit.upper() != "F":
        return value
    try:
        return round(float(value) * 9.0 / 5.0 + 32.0, 1)
    except (TypeError, ValueError):
        return value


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
        if any(k in text for k in ("雪", "冰雹", "冻雨", "snow", "hail", "sleet", "freezing")):
            snow_match = snow_match or text
        elif any(k in text.lower() for k in ("雨", "rain", "shower", "drizzle", "thunderstorm")):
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
                "provider": self._provider_name(),
                "unit": self._unit_name(),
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

        unit = self._unit_name()
        forecast_out = [
            {
                **entry,
                "temp_max": _convert_temp(entry.get("temp_max"), unit),
                "temp_min": _convert_temp(entry.get("temp_min"), unit),
            }
            for entry in forecast
        ]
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
            "provider": self._provider_name(),
            "unit": unit,
            "morning_alert": morning_alert,
            "credits_remaining": _safe_int(self._cache.get("credits_remaining")),
            "province": data.get("province"),
            "city": data.get("city"),
            "district": data.get("district"),
            "adcode": data.get("adcode"),
            "weather": data.get("weather"),
            "weather_icon": str(data["weather_icon"]) if data.get("weather_icon") is not None else None,
            "temperature": _convert_temp(data.get("temperature"), unit),
            "temp_min": _convert_temp(data.get("temp_min"), unit),
            "temp_max": _convert_temp(data.get("temp_max"), unit),
            "wind_direction": data.get("wind_direction"),
            "wind_power": data.get("wind_power"),
            "humidity": data.get("humidity"),
            "forecast": forecast_out,
        }

    def _provider_name(self) -> str:
        raw = (self.settings.weather_provider or "uapi").strip().lower()
        return "open-meteo" if raw in ("open-meteo", "openmeteo", "open_meteo") else "uapi"

    def _unit_name(self) -> str:
        return "F" if (self.settings.weather_unit or "C").strip().upper() == "F" else "C"

    async def _fetch_open_meteo(
        self, client: httpx.AsyncClient
    ) -> tuple[dict[str, Any], int | None, dict[str, Any]]:
        english = _is_en_locale(self.settings.app_locale)
        cached_geo = (
            self._cache.get("geo")
            if isinstance(self._cache, dict) and isinstance(self._cache.get("geo"), dict)
            else {}
        )
        lat = self.settings.weather_lat
        lon = self.settings.weather_lon
        city_name = self.settings.weather_city or cached_geo.get("city") or ""

        if lat is None or lon is None:
            if (
                cached_geo.get("lat") is not None
                and cached_geo.get("lon") is not None
                and (not self.settings.weather_city or cached_geo.get("query") == self.settings.weather_city)
            ):
                lat = float(cached_geo["lat"])
                lon = float(cached_geo["lon"])
                city_name = cached_geo.get("city") or city_name
            elif self.settings.weather_city:
                geo_resp = await client.get(
                    _OPEN_METEO_GEOCODE_URL,
                    params={
                        "name": self.settings.weather_city.strip(),
                        "count": 1,
                        "language": "en" if english else "zh",
                    },
                )
                geo_resp.raise_for_status()
                results = geo_resp.json().get("results") or []
                if not results:
                    raise ValueError(f"Open-Meteo 未找到城市: {self.settings.weather_city}")
                first = results[0]
                lat = float(first["latitude"])
                lon = float(first["longitude"])
                city_name = str(first.get("name") or self.settings.weather_city)
            else:
                raise ValueError("Open-Meteo 需要配置 WEATHER_CITY 或 WEATHER_LAT / WEATHER_LON")

        resp = await client.get(
            _OPEN_METEO_FORECAST_URL,
            params={
                "latitude": lat,
                "longitude": lon,
                "current": "temperature_2m,relative_humidity_2m,weather_code,wind_speed_10m",
                "daily": "weather_code,temperature_2m_max,temperature_2m_min,sunrise,sunset,uv_index_max",
                "timezone": self.settings.timezone,
                "forecast_days": 7,
            },
        )
        resp.raise_for_status()
        raw = resp.json()
        cur = raw.get("current") or {}
        daily = raw.get("daily") or {}
        dates = daily.get("time") or []
        codes = daily.get("weather_code") or []
        maxes = daily.get("temperature_2m_max") or []
        mins = daily.get("temperature_2m_min") or []
        rises = daily.get("sunrise") or []
        sets = daily.get("sunset") or []
        uvs = daily.get("uv_index_max") or []

        forecast: list[dict[str, Any]] = []
        for idx, d_str in enumerate(dates[:7]):
            code_val = codes[idx] if idx < len(codes) else None
            cond_text = _wmo_text(code_val, english=english)
            forecast.append(
                {
                    "date": str(d_str),
                    "week": None,
                    "temp_max": maxes[idx] if idx < len(maxes) else None,
                    "temp_min": mins[idx] if idx < len(mins) else None,
                    "weather_day": cond_text,
                    "weather_night": cond_text,
                    "sunrise": str(rises[idx])[11:16] if idx < len(rises) and rises[idx] else None,
                    "sunset": str(sets[idx])[11:16] if idx < len(sets) and sets[idx] else None,
                    "uv_index": uvs[idx] if idx < len(uvs) else None,
                }
            )

        payload: dict[str, Any] = {
            "city": city_name or None,
            "district": None,
            "weather": _wmo_text(cur.get("weather_code"), english=english),
            "weather_icon": str(cur.get("weather_code")) if cur.get("weather_code") is not None else None,
            "temperature": cur.get("temperature_2m"),
            "temp_min": mins[0] if mins else None,
            "temp_max": maxes[0] if maxes else None,
            "humidity": cur.get("relative_humidity_2m"),
            "wind_direction": None,
            "wind_power": str(cur.get("wind_speed_10m")) if cur.get("wind_speed_10m") is not None else None,
            "report_time": cur.get("time"),
            "forecast": forecast,
        }
        geo_meta = {
            "lat": lat,
            "lon": lon,
            "city": city_name,
            "query": self.settings.weather_city,
        }
        return payload, None, geo_meta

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

            provider = self._provider_name()
            geo_meta: dict[str, Any] | None = None
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    if provider == "open-meteo":
                        payload, credits_remaining, geo_meta = await self._fetch_open_meteo(client)
                    else:
                        params: dict[str, str] = {"forecast": "true"}
                        if self.settings.weather_adcode:
                            params["adcode"] = self.settings.weather_adcode.strip()
                        elif self.settings.weather_city:
                            params["city"] = self.settings.weather_city.strip()

                        headers: dict[str, str] = {}
                        if self.settings.weather_api_key:
                            headers["Authorization"] = f"Bearer {self.settings.weather_api_key.strip()}"

                        response = await client.get(
                            self.settings.weather_api_url,
                            params=params,
                            headers=headers,
                        )
                        response.raise_for_status()
                        payload = response.json()
                        credits_remaining = _parse_credits_remaining(response.headers)
            except Exception as exc:
                logger.warning("获取天气失败，继续使用缓存: %s", exc)
                return {"updated": False, "reason": "error", "error": str(exc)}

            if not isinstance(payload, dict) or payload.get("temperature") is None:
                logger.warning("天气接口返回异常数据结构: %s", payload)
                return {"updated": False, "reason": "invalid_payload"}

            fetched_at = iso_datetime(current)
            history = self._updated_history(payload, current)
            record: dict[str, Any] = {
                "fetched_at": fetched_at,
                "credits_remaining": credits_remaining,
                "daily_history": history,
                "data": payload,
            }
            if geo_meta is not None:
                record["geo"] = geo_meta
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

        unit = self._unit_name()
        english = _is_en_locale(self.settings.app_locale)
        temp_range = ""
        if today_min is not None and today_max is not None:
            d_min = int(round(_convert_temp(today_min, unit)))
            d_max = int(round(_convert_temp(today_max, unit)))
            temp_range = f" ({d_min}°/{d_max}°)" if english else f"（{d_min}°/{d_max}°）"

        drop_display = (
            int(round(drop_c * 9.0 / 5.0)) if (drop_c is not None and unit == "F") else drop_c
        )

        if english:
            if drop_scope in ("max", "min") and precip_kind == "snow":
                title = f"{drop_display}°{unit} colder than yesterday with {precip_cond}{temp_range} — bundle up"
            elif drop_scope in ("max", "min") and precip_kind == "rain":
                title = f"{drop_display}°{unit} colder than yesterday with {precip_cond}{temp_range} — dress warm & bring an umbrella"
            elif drop_scope in ("max", "min"):
                title = f"{drop_display}°{unit} colder than yesterday{temp_range} — dress warm"
            elif drop_scope == "tomorrow" and precip_kind in ("rain", "snow"):
                title = f"{precip_cond} today; {drop_display}°{unit} drop tomorrow — grab an umbrella & jacket"
            elif drop_scope == "tomorrow":
                title = f"{drop_display}°{unit} temperature drop expected tomorrow{temp_range}"
            elif precip_kind == "snow":
                title = f"{precip_cond} expected today{temp_range} — watch your step & stay warm"
            else:
                title = f"{precip_cond} expected today{temp_range} — bring an umbrella"
        elif drop_scope in ("max", "min") and precip_kind == "snow":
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
