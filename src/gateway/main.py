"""FastAPI entry point for the AI Platform gateway."""

import logging
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response

from gateway import __version__
from gateway.errors import GatewayError
from gateway.guardrails import redact_request_metadata
from gateway.metrics import MetricsRegistry
from gateway.proxy import router as proxy_router
from gateway.ratelimit import FixedWindowRateLimiter
from gateway.settings import Settings, get_settings
from gateway.status import PACKAGE_ROOT
from gateway.status import router as status_router

request_logger = logging.getLogger("gateway.request")


def create_app(
    settings: Settings | None = None, *, clock: Callable[[], float] | None = None
) -> FastAPI:
    """Build the gateway application."""

    application = FastAPI(
        title="AI Platform Gateway",
        version=__version__,
        description="Free-path operations edge for the five-project AI portfolio.",
    )
    application.state.settings = settings or get_settings()
    rate_spec = application.state.settings.gateway_rate_limit
    application.state.rate_limiter = (
        FixedWindowRateLimiter.from_spec(rate_spec)
        if clock is None
        else FixedWindowRateLimiter.from_spec(rate_spec, clock=clock)
    )
    application.state.metrics = MetricsRegistry()

    @application.exception_handler(GatewayError)
    async def handle_gateway_error(request: Request, exc: GatewayError) -> JSONResponse:
        request_id = getattr(request.state, "request_id", None)
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": exc.error,
                "error_type": exc.error_type,
                "request_id": request_id,
            },
            headers=exc.headers,
        )

    @application.middleware("http")
    async def attach_request_id(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request_id = request.headers.get("x-request-id") or str(uuid4())
        request.state.request_id = request_id
        request_logger.info(
            "gateway_request", extra={"request_metadata": redact_request_metadata(request)}
        )
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        request.app.state.metrics.record(response.status_code)
        return response

    @application.get("/health", tags=["operations"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "gateway"}

    @application.get("/metrics", tags=["operations"])
    async def metrics(request: Request) -> dict[str, object]:
        """Report this process's counters.

        Open, like ``/health``: the numbers are aggregate counts for one ephemeral demo
        process, they name no key and no upstream, and a monitor that needed a key would be
        one more secret to hand out. Counters are in-memory and reset with the process, and
        the request being served is counted after this snapshot is taken.
        """

        registry: MetricsRegistry = request.app.state.metrics
        return {"version": __version__, "service": "gateway", **registry.snapshot()}

    application.mount("/static", StaticFiles(directory=PACKAGE_ROOT / "static"), name="static")
    application.include_router(status_router)
    application.include_router(proxy_router)
    return application


app = create_app()
