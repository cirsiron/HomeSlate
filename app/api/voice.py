from __future__ import annotations

import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, UploadFile

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import IngestResponse
from app.services.voice import LLMUnavailableError

router = APIRouter(prefix="/api", tags=["voice"])

MAX_IMAGE_BYTES = 10 * 1024 * 1024
ALLOWED_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".gif", ".heic"}


@router.post("/xiaoai/webhook")
async def xiaoai_webhook(
    payload: dict[str, Any],
    background_tasks: BackgroundTasks,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    if not services.plugins.is_enabled("voice-xiaoai"):
        return {
            "ok": True,
            "accepted": 0,
            "ignored": 0,
            "duplicates": 0,
            "reason": "plugin_disabled",
        }
    accepted, ignored, duplicates = services.voice.accept_payload(payload)
    for message in accepted:
        background_tasks.add_task(services.voice.process_message, message)
    return {
        "ok": True,
        "accepted": len(accepted),
        "ignored": ignored,
        "duplicates": duplicates,
    }


@router.post("/ingest", response_model=IngestResponse)
async def ingest(
    text: str = Form(default=""),
    image: UploadFile | None = File(default=None),
    force_review: bool = Form(default=False),
    bypass_review: bool = Form(default=False),
    services: AppServices = Depends(get_services),
) -> IngestResponse:
    text = text.strip()
    if not text and image is None:
        raise HTTPException(status_code=422, detail="请提供文字或图片")

    image_path: Path | None = None
    if image is not None:
        content = await image.read(MAX_IMAGE_BYTES + 1)
        if len(content) > MAX_IMAGE_BYTES:
            raise HTTPException(status_code=413, detail="图片不能超过 10MB")
        suffix = Path(image.filename or "").suffix.lower()
        if suffix not in ALLOWED_SUFFIXES:
            suffix = ".jpg"
        services.settings.uploads_dir.mkdir(parents=True, exist_ok=True)
        image_path = services.settings.uploads_dir / f"{uuid.uuid4().hex}{suffix}"
        image_path.write_bytes(content)

    try:
        return await services.voice.ingest_text(
            text,
            image_path=image_path,
            force_review=force_review,
            bypass_review=bypass_review,
        )
    except LLMUnavailableError as exc:
        if image_path is not None:
            image_path.unlink(missing_ok=True)
        raise HTTPException(status_code=503, detail=str(exc)) from exc

