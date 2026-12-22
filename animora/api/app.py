"""Puts the local web app together."""
from __future__ import annotations
import logging, logging.handlers
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .. import jobs, store
from ..config import settings
from . import errors, routes_characters, routes_models, routes_projects, routes_series, routes_system
from .security import Guard

WEB = Path(__file__).resolve().parent.parent / "web"


def logs() -> None:
    f = logging.handlers.RotatingFileHandler(settings.data / "animora.log", maxBytes=2_000_000, backupCount=3, encoding="utf-8")
    f.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    root = logging.getLogger("animora")
    if not root.handlers:
        root.addHandler(f)
        root.setLevel(logging.INFO)


def create(queue: bool = True) -> FastAPI:
    logs()
    store.migrate()
    store.seed()

    @asynccontextmanager
    async def life(app):
        q = jobs.Queue() if queue else None
        if q:
            q.start()
        yield
        if q:
            q.stop()
    app = FastAPI(title="Animora Studio", docs_url=None, redoc_url=None, openapi_url=None, lifespan=life)
    errors.install(app)
    for x in (routes_projects, routes_characters, routes_models, routes_series, routes_system):
        app.include_router(x.r)
    app.mount("/static", StaticFiles(directory=WEB), name="static")

    @app.get("/{page:path}", include_in_schema=False)
    def page(page: str):
        """Every other address opens the app, which shows its own 'not found' screen for unknown pages."""
        return FileResponse(WEB / "index.html", media_type="text/html; charset=utf-8")
    app.add_middleware(Guard)
    return app
