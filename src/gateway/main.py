"""FastAPI entry point for the AI Platform gateway."""

import logging
import time
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.responses import Response

from gateway import __version__
from gateway.errors import GatewayError
from gateway.guardrails import redact_request_metadata
from gateway.journal import RequestJournal
from gateway.journal import router as journal_router
from gateway.metrics import MetricsRegistry, MetricsSnapshot
from gateway.proxy import router as proxy_router
from gateway.quota_policy import load_quota_policy
from gateway.ratelimit import RateLimiter, build_rate_limiter
from gateway.settings import Settings, get_settings
from gateway.status import PACKAGE_ROOT
from gateway.status import router as status_router
from gateway.tracing import Tracer, build_tracer

request_logger = logging.getLogger("gateway.request")

# Edge hygiene headers applied to every response, including typed errors. CSP is intentionally
# omitted: the console is a small same-origin HTML page with a local stylesheet, and a CSP
# string would need ongoing maintenance without changing the threat model of a free-path demo.
SECURITY_HEADERS: dict[str, str] = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
}

API_DESCRIPTION = """
The free-path operations edge for a five-project AI engineering portfolio.

`/`, `/health`, and `/metrics` are open. Every `/v1/*` route requires an `X-API-Key` header
and consumes one slot from that key's rate-limit window.

The public deployment runs **P5 only**. The four upstream URLs are intentionally empty there,
so `/v1/platform/status` reports four `unconfigured` services and every proxy call answers
with the typed `503 upstream_unconfigured`. Counters and the request journal live in the
memory of the process that serves you, so both are a sample of traffic rather than a
fleet-wide total, and both reset when the process is recycled.

`dev-local` is a published fixture, not a credential.
"""
API_TAGS = [
    {
        "name": "operations",
        "description": "Liveness, counters, aggregated status, and the request journal.",
    },
    {
        "name": "gateway",
        "description": "Bounded prefix proxying to the four portfolio upstreams.",
    },
]


class HealthResponse(BaseModel):
    """Liveness answer for load balancers and uptime checks."""

    status: str = Field(description="Always 'ok' when the process can answer.")
    service: str = Field(description="Always 'gateway'.")


def create_app(
    settings: Settings | None = None, *, clock: Callable[[], float] | None = None
) -> FastAPI:
    """Build the gateway application."""

    application = FastAPI(
        title="AI Platform Gateway",
        version=__version__,
        summary="Free-path operations edge for the five-project AI portfolio.",
        description=API_DESCRIPTION,
        openapi_tags=API_TAGS,
        license_info={"name": "MIT", "identifier": "MIT"},
    )
    resolved = settings or get_settings()
    application.state.settings = resolved
    # Default path is config/quota_policy.json (30/min). Blank path → GATEWAY_RATE_LIMIT alone.
    policy = load_quota_policy(resolved.gateway_quota_policy_path)
    application.state.quota_policy = policy
    application.state.rate_limiter = build_rate_limiter(
        resolved.gateway_rate_limit,
        resolved.gateway_redis_url,
        clock=clock,
        policy=policy,
    )
    application.state.metrics = MetricsRegistry()
    application.state.tracer = build_tracer(resolved.gateway_otel, "gateway", __version__)
    journal_capacity = resolved.gateway_journal_capacity
    application.state.journal = (
        RequestJournal(journal_capacity)
        if clock is None
        else RequestJournal(journal_capacity, clock=clock)
    )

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
        request.state.upstream = None
        request.state.upstream_outcome = None
        request_logger.info(
            "gateway_request", extra={"request_metadata": redact_request_metadata(request)}
        )
        tracer: Tracer = request.app.state.tracer
        started = time.perf_counter()
        with tracer.start_span(
            f"{request.method} {request.url.path}",
            {
                "http.request.method": request.method,
                "url.path": request.url.path,
                "gateway.request_id": request_id,
            },
        ) as span:
            response = await call_next(request)
            latency_ms = (time.perf_counter() - started) * 1000
            upstream = getattr(request.state, "upstream", None)
            outcome = getattr(request.state, "upstream_outcome", None)
            span.set_attribute("http.response.status_code", response.status_code)
            if upstream is not None:
                span.set_attribute("gateway.upstream", upstream)
            if outcome is not None:
                span.set_attribute("gateway.upstream_outcome", outcome)

        response.headers["X-Request-ID"] = request_id
        for header_name, header_value in SECURITY_HEADERS.items():
            response.headers.setdefault(header_name, header_value)
        request.app.state.metrics.record(response.status_code, upstream_outcome=outcome)
        request.app.state.journal.record(
            request_id=request_id,
            method=request.method,
            path=request.url.path,
            status=response.status_code,
            api_key=request.headers.get("x-api-key"),
            upstream=upstream,
            latency_ms=latency_ms,
        )
        return response

    @application.get(
        "/health",
        tags=["operations"],
        response_model=HealthResponse,
        summary="Liveness of this gateway process",
        description=(
            "Open on purpose: a liveness probe that needed a key would be one more secret to "
            "hand out, and the answer names nothing."
        ),
    )
    async def health() -> dict[str, str]:
        return {"status": "ok", "service": "gateway"}

    @application.get(
        "/metrics",
        tags=["operations"],
        response_model=MetricsSnapshot,
        summary="In-process counters for this gateway instance",
        description=(
            "Open, like `/health`: the numbers are aggregate counts for one ephemeral process, "
            "they name no key and no upstream, and a monitor that needed a key would be one "
            "more secret to hand out. Counters are in-memory and reset with the process, and "
            "the request being served is counted after this snapshot is taken.\n\n"
            "`rate_limiter.scope` states how far the limit actually reaches: `process` when the "
            "window lives in this instance's memory, `deployment` when a shared store backs it."
        ),
    )
    async def metrics(request: Request) -> dict[str, object]:
        registry: MetricsRegistry = request.app.state.metrics
        limiter: RateLimiter = request.app.state.rate_limiter
        tracer: Tracer = request.app.state.tracer
        return {
            "version": __version__,
            "service": "gateway",
            **registry.snapshot(),
            "rate_limiter": limiter.describe().as_dict(),
            "tracing": tracer.describe(),
        }

    application.mount("/static", StaticFiles(directory=PACKAGE_ROOT / "static"), name="static")
    application.include_router(status_router)
    application.include_router(journal_router)
    application.include_router(proxy_router)
    return application


app = create_app()
