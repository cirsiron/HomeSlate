from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "HomeSlate"
    app_locale: str = "zh-CN"
    host: str = "0.0.0.0"
    port: int = 8000
    timezone: str = "Asia/Shanghai"

    database_path: Path = BASE_DIR / "data" / "homeslate.db"
    family_profile_path: Path = BASE_DIR / "family_profile.yaml"
    frontend_dist_path: Path = BASE_DIR / "frontend" / "dist"
    uploads_dir: Path = BASE_DIR / "data" / "uploads"
    album_dir: Path = BASE_DIR / "data" / "album"

    scheduler_enabled: bool = True
    sse_heartbeat_seconds: int = 30

    llm_api_base: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0

    songloft_base_url: str | None = "http://127.0.0.1:58091"
    songloft_token: str | None = None
    songloft_tts_path: str = "/api/v1/jsplugin/miot/mina/tts"
    songloft_health_path: str = "/api/v1/jsplugin/miot/mina/devices"
    songloft_webhook_path: str = "/api/v1/jsplugin/miot/conversation/webhooks"
    songloft_account_id: str | None = None
    songloft_device_id: str | None = None

    backup_enabled: bool = True
    backup_dir: Path = BASE_DIR / "data" / "backups"
    backup_hour: int = 3
    backup_keep_days: int = 14

    health_check_enabled: bool = True
    health_check_hour: int = 9
    health_alert_webhook: str | None = None

    morning_briefing_enabled: bool = True
    morning_briefing_hour: int = 8
    morning_briefing_minute: int = 30

    feishu_enabled: bool = False
    feishu_app_id: str | None = None
    feishu_app_secret: str | None = None
    feishu_domain: str = "https://open.feishu.cn"

    weather_enabled: bool = True
    weather_provider: str = "uapi"  # "uapi" | "open-meteo"
    weather_unit: str = "C"  # "C" | "F"
    weather_lat: float | None = None
    weather_lon: float | None = None
    weather_api_url: str = "https://uapis.cn/api/v1/misc/weather"
    weather_api_key: str | None = None
    weather_city: str | None = None
    weather_adcode: str | None = None
    weather_cache_path: Path = BASE_DIR / "data" / "weather_cache.json"
    weather_refresh_minutes: int = 45
    weather_active_start_hour: int = 7
    weather_active_end_hour: int = 23
    weather_alert_enabled: bool = True
    weather_alert_drop_c: int = 6
    weather_alert_start_hour: int = 6
    weather_alert_end_hour: int = 12


@lru_cache
def get_settings() -> Settings:
    return Settings()

