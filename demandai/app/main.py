"""Точка входа: ИС «DemandAI» – прогнозирование спроса на товары с использованием ИИ."""
from __future__ import annotations

import hashlib
import logging
import mimetypes
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .api import admin, analytics, auth, data, forecasts, ml, reports
from .config import BASE_DIR, settings
from .db import Base, SessionLocal, engine
from .seed import apply_names, ensure_forecast, refresh_old_demo, seed
from .services.integrations import start_scheduler, stop_scheduler

# На Windows типы файлов берутся из реестра, и там .js/.css иногда записаны как text/plain –
# тогда браузер не применяет стили. Задаём типы явно.
for _ext, _type in {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml",
                    ".json": "application/json", ".png": "image/png", ".woff2": "font/woff2"}.items():
    mimetypes.add_type(_type, _ext)

APP_VERSION = "5.0"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("demandai")


def migrate() -> None:
    """Простая миграция для БД, созданных предыдущей версией: добавляет новые колонки."""
    from sqlalchemy import inspect, text
    needed = {"stores": [("store_type", "VARCHAR(20) DEFAULT 'grocery'")],
              "forecast_requests": [("store_type", "VARCHAR(20)")],
              "ml_models": [("wape_week", "FLOAT")]}
    insp = inspect(engine)
    with engine.begin() as conn:
        for table, cols in needed.items():
            have = {c["name"] for c in insp.get_columns(table)}
            for name, ddl in cols:
                if name not in have:
                    conn.execute(text(f"ALTER TABLE {table} ADD COLUMN {name} {ddl}"))
                    log.info("Миграция: %s.%s добавлена", table, name)


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(engine)
    migrate()
    db = SessionLocal()
    try:
        refresh_old_demo(db)
        seed(db)
        apply_names(db)
        ensure_forecast(db)
    finally:
        db.close()
    if settings.enable_scheduler:
        start_scheduler()
    log.info("DemandAI %s (интерфейс %s) запущен из папки %s", APP_VERSION, _asset_version(), BASE_DIR)
    yield
    stop_scheduler()


app = FastAPI(
    title="DemandAI API",
    description="Информационная система прогнозирования спроса на товары с использованием ИИ",
    version=APP_VERSION,
    lifespan=lifespan,
)

for r in (auth.router, data.router, forecasts.router, analytics.router, ml.router, reports.router, admin.router):
    app.include_router(r)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Необработанная ошибка: %s %s", request.method, request.url.path)
    try:
        from .services.audit import audit
        db = SessionLocal()
        audit(db, None, "system.error", f"{request.method} {request.url.path}: {exc}", level="error")
        db.close()
    except Exception:  # noqa: BLE001
        pass
    return JSONResponse({"detail": f"Внутренняя ошибка: {exc}"}, status_code=500)


@app.get("/api/v1/health", tags=["Система"])
def health():
    return {"status": "ok", "app": settings.app_name, "version": APP_VERSION, "ui": _asset_version()}


static_dir = BASE_DIR / "static"


class NoCacheStatic(StaticFiles):
    """Статика с обязательной перепроверкой: после обновления браузер не покажет старые файлы."""

    async def get_response(self, path, scope):
        resp = await super().get_response(path, scope)
        resp.headers["Cache-Control"] = "no-cache"
        resp.headers["X-Content-Type-Options"] = "nosniff"
        return resp


app.mount("/static", NoCacheStatic(directory=static_dir), name="static")


def _asset_version() -> str:
    """Короткий отпечаток файлов интерфейса: меняется при любом их изменении."""
    h = hashlib.sha1()
    for name in ("index.html", "app.js", "insights.js", "style.css"):
        f = static_dir / name
        if f.exists():
            h.update(f.read_bytes())
    return h.hexdigest()[:8]


@app.get("/", include_in_schema=False)
def index():
    v = _asset_version()
    html = (static_dir / "index.html").read_text(encoding="utf-8").replace("__V__", v).replace("__APP_V__", APP_VERSION)
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})
