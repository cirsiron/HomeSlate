from __future__ import annotations

import mimetypes
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi import File, HTTPException, UploadFile
from fastapi.responses import Response
from fastapi.responses import FileResponse

from app.schemas import (
    AlbumImportResult,
    AlbumSettings,
    HealthResponse,
    HouseholdTemplates,
    WeatherResponse,
    WebhookListResponse,
    WebhookRegisterRequest,
    WebhookRegisterResponse,
)
from app.api.deps import get_services
from app.container import AppServices
from app.services.calendar import build_ics
from app.time_utils import iso_datetime, now_local

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
async def health(services: AppServices = Depends(get_services)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        app=services.settings.app_name,
        locale=services.settings.app_locale,
        time=iso_datetime(now_local()) or "",
        revision=services.broker.revision,
        items_active=services.repository.count_active(),
        pending_count=services.repository.count_pending(),
        scheduler_running=services.scheduler_running,
        llm_configured=services.llm.configured,
        songloft_configured=services.songloft.configured,
        feishu_configured=bool(
            services.settings.feishu_enabled
            and services.settings.feishu_app_id
            and services.settings.feishu_app_secret
        ),
        feishu_running=services.feishu.running,
    )


@router.get("/weather", response_model=WeatherResponse)
async def get_weather(services: AppServices = Depends(get_services)) -> WeatherResponse:
    return WeatherResponse(**services.weather.get_snapshot())


@router.get("/briefing/preview")
async def preview_morning_briefing(
    services: AppServices = Depends(get_services),
) -> dict[str, object]:
    return {
        "enabled": services.settings.morning_briefing_enabled,
        "time": f"{services.settings.morning_briefing_hour:02d}:{services.settings.morning_briefing_minute:02d}",
        "text": services.scheduler_service.build_morning_briefing_text(),
    }


@router.get("/songloft/webhooks", response_model=WebhookListResponse)
async def list_songloft_webhooks(
    services: AppServices = Depends(get_services),
) -> WebhookListResponse:
    if not services.songloft.configured:
        return WebhookListResponse(
            configured=False,
            webhooks=[],
            error="未配置 SONGLOFT_TOKEN",
        )
    try:
        webhooks = await services.songloft.list_webhooks()
        return WebhookListResponse(configured=True, webhooks=webhooks)
    except Exception as exc:
        return WebhookListResponse(configured=True, webhooks=[], error=str(exc))


@router.post("/songloft/webhooks", response_model=WebhookRegisterResponse)
async def register_songloft_webhook(
    payload: WebhookRegisterRequest,
    services: AppServices = Depends(get_services),
) -> WebhookRegisterResponse:
    if not services.songloft.configured:
        raise HTTPException(status_code=400, detail="未配置 SONGLOFT_TOKEN")
    try:
        already_exists, webhook = await services.songloft.register_webhook(
            payload.url,
            name=payload.name,
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"注册 Webhook 失败：{exc}") from exc
    if already_exists:
        return WebhookRegisterResponse(
            ok=True,
            already_exists=True,
            message="该 Webhook 地址已注册，无需重复添加",
            webhook=webhook,
        )
    return WebhookRegisterResponse(
        ok=True,
        already_exists=False,
        message="已成功向 Songloft 注册小爱语音 Webhook",
        webhook=webhook,
    )


@router.get("/album/settings", response_model=AlbumSettings)
async def album_settings(
    services: AppServices = Depends(get_services),
) -> AlbumSettings:
    return AlbumSettings(
        interval_seconds=services.album.interval_seconds,
        photos=services.album.list_photos(),
    )


@router.put("/album/settings", response_model=AlbumSettings)
async def update_album_settings(
    payload: AlbumSettings,
    services: AppServices = Depends(get_services),
) -> AlbumSettings:
    interval = services.album.set_interval_seconds(payload.interval_seconds)
    return AlbumSettings(interval_seconds=interval, photos=services.album.list_photos())


@router.post("/album/photos", response_model=AlbumImportResult)
async def import_album_photos(
    files: list[UploadFile] = File(...),
    services: AppServices = Depends(get_services),
) -> AlbumImportResult:
    result = services.album.import_files(files)
    return AlbumImportResult(**result)


@router.delete("/album/photos/{photo_id}", response_model=AlbumSettings)
async def delete_album_photo(
    photo_id: str,
    services: AppServices = Depends(get_services),
) -> AlbumSettings:
    if not services.album.delete_photo(photo_id):
        raise HTTPException(status_code=404, detail="照片不存在")
    return AlbumSettings(
        interval_seconds=services.album.interval_seconds,
        photos=services.album.list_photos(),
    )


@router.get("/album/photos/{photo_id}/file", include_in_schema=False)
async def album_photo_file(
    photo_id: str,
    services: AppServices = Depends(get_services),
) -> FileResponse:
    path = services.album.photo_path(photo_id)
    if path is None or not path.is_file():
        raise HTTPException(status_code=404, detail="照片不存在")
    media_type = mimetypes.types_map.get(path.suffix.lower(), "application/octet-stream")
    return FileResponse(path, media_type=media_type)


@router.get("/calendar.ics")
async def calendar_ics(services: AppServices = Depends(get_services)) -> Response:
    rows = services.repository.list_items(include_done=False, include_archived=False)
    content = build_ics(rows)
    return Response(
        content=content,
        media_type="text/calendar; charset=utf-8",
        headers={"Content-Disposition": 'inline; filename="homeslate.ics"'},
    )


@router.get("/templates", response_model=HouseholdTemplates)
async def get_templates(
    services: AppServices = Depends(get_services),
) -> HouseholdTemplates:
    return services.templates.get()


@router.put("/templates", response_model=HouseholdTemplates)
async def save_templates(
    payload: HouseholdTemplates,
    services: AppServices = Depends(get_services),
) -> HouseholdTemplates:
    return services.templates.save(payload)


@router.post("/templates/reset", response_model=HouseholdTemplates)
async def reset_templates(
    services: AppServices = Depends(get_services),
) -> HouseholdTemplates:
    return services.templates.reset()

