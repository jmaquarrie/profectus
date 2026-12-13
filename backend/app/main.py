"""FastAPI app factory: `uvicorn app.main:create_app --factory`."""

from __future__ import annotations

import time
import uuid
from collections.abc import Awaitable, Callable
from pathlib import Path

import structlog
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app import __version__
from app.api import agent as agent_api
from app.api import health
from app.api import learner as learner_api
from app.config import Settings, get_settings
from app.db.session import make_engine, make_session_factory
from app.llm.client import DbCallRecorder, LLMClient, build_llm_client
from app.logging import configure_logging, get_logger
from app.services.agent_settings import routing_reader

log = get_logger(__name__)


def create_app(settings: Settings | None = None, llm: LLMClient | None = None) -> FastAPI:
    settings = settings or get_settings()
    if settings.environment == "prod" and settings.session_secret.get_secret_value() in {
        "",
        "dev-only-change-me",
    }:
        raise RuntimeError("Set PROFECTUS_SESSION_SECRET in production.")
    configure_logging(settings.log_level, settings.log_json)

    app = FastAPI(title="Profectus", version=__version__)
    app.state.settings = settings
    app.state.engine = make_engine(settings.database_url)
    app.state.session_factory = make_session_factory(app.state.engine)
    # Every AI request goes through Hermes; tests pass a client with a fake provider.
    app.state.llm = llm or build_llm_client(
        settings,
        recorder=DbCallRecorder(app.state.session_factory),
        routing=routing_reader(app.state.session_factory, settings),
    )

    @app.middleware("http")
    async def request_logging(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
        structlog.contextvars.bind_contextvars(request_id=request_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
        response.headers["x-request-id"] = request_id
        log.info(
            "request",
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            ms=round((time.perf_counter() - started) * 1000, 1),
        )
        return response

    # Signed-cookie session for the single learner. Added after the logging
    # middleware so it wraps the routes directly.
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.session_secret.get_secret_value(),
        session_cookie="profectus_session",
        max_age=settings.session_max_age_s,
        same_site="lax",
        https_only=settings.session_https_only,
    )

    app.include_router(health.router)
    app.include_router(learner_api.router)
    app.include_router(agent_api.router)

    if settings.web_dist_dir:
        _mount_spa(app, settings.web_dist_dir)

    return app


def _mount_spa(app: FastAPI, dist: Path) -> None:
    """Serve the built SPA; unknown non-API paths fall back to index.html."""
    index = dist / "index.html"
    if not index.is_file():
        log.warning("web_dist_missing", path=str(dist))
        return
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str) -> FileResponse:
        if path.split("/", 1)[0] in {"api", "agent", "health"}:
            raise HTTPException(status_code=404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and candidate.is_relative_to(dist.resolve()):
            return FileResponse(candidate)
        return FileResponse(index)
