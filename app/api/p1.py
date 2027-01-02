from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_services
from app.container import AppServices

router = APIRouter(prefix="/api", tags=["p1"])


class QuietHoursUpdateBody(BaseModel):
    quiet_enabled: bool | None = None
    quiet_start: str | None = None
    quiet_end: str | None = None
    nap_enabled: bool | None = None
    nap_start: str | None = None
    nap_end: str | None = None
    max_tts_per_hour: int | None = Field(default=None, ge=1, le=30)
    daypart_focus_default: bool | None = None


class EmailIntakeConfigBody(BaseModel):
    imap_host: str | None = None
    imap_port: int | None = Field(default=None, ge=1, le=65535)
    username: str | None = None
    password: str | None = None
    folder: str | None = None
    sender_filter: str | None = None


@router.get("/quiet-hours")
async def get_quiet_hours(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return services.quiet_hours.get_state()


@router.put("/quiet-hours")
async def update_quiet_hours(
    body: QuietHoursUpdateBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.quiet_hours.save_config(body.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/plugins/email-intake")
async def get_email_intake(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return {
        "enabled": services.plugins.is_enabled("email-intake"),
        **services.email_intake.public_config(),
    }


@router.put("/plugins/email-intake")
async def update_email_intake(
    body: EmailIntakeConfigBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        cfg = services.email_intake.save_config(body.model_dump(exclude_unset=True))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "enabled": services.plugins.is_enabled("email-intake"),
        **cfg,
    }


@router.post("/plugins/email-intake/sync")
async def sync_email_intake(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    if not services.plugins.is_enabled("email-intake"):
        raise HTTPException(status_code=400, detail="请先在插件中心启用「只读邮箱转发」插件")
    try:
        messages = services.email_intake.fetch_recent_messages(limit=5)
    except Exception as exc:
        state = services.email_intake.record_sync_result(count=0, error=str(exc))
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    queued = 0
    for msg in messages:
        text = f"邮件通知：{msg['subject']}\n发件人：{msg['sender']}\n{msg['body']}"
        res = await services.voice.ingest_text(
            text,
            source="admin",
            force_review=True,
        )
        if res.needs_review or res.item is not None:
            queued += 1
    state = services.email_intake.record_sync_result(count=queued, error=None)
    return {
        "ok": True,
        "fetched": len(messages),
        "queued": queued,
        **state,
    }
