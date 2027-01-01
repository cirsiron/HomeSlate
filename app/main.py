from __future__ import annotations

import asyncio
import logging
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.api import items, p1, pending, plugins, system, voice
from app.config import BASE_DIR, Settings, get_settings
from app.container import build_services
from app.services.scheduler import create_scheduler

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)


def _fallback_html() -> str:
    return """<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"></head>
<body style="font-family:system-ui;padding:40px;max-width:760px;margin:auto">
<h1>HomeSlate 后端已启动</h1>
<p>前端尚未构建。请在项目根目录执行：</p>
<pre style="padding:16px;background:#eee;border-radius:8px">cd frontend
npm install
npm run build</pre>
<p>接口文档见 <a href="/docs">/docs</a>，健康检查见 <a href="/api/health">/api/health</a>。</p>
</body></html>"""


def create_app(settings: Settings | None = None) -> FastAPI:
    resolved = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> Any:
        resolved.database_path.parent.mkdir(parents=True, exist_ok=True)
        resolved.uploads_dir.mkdir(parents=True, exist_ok=True)
        resolved.family_profile_path.parent.mkdir(parents=True, exist_ok=True)
        if not resolved.family_profile_path.exists():
            example = BASE_DIR / "family_profile.example.yaml"
            if example.exists():
                shutil.copyfile(example, resolved.family_profile_path)
        services = build_services(resolved)
        scheduler = None
        if resolved.scheduler_enabled:
            scheduler = create_scheduler(services.scheduler_service, resolved)
            scheduler.start()
            services.apscheduler = scheduler
            services.scheduler_running = scheduler.running
        services.feishu.start()
        app.state.services = services
        weather_task = None
        if resolved.scheduler_enabled and resolved.weather_enabled:
            weather_task = asyncio.create_task(services.weather.refresh_if_due())
        logger.info(
            "HomeSlate 已启动：数据库=%s，调度器=%s",
            resolved.database_path,
            services.scheduler_running,
        )
        try:
            yield
        finally:
            if weather_task is not None and not weather_task.done():
                weather_task.cancel()
            if scheduler is not None:
                scheduler.shutdown(wait=False)
            services.feishu.running = False

    app = FastAPI(
        title=resolved.app_name,
        version="0.1.0",
        description="家庭公告栏与智能提醒系统",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(items.router)
    app.include_router(p1.router)
    app.include_router(pending.router)
    app.include_router(voice.router)
    app.include_router(system.router)
    app.include_router(plugins.router)

    dist_path = Path(resolved.frontend_dist_path)
    assets_path = dist_path / "assets"
    if assets_path.exists():
        app.mount("/assets", StaticFiles(directory=assets_path), name="assets")
    icons_path = dist_path / "icons"
    if icons_path.exists():
        app.mount("/icons", StaticFiles(directory=icons_path), name="icons")

    @app.get("/sw.js", include_in_schema=False)
    async def service_worker() -> Any:
        return FileResponse(
            dist_path / "sw.js",
            media_type="application/javascript",
            headers={"Service-Worker-Allowed": "/", "Cache-Control": "no-cache"},
        )

    @app.get("/offline.html", include_in_schema=False)
    async def offline_page() -> Any:
        return FileResponse(dist_path / "offline.html", media_type="text/html")

    @app.get("/manifest.webmanifest", include_in_schema=False)
    async def webmanifest() -> Any:
        return FileResponse(
            dist_path / "manifest.webmanifest",
            media_type="application/manifest+json",
            headers={"Cache-Control": "no-cache"},
        )

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> Any:
        if full_path.startswith("api/") or full_path == "api":
            return JSONResponse(status_code=404, content={"detail": "Not Found"})
        index_path = dist_path / "index.html"
        if index_path.exists():
            return HTMLResponse(
                index_path.read_text(encoding="utf-8"),
                headers={
                    "Cache-Control": "no-cache, no-store, must-revalidate",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )
        return HTMLResponse(_fallback_html())

    return app


app = create_app()

