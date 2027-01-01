from __future__ import annotations

import mimetypes
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import PendingActionOut, PendingApproveRequest, PendingApproveResponse
from app.services.items import InvalidItemStateError, ItemNotFoundError

router = APIRouter(prefix="/api", tags=["pending"])

_SAFE_FILENAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")


@router.get("/pending", response_model=list[PendingActionOut])
async def list_pending(
    status: Literal["pending", "approved", "kept_both", "dismissed", "all"] = Query(
        default="pending"
    ),
    services: AppServices = Depends(get_services),
) -> list[PendingActionOut]:
    resolved_status = None if status == "all" else status
    return services.items.list_pending_actions(status=resolved_status)


@router.get("/pending/count")
async def pending_count(services: AppServices = Depends(get_services)) -> dict[str, int]:
    return {"pending": services.repository.count_pending()}


@router.post("/pending/{pending_id}/approve", response_model=PendingApproveResponse)
async def approve_pending(
    pending_id: str,
    body: PendingApproveRequest | None = None,
    services: AppServices = Depends(get_services),
) -> PendingApproveResponse:
    req = body or PendingApproveRequest()
    try:
        return services.items.approve_pending_action(
            pending_id,
            mode=req.mode,
            override_payload=req.payload,
        )
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="待确认记录不存在") from exc
    except InvalidItemStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/pending/{pending_id}/dismiss", response_model=PendingActionOut)
async def dismiss_pending(
    pending_id: str,
    services: AppServices = Depends(get_services),
) -> PendingActionOut:
    try:
        return services.items.dismiss_pending_action(pending_id)
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="待确认记录不存在") from exc
    except InvalidItemStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/uploads/{filename}", include_in_schema=False)
async def serve_upload_image(
    filename: str,
    services: AppServices = Depends(get_services),
) -> FileResponse:
    if not _SAFE_FILENAME_RE.match(filename) or ".." in filename:
        raise HTTPException(status_code=400, detail="无效的文件名")
    uploads_dir = Path(services.settings.uploads_dir).resolve()
    target = (uploads_dir / filename).resolve()
    if uploads_dir not in target.parents or not target.is_file():
        raise HTTPException(status_code=404, detail="图片不存在")
    media_type = mimetypes.types_map.get(target.suffix.lower(), "application/octet-stream")
    return FileResponse(target, media_type=media_type)
