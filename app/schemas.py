from __future__ import annotations

import re
from datetime import date
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.time_utils import iso_datetime

ItemType = Literal["highlight", "event", "list", "countdown"]
RecurrenceType = Literal["none", "daily", "weekly", "monthly", "yearly", "interval_days"]
ItemStatus = Literal["active", "done", "archived"]
CountdownMode = Literal["down", "up"]
CompletionSource = Literal["tablet", "voice", "admin", "feishu"]

_WEEKDAY_MAP = {
    "1": 1,
    "2": 2,
    "3": 3,
    "4": 4,
    "5": 5,
    "6": 6,
    "7": 7,
    "一": 1,
    "二": 2,
    "三": 3,
    "四": 4,
    "五": 5,
    "六": 6,
    "日": 7,
    "天": 7,
    "mon": 1,
    "tue": 2,
    "wed": 3,
    "thu": 4,
    "fri": 5,
    "sat": 6,
    "sun": 7,
}


def normalize_iso(value: object) -> object:
    if value is None or value == "":
        return None
    return iso_datetime(str(value))


def normalize_recurrence_val(
    recurrence_type: RecurrenceType, recurrence_val: str | None
) -> str | None:
    if recurrence_type == "none":
        return None
    if recurrence_type == "daily":
        return None
    if recurrence_val is None or str(recurrence_val).strip() == "":
        return None

    raw = str(recurrence_val).strip()
    if recurrence_type == "weekly":
        tokens = [token for token in re.split(r"[,，、/\s]+", raw) if token]
        if len(tokens) == 1:
            token = tokens[0].removeprefix("周").removeprefix("星期")
            if len(token) > 1 and all(ch in "一二三四五六日天" for ch in token):
                tokens = list(token)
            else:
                tokens = [token]
        values: set[int] = set()
        for token in tokens:
            cleaned = token.removeprefix("周").removeprefix("星期").lower()
            if cleaned not in _WEEKDAY_MAP:
                raise ValueError(f"weekly 只接受 1-7 或周一至周日: {raw}")
            values.add(_WEEKDAY_MAP[cleaned])
        return ",".join(str(v) for v in sorted(values))

    if recurrence_type == "monthly":
        match = re.search(r"\d+", raw)
        if not match:
            raise ValueError(f"monthly 需要 1-31 的日期: {raw}")
        day = int(match.group())
        if not 1 <= day <= 31:
            raise ValueError("monthly 日期必须在 1-31 之间")
        return str(day)

    if recurrence_type == "yearly":
        match = re.fullmatch(r"(\d{1,2})[-/.月](\d{1,2})日?", raw)
        if not match:
            raise ValueError(f"yearly 需要 MM-DD 格式: {raw}")
        month, day = int(match.group(1)), int(match.group(2))
        if not 1 <= month <= 12:
            raise ValueError("yearly 月份必须在 01-12 之间")
        if not 1 <= day <= 31:
            raise ValueError("yearly 日期必须在 01-31 之间")
        try:
            date(2024 if month == 2 and day == 29 else 2025, month, day)
        except ValueError as exc:
            raise ValueError(f"无效的年度日期: {raw}") from exc
        return f"{month:02d}-{day:02d}"

    if recurrence_type == "interval_days":
        match = re.search(r"\d+", raw)
        if not match:
            raise ValueError(f"interval_days 需要正整数天数: {raw}")
        days = int(match.group())
        if days < 1:
            raise ValueError("interval_days 必须大于 0")
        return str(days)

    return None


