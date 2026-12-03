"""FastAPI application. Run from the repository root: uvicorn backend.main:app"""
from __future__ import annotations

import asyncio
import json
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from .config import API_PREFIX, CONTRACT_VERSION, Settings
from .errors import install_error_handlers
from .loaders import load_store
from .routers import (bottleneck, cities, context, health, layers, pipeline, placement, predict, quality, stats,
                      traffic)
from .services.pipeline import PipelineStatusReader
from .services.release_watch import watch_release
from .storage import status_source

logger = logging.getLogger("backend")

DESCRIPTION = (
    "Read-only API over the harmonized traffic data (Team 1) and the outputs of Teams 2-6, served "
    "from the release that current.json of MinIO bucket `serve` points to (plan v3.2) or from a "
    "folder on disk. Every traffic value is in vehicles_per_day; missing values are null, never 0. "
    "Endpoints marked PROVISIONAL follow the Team 7 spec until the owning team delivers its format."
)


def _configure_logging() -> None:
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(levelname)s:     %(name)s: %(message)s"))
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
        logger.propagate = False


@asynccontextmanager
async def _lifespan(app: FastAPI):
    # Raises RequiredDataError when a Team 1 file is missing or invalid: startup fails and the
    # server never reports ready. Optional artifacts only switch their capability off.
    settings = app.state.settings
    app.state.store = load_store(settings)
    watcher = None
    if settings.s3 is not None and settings.release_poll_seconds > 0:
        watcher = asyncio.create_task(watch_release(app, settings.release_poll_seconds))
    yield
    if watcher is not None:
        watcher.cancel()
        with suppress(asyncio.CancelledError):
            await watcher
    app.state.store = None


def create_app(settings: Settings | None = None, *, load_data: bool = True) -> FastAPI:
    """load_data=False skips the lifespan; tests then inject app.state.store themselves.
    Without `settings`, they come from the environment (Settings.from_env)."""
    _configure_logging()
    settings = settings or Settings.from_env()
    if "*" in settings.cors_origins:
        raise ValueError("wildcard CORS origin is not allowed; list the dashboard origins explicitly")
    app = FastAPI(title="KHDL Team 7 Traffic API", version=CONTRACT_VERSION, description=DESCRIPTION,
                  lifespan=_lifespan if load_data else None)
    app.state.settings = settings
    app.state.store = None
    app.state.pipeline = PipelineStatusReader(status_source(settings), settings.pipeline_status_ttl)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins),
                       allow_methods=["GET", "POST"], allow_headers=["Content-Type"])
    install_error_handlers(app)
    for module in (health, cities, traffic, stats, layers, predict, pipeline,
                   quality, context, bottleneck, placement):  # stage 3 (plan 7.9)
        app.include_router(module.router, prefix=API_PREFIX)
    app.openapi = lambda: _openapi(app)
    return app


def _openapi(app: FastAPI) -> dict:
    """OpenAPI matching the error handlers: query validation errors are 400 invalid_filter,
    so FastAPI's default 422 HTTPValidationError is removed from every GET operation."""
    if app.openapi_schema:
        return app.openapi_schema
    spec = get_openapi(title=app.title, version=app.version, description=app.description, routes=app.routes)
    for operations in spec["paths"].values():
        if "get" in operations:
            operations["get"]["responses"].pop("422", None)
    schemas = spec.get("components", {}).get("schemas", {})
    if '"#/components/schemas/HTTPValidationError"' not in json.dumps(spec["paths"]):
        schemas.pop("HTTPValidationError", None)
        schemas.pop("ValidationError", None)
    app.openapi_schema = spec
    return spec


app = create_app()
