"""Application factory."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .config import Settings
from .db import Database
from .errors import install_error_handlers
from .logs import configure_logging
from .middleware import install_middleware
from .ratelimit import RateLimiter
from .routes import router

STATIC_DIR = Path(__file__).parent / "static"

DESCRIPTION = """
A small to-do list API built around commitments.

* Register once with `POST /v1/users` and keep the returned API key.
* Send the key in the `X-API-Key` header on every other call.
* Each user sees and changes only their own tasks.
* Tasks move through `todo → doing → done`, or can be honestly `dropped`.

Every error uses the same `ErrorResponse` body.
"""


def create_app(settings: Settings) -> FastAPI:
    """Build the FastAPI application for the given settings."""
    configure_logging(settings.log_level)
    db = Database(settings.db_path)
    db.init()

    app = FastAPI(
        title="Pledge API",
        version=__version__,
        description=DESCRIPTION,
        openapi_url="/v1/openapi.json",
        docs_url="/docs",
        redoc_url=None,
        servers=[{"url": "http://localhost:8000", "description": "Local"}],
    )
    app.state.settings = settings
    app.state.db = db
    app.state.limiters = {
        "api": RateLimiter(settings.rate_limit_per_minute, 60.0),
        "register": RateLimiter(settings.register_limit_per_hour, 3600.0),
    }

    install_error_handlers(app)
    install_middleware(app)
    app.include_router(router)

    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def web_client() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


def create_app_from_env() -> FastAPI:
    """Entry point for uvicorn: ``uvicorn --factory pledge.main:create_app_from_env``."""
    return create_app(Settings.from_env())
