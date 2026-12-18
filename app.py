"""FastAPI application factory: REST API, SSE streaming, dashboard and scheduler."""

from __future__ import annotations

import asyncio
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path

from fastapi import Depends, FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from amplora.api.deps import require_api_key
from amplora.api.routes import agent, records, skills, system
from amplora.config import Settings, get_settings
from amplora.core.runtime import Amplora
from amplora.exceptions import (
    AmploraError,
    ApprovalRequiredError,
    AuthenticationError,
    ConfigurationError,
    NotFoundError,
    ProviderError,
    ToolNotFoundError,
)
from amplora.logging import get_logger
from amplora.version import __version__

log = get_logger("api")
STATIC_DIR = Path(__file__).resolve().parent.parent / "web" / "static"
API_PREFIX = "/api/v1"

DESCRIPTION = """
Amplora is an autonomous, provider-agnostic AI agent for digital marketing.

* **Agent**: give it a goal; it plans, calls skills and returns deliverables (also as SSE).
* **Skills**: call any of the marketing skills directly with typed JSON arguments.
* **Approvals**: every publishing action waits here for a human decision.
"""


async def _scheduler_loop(amp: Amplora) -> None:
    interval = amp.settings.scheduler_interval_seconds
    while True:
        try:
            await amp.publish_due_posts()
        except Exception:  # keep the loop alive whatever happens
            log.exception("scheduler tick failed")
        await asyncio.sleep(interval)


def create_app(amplora: Amplora | None = None, settings: Settings | None = None) -> FastAPI:
    settings = settings or (amplora.settings if amplora else get_settings())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        amp = amplora or Amplora.from_settings(settings)
        app.state.amplora = amp
        task = asyncio.create_task(_scheduler_loop(amp)) if settings.scheduler_enabled else None
        log.info("Amplora API ready", extra={"providers": settings.provider_chain()})
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            await amp.aclose()

    app = FastAPI(
        title="Amplora API",
        version=__version__,
        description=DESCRIPTION,
        lifespan=lifespan,
        openapi_tags=[
            {"name": "agent", "description": "Autonomous runs and streaming"},
            {"name": "skills", "description": "Direct skill invocation"},
            {"name": "campaigns", "description": "Campaign autopilot"},
            {"name": "approvals", "description": "Human-in-the-loop publishing"},
        ],
    )
    if amplora is not None:
        app.state.amplora = amplora

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
        request_id = request.headers.get("x-request-id") or uuid.uuid4().hex[:16]
        started = time.perf_counter()
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Response-Time-ms"] = f"{(time.perf_counter() - started) * 1000:.1f}"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        return response

    def _error(status: int, exc: Exception) -> JSONResponse:
        return JSONResponse(status_code=status, content={"error": exc.__class__.__name__, "detail": str(exc)})

    @app.exception_handler(NotFoundError)
    async def _not_found(_: Request, exc: NotFoundError) -> JSONResponse:
        return _error(404, exc)

    @app.exception_handler(ToolNotFoundError)
    async def _tool_not_found(_: Request, exc: ToolNotFoundError) -> JSONResponse:
        return _error(404, exc)

    @app.exception_handler(ApprovalRequiredError)
    async def _approval(_: Request, exc: ApprovalRequiredError) -> JSONResponse:
        return _error(409, exc)

    @app.exception_handler(AuthenticationError)
    async def _provider_auth(_: Request, exc: AuthenticationError) -> JSONResponse:
        return _error(502, exc)

    @app.exception_handler(ProviderError)
    async def _provider(_: Request, exc: ProviderError) -> JSONResponse:
        return _error(502, exc)

    @app.exception_handler(ConfigurationError)
    async def _config(_: Request, exc: ConfigurationError) -> JSONResponse:
        return _error(400, exc)

    @app.exception_handler(AmploraError)
    async def _amplora(_: Request, exc: AmploraError) -> JSONResponse:
        return _error(400, exc)

    @app.exception_handler(ValueError)
    async def _value(_: Request, exc: ValueError) -> JSONResponse:
        return _error(422, exc)

    app.include_router(system.health_router)
    protected = [Depends(require_api_key)]
    for router in (system.router, agent.router, skills.router, records.router):
        app.include_router(router, prefix=API_PREFIX, dependencies=protected)

    if STATIC_DIR.exists():
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

        @app.get("/", include_in_schema=False)
        def dashboard() -> FileResponse:
            return FileResponse(STATIC_DIR / "index.html")

    return app


def app_factory() -> FastAPI:  # pragma: no cover - used by ``uvicorn --factory``
    return create_app()