class ItemFields(BaseModel):
    type: ItemType
    title: str = Field(min_length=1, max_length=200)
    due_at: str | None = None
    remind_at: str | None = None
    recurrence_type: RecurrenceType = "none"
    recurrence_val: str | None = None
    is_lunar: bool = False
    countdown_mode: CountdownMode = "down"
    remind_before_days: int = Field(default=0, ge=0, le=365)
    keep_active_on_complete: bool = False
    source_raw: str | None = Field(default=None, max_length=4000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("标题不能为空")
        return value

    @field_validator("due_at", "remind_at", mode="before")
    @classmethod
    def normalize_times(cls, value: object) -> object:
        return normalize_iso(value)

    @model_validator(mode="after")
    def normalize_recurrence(self) -> "ItemFields":
        if self.recurrence_type == "yearly" and self.recurrence_val is None:
            if self.due_at and not self.is_lunar:
                self.recurrence_val = str(self.due_at)[5:10]
        if self.recurrence_type not in ("none", "daily") and self.recurrence_val is None:
            if not (
                self.is_lunar
                and self.type in ("countdown", "event", "highlight", "list")
                and self.due_at is not None
            ):
                raise ValueError("重复规则需要 recurrence_val")
        self.recurrence_val = normalize_recurrence_val(
            self.recurrence_type, self.recurrence_val
        )
        if self.is_lunar and self.recurrence_type not in ("none", "yearly"):
            raise ValueError("农历目前仅支持每年重复")
        if self.type == "countdown" and self.is_lunar and self.recurrence_type == "none":
            self.recurrence_type = "yearly"
        return self


class ItemCreate(ItemFields):
    pass


class ItemUpdate(BaseModel):
    type: ItemType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_at: str | None = None
    remind_at: str | None = None
    recurrence_type: RecurrenceType | None = None
    recurrence_val: str | None = None
    is_lunar: bool | None = None
    countdown_mode: CountdownMode | None = None
    remind_before_days: int | None = Field(default=None, ge=0, le=365)
    keep_active_on_complete: bool | None = None
    status: ItemStatus | None = None
    source_raw: str | None = Field(default=None, max_length=4000)

    @field_validator("title")
    @classmethod
    def strip_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        if not value:
            raise ValueError("标题不能为空")
        return value

    @field_validator("due_at", "remind_at", mode="before")
    @classmethod
    def normalize_times(cls, value: object) -> object:
        return normalize_iso(value)


class ItemOut(ItemFields):
    id: str
    status: ItemStatus
    source_image: str | None = None
    source_channel: str | None = None
    created_at: str
    updated_at: str
    completed_at: str | None = None
    archived_at: str | None = None
    remind_notified_at: str | None = None
    is_recurring: bool = False
    days_delta: int | None = None
    countdown_text: str | None = None
    alert_active: bool = False
    target_date: str | None = None
    today_count: int = 0
    last_completed_at: str | None = None


class PendingDiffFieldOut(BaseModel):
    field: str
    before: object = None
    after: object = None


class PendingActionOut(BaseModel):
    id: str
    action_kind: Literal["create", "update", "delete_rule"]
    target_item_id: str | None = None
    target_item: ItemOut | None = None
    payload: dict
    reasons: list[str] = Field(default_factory=list)
    risk_level: Literal["low", "medium", "high"] = "medium"
    diff: list[PendingDiffFieldOut] = Field(default_factory=list)
    source_raw: str | None = None
    source_image: str | None = None
    source_channel: str = "admin"
    status: Literal["pending", "approved", "kept_both", "dismissed"] = "pending"
    created_at: str
    resolved_at: str | None = None


class PendingApproveRequest(BaseModel):
    mode: Literal["apply", "keep_both"] = "apply"
    payload: dict | None = None


class PendingApproveResponse(BaseModel):
    ok: bool
    mode: str
    item: ItemOut | None = None
    pending: PendingActionOut


class CompletionLogOut(BaseModel):
    id: str
    item_id: str
    item_title: str
    item_type: ItemType
    completed_at: str
    source: CompletionSource = "tablet"
    reverted_at: str | None = None
    note: str | None = None


class CompletionLogCreate(BaseModel):
    item_id: str = Field(min_length=1)
    completed_at: str | None = None
    source: CompletionSource = "admin"
    note: str | None = Field(default=None, max_length=200)

    @field_validator("completed_at", mode="before")
    @classmethod
    def normalize_completed_at(cls, value: object) -> object:
        return normalize_iso(value)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class CompletionLogUpdate(BaseModel):
    completed_at: str | None = None
    note: str | None = Field(default=None, max_length=200)

    @field_validator("completed_at", mode="before")
    @classmethod
    def normalize_completed_at(cls, value: object) -> object:
        return normalize_iso(value)

    @field_validator("note")
    @classmethod
    def strip_note(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class DayCalendarInfo(BaseModel):
    date: str
    holiday_name: str | None = None
    is_workday_override: bool | None = None
    badge: Literal["休", "班"] | None = None
    solar_term: str | None = None


class SolarTermInfo(BaseModel):
    name: str
    date: str
    days_away: int


class BoardResponse(BaseModel):
    now: str
    window_start: str
    window_end: str
    revision: int
    highlights: list[ItemOut]
    countdowns: list[ItemOut]
    events: list[ItemOut]
    lists: list[ItemOut]
    completed_today: list[CompletionLogOut] = Field(default_factory=list)
    calendar_days: list[DayCalendarInfo] = Field(default_factory=list)
    next_solar_term: SolarTermInfo | None = None
    enabled_plugins: list[str] = Field(default_factory=list)
    today_meal: str | None = None
    meal_plan: list[dict[str, str]] = Field(default_factory=list)
    kid_chores: dict | None = None
    external_events: list[dict] = Field(default_factory=list)
    pending_count: int = 0


class AlbumPhoto(BaseModel):
    id: str
    original_name: str
    url: str
    imported_at: str


class AlbumSettings(BaseModel):
    interval_seconds: int = Field(default=10, ge=3, le=3600)
    photos: list[AlbumPhoto] = Field(default_factory=list)


class AlbumImportResult(BaseModel):
    imported: int
    skipped: int


class CompleteResponse(BaseModel):
    item: ItemOut
    undo_token: str
    log: CompletionLogOut | None = None


class UndoResponse(BaseModel):
    restored: bool
    item: ItemOut | None = None
    message: str


class NewItemSchema(BaseModel):
    type: Literal["highlight", "event", "list", "countdown"]
    title: str = Field(min_length=1, max_length=200)
    due_at: Optional[str] = Field(
        None, description="公历 ISO 时间，如 2026-05-20T20:00:00"
    )
    remind_at: Optional[str] = Field(None, description="需要小爱播报的具体时间")
    recurrence_type: Literal[
        "none", "daily", "weekly", "monthly", "yearly", "interval_days"
    ] = "none"
    recurrence_val: Optional[str] = Field(
        None,
        description="weekly填1-7逗号分隔如'1,3,5'；monthly填日期如'15'；yearly填'MM-DD'；interval_days填天数",
    )
    is_lunar: bool = Field(False, description="用户明确提到农历/阴历时为 true")
    countdown_mode: Literal["down", "up"] = "down"
    remind_before_days: int = Field(0, description="提前几天提醒，纪念日默认可给 3")
    keep_active_on_complete: bool = Field(
        False,
        description="一天多次记录（如喂奶、一日多次用药/按需退烧药）时为 true，完成后保留在看板",
    )
    note: Optional[str] = Field(
        None,
        description="可选简短剂量或说明，如 一次5ml、饭后1片（将自动合入标题以便一眼看清）",
    )


class VoiceAction(BaseModel):
    intent: Literal[
        "create",
        "complete_once",
        "delete_rule",
        "undo",
        "query",
        "ambiguous",
        "not_found",
    ]
    new_item: Optional[NewItemSchema] = None
    target_item_id: Optional[str] = None
    query_kind: Optional[
        Literal["item_status", "today_agenda", "weather", "next_holiday"]
    ] = None
    query_target: Optional[str] = None
    candidates: list[str] = Field(
        default_factory=list, description="模糊匹配到多条时返回候选标题"
    )
    tts_reply: str = Field(..., max_length=60)


class IngestRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


class IngestResponse(BaseModel):
    intent: str
    message: str
    item: ItemOut | None = None
    candidates: list[str] = Field(default_factory=list)
    needs_review: bool = False
    pending_action: PendingActionOut | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    locale: str = "zh-CN"
    time: str
    revision: int
    items_active: int
    pending_count: int = 0
    scheduler_running: bool
    llm_configured: bool
    songloft_configured: bool
    feishu_configured: bool = False
    feishu_running: bool = False


class WeatherForecastDay(BaseModel):
    date: str
    week: str | None = None
    temp_max: float | int | None = None
    temp_min: float | int | None = None
    weather_day: str | None = None
    weather_night: str | None = None
    sunrise: str | None = None
    sunset: str | None = None
    uv_index: float | int | None = None


class WeatherAlert(BaseModel):
    id: str
    title: str
    kinds: list[Literal["cooling", "rain", "snow"]] = Field(default_factory=list)
    drop_c: int | None = None
    condition: str | None = None


class WeatherResponse(BaseModel):
    available: bool
    stale: bool = True
    in_active_window: bool = False
    fetched_at: str | None = None
    report_time: str | None = None
    refresh_minutes: int = 45
    active_window: str = "07:00-23:00"
    alert_window: str = "06:00-12:00"
    alert_drop_c: int = 6
    provider: str = "uapi"
    unit: str = "C"
    morning_alert: WeatherAlert | None = None
    credits_remaining: int | None = None
    province: str | None = None
    city: str | None = None
    district: str | None = None
    adcode: str | None = None
    weather: str | None = None
    weather_icon: str | None = None
    temperature: float | int | None = None
    temp_min: float | int | None = None
    temp_max: float | int | None = None
    wind_direction: str | None = None
    wind_power: str | None = None
    humidity: int | float | None = None
    forecast: list[WeatherForecastDay] = Field(default_factory=list)


class WebhookRegisterRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    name: str = Field(default="HomeSlate", min_length=1, max_length=80)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned.startswith(("http://", "https://")):
            raise ValueError("Webhook URL 必须以 http:// 或 https:// 开头")
        return cleaned


class WebhookListResponse(BaseModel):
    configured: bool
    webhooks: list[dict] = Field(default_factory=list)
    error: str | None = None


class WebhookRegisterResponse(BaseModel):
    ok: bool
    already_exists: bool = False
    message: str
    webhook: dict | None = None


class RoutineTemplate(BaseModel):
    id: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=80)
    hint: str = Field(default="", max_length=60)
    type: ItemType = "event"
    recurrence_type: RecurrenceType = "none"
    recurrence_val: str | None = None
    remind_time: str | None = None
    due_time: str | None = None
    due_day_offset: int | None = Field(default=None, ge=0, le=365)
    countdown_mode: CountdownMode = "down"
    remind_before_days: int = Field(default=0, ge=0, le=365)
    keep_active_on_complete: bool = False

    @field_validator("title", "hint")
    @classmethod
    def strip_text(cls, value: str) -> str:
        return value.strip()


class HouseholdTemplates(BaseModel):
    shopping: list[str] = Field(default_factory=list, max_length=30)
    routines: list[RoutineTemplate] = Field(default_factory=list, max_length=30)
    is_custom: bool = False

    @field_validator("shopping")
    @classmethod
    def clean_shopping(cls, values: list[str]) -> list[str]:
        seen: set[str] = set()
        cleaned: list[str] = []
        for raw in values:
            item = str(raw).strip()
            if not item or len(item) > 40 or item in seen:
                continue
            seen.add(item)
            cleaned.append(item)
        return cleaned
