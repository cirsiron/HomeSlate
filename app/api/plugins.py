from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.api.deps import get_services
from app.container import AppServices

router = APIRouter(prefix="/api", tags=["plugins"])


class PluginToggleBody(BaseModel):
    enabled: bool


class MealDayEntry(BaseModel):
    date: str
    meal: str = ""


class MealPlanUpdateBody(BaseModel):
    entries: list[MealDayEntry] = Field(default_factory=list)


class ChoreCreateBody(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    assignee: str = Field(default="", max_length=30)
    stars: int = Field(default=1, ge=1, le=10)


class IcsFeedEntry(BaseModel):
    id: str | None = None
    name: str = Field(default="Calendar", max_length=40)
    color: str = Field(default="#3b82f6", max_length=20)
    url: str = Field(min_length=8, max_length=500)


class IcsFeedsUpdateBody(BaseModel):
    feeds: list[IcsFeedEntry] = Field(default_factory=list, max_length=5)


@router.get("/plugins")
async def list_plugins(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return services.plugins.list_state()


@router.patch("/plugins/{plugin_id}")
async def toggle_plugin(
    plugin_id: str,
    body: PluginToggleBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.plugins.set_enabled(plugin_id, body.enabled)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="插件不存在") from exc


@router.post("/plugins/preset/{preset_id}")
async def apply_preset(
    preset_id: str,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.plugins.apply_preset(preset_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="预设不存在") from exc


# --- Plugin: meal-plan ---
@router.get("/plugins/meal-plan")
async def get_meal_plan(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return {
        "enabled": services.plugins.is_enabled("meal-plan"),
        "today_meal": services.meal_plan.today_meal(),
        "week": services.meal_plan.get_week(),
    }


@router.put("/plugins/meal-plan")
async def update_meal_plan(
    body: MealPlanUpdateBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    week = services.meal_plan.set_meals([e.model_dump() for e in body.entries])
    return {
        "enabled": services.plugins.is_enabled("meal-plan"),
        "today_meal": services.meal_plan.today_meal(),
        "week": week,
    }


# --- Plugin: kid-chores ---
@router.get("/plugins/kid-chores")
async def get_kid_chores(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return services.kid_chores.get_state()


@router.post("/plugins/kid-chores", status_code=201)
async def add_kid_chore(
    body: ChoreCreateBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.kid_chores.add_chore(
            title=body.title,
            assignee=body.assignee,
            stars=body.stars,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/plugins/kid-chores/{chore_id}/toggle")
async def toggle_kid_chore(
    chore_id: str,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.kid_chores.toggle_chore(chore_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="任务不存在") from exc


@router.delete("/plugins/kid-chores/{chore_id}")
async def delete_kid_chore(
    chore_id: str,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        return services.kid_chores.delete_chore(chore_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="任务不存在") from exc


@router.post("/plugins/kid-chores/reset-stars")
async def reset_kid_stars(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return services.kid_chores.reset_stars()


# --- Plugin: ics-import ---
@router.get("/plugins/ics-import")
async def get_ics_import(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    return {
        "enabled": services.plugins.is_enabled("ics-import"),
        "feeds": services.ics_import.list_feeds(),
        "events": services.ics_import.cached_events(),
    }


@router.put("/plugins/ics-import/feeds")
async def save_ics_feeds(
    body: IcsFeedsUpdateBody,
    services: AppServices = Depends(get_services),
) -> dict[str, Any]:
    try:
        feeds = services.ics_import.save_feeds([f.model_dump() for f in body.feeds])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "feeds": feeds,
        "events": services.ics_import.cached_events(),
    }


@router.post("/plugins/ics-import/sync")
async def sync_ics_feeds(services: AppServices = Depends(get_services)) -> dict[str, Any]:
    result = await services.ics_import.sync_all()
    return {
        **result,
        "events": services.ics_import.cached_events(),
    }
