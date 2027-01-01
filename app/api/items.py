from __future__ import annotations

import asyncio
import json
from datetime import date
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse

from app.api.deps import get_services
from app.container import AppServices
from app.schemas import (
    BoardResponse,
    CompleteResponse,
    CompletionLogCreate,
    CompletionLogOut,
    CompletionLogUpdate,
    CompletionSource,
    ItemCreate,
    ItemOut,
    ItemStatus,
    ItemType,
    ItemUpdate,
    UndoResponse,
)
from app.services.items import (
    InvalidItemStateError,
    ItemNotFoundError,
    LogNotFoundError,
)

router = APIRouter(prefix="/api", tags=["items"])


@router.get("/items", response_model=list[ItemOut])
async def list_items(
    status: ItemStatus | None = None,
    include_done: bool = False,
    include_archived: bool = False,
    type: ItemType | None = None,
    services: AppServices = Depends(get_services),
) -> list[ItemOut]:
    return services.items.list_items(
        status=status,
        include_done=include_done,
        include_archived=include_archived,
        item_type=type,
    )


@router.get("/board", response_model=BoardResponse)
async def get_board(services: AppServices = Depends(get_services)) -> BoardResponse:
    return services.items.board()


@router.post("/items", response_model=ItemOut, status_code=201)
async def create_item(
    payload: ItemCreate,
    services: AppServices = Depends(get_services),
) -> ItemOut:
    try:
        record = services.items.create_item(payload)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.items.to_schema(record)


@router.patch("/items/{item_id}", response_model=ItemOut)
async def update_item(
    item_id: str,
    payload: ItemUpdate,
    services: AppServices = Depends(get_services),
) -> ItemOut:
    try:
        record = services.items.update_item(item_id, payload)
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="事项不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return services.items.to_schema(record)


@router.delete("/items/{item_id}")
async def delete_item(
    item_id: str,
    hard: bool = Query(default=False),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        services.items.delete_item(item_id, hard=hard)
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="事项不存在") from exc
    return {"ok": True, "id": item_id, "hard": hard}


@router.post("/items/{item_id}/complete", response_model=CompleteResponse)
async def complete_item(
    item_id: str,
    source: CompletionSource = Query(default="tablet"),
    services: AppServices = Depends(get_services),
) -> CompleteResponse:
    try:
        return services.items.complete_item(item_id, source=source)
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="事项不存在") from exc
    except InvalidItemStateError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/logs", response_model=list[CompletionLogOut])
async def list_logs(
    target_date: date | None = Query(default=None, alias="date"),
    days: int | None = Query(default=None, ge=1, le=365),
    item_id: str | None = Query(default=None),
    include_reverted: bool = Query(default=False),
    services: AppServices = Depends(get_services),
) -> list[CompletionLogOut]:
    return services.items.list_logs(
        target_date=target_date,
        days=days,
        item_id=item_id,
        include_reverted=include_reverted,
    )


@router.post("/logs", response_model=CompletionLogOut, status_code=201)
async def create_log(
    payload: CompletionLogCreate,
    services: AppServices = Depends(get_services),
) -> CompletionLogOut:
    try:
        return services.items.create_log(payload)
    except ItemNotFoundError as exc:
        raise HTTPException(status_code=404, detail="事项不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.patch("/logs/{log_id}", response_model=CompletionLogOut)
async def update_log(
    log_id: str,
    payload: CompletionLogUpdate,
    services: AppServices = Depends(get_services),
) -> CompletionLogOut:
    try:
        return services.items.update_log(log_id, payload)
    except LogNotFoundError as exc:
        raise HTTPException(status_code=404, detail="留痕记录不存在") from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.delete("/logs/{log_id}")
async def delete_log(
    log_id: str,
    hard: bool = Query(default=False),
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        services.items.delete_log(log_id, hard=hard)
    except LogNotFoundError as exc:
        raise HTTPException(status_code=404, detail="留痕记录不存在") from exc
    return {"ok": True, "id": log_id, "hard": hard}


@router.post("/undo/{token}", response_model=UndoResponse)
async def undo_token(
    token: str,
    services: AppServices = Depends(get_services),
) -> UndoResponse:
    entry = services.undo.consume(token)
    if entry is None:
        raise HTTPException(status_code=404, detail="撤销已过期")
    restored = services.items.apply_undo_entry(entry)
    return UndoResponse(
        restored=restored is not None,
        item=services.items.to_schema(restored) if restored else None,
        message="已撤销",
    )


def _sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("/events")
async def events(
    request: Request,
    services: AppServices = Depends(get_services),
) -> StreamingResponse:
    queue = services.broker.subscribe()
    heartbeat = max(services.settings.sse_heartbeat_seconds, 5)

    async def stream() -> Any:
        try:
            yield "retry: 3000\n\n"
            yield _sse("ready", {"revision": services.broker.revision})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    event = await asyncio.wait_for(queue.get(), timeout=heartbeat)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    yield _sse(
                        "heartbeat",
                        {"revision": services.broker.revision},
                    )
                    continue
                yield _sse(str(event.get("type") or "message"), event)
        finally:
            services.broker.unsubscribe(queue)

    return StreamingResponse(
        stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

