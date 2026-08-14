"""Aggregated service status API and operator console."""

import asyncio
from pathlib import Path
from typing import Final, Literal

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field

from gateway import __version__
from gateway.errors import error_responses
from gateway.ratelimit import enforce_rate_limit
from gateway.settings import Settings

ServiceCondition = Literal["up", "down", "unconfigured"]
UPSTREAM_SETTINGS: Final[dict[str, str]] = {
    "rag": "production_rag_url",
    "research": "agentic_rag_url",
    "mao": "mao_url",
    "repomind": "repomind_url",
}
UPSTREAM_VARIABLES: Final[dict[str, str]] = {
    name: field.upper() for name, field in UPSTREAM_SETTINGS.items()
}
PACKAGE_ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=PACKAGE_ROOT / "templates")

router = APIRouter()


class PlatformStatus(BaseModel):
    """Public operational view without upstream response details."""

    version: str
    services: dict[str, ServiceCondition] = Field(
        description=(
            "Condition per portfolio service. 'unconfigured' means no URL is set for it and "
            "nothing was probed — the expected free-path answer, not a failure."
        ),
        examples=[
            {
                "rag": "unconfigured",
                "research": "unconfigured",
                "mao": "unconfigured",
                "repomind": "unconfigured",
                "gateway": "up",
            }
        ],
    )


STATUS_DESCRIPTION: Final[str] = """
Probe every configured upstream `/health` concurrently and report one bounded snapshot.

Three conditions, and the difference matters:

- `up` — the upstream answered a successful status within `GATEWAY_UPSTREAM_TIMEOUT_SECONDS`.
- `down` — a URL is configured but the probe failed or answered unsuccessfully.
- `unconfigured` — no URL is set, so nothing was probed. This is the free-path default and is
  not an error state.

Upstream response bodies are never surfaced here; only the condition is.
"""


async def _probe(client: httpx.AsyncClient, base_url: str, request_id: str) -> ServiceCondition:
    try:
        response = await client.get(
            f"{base_url.rstrip('/')}/health", headers={"X-Request-ID": request_id}
        )
    except httpx.HTTPError:
        return "down"
    return "up" if response.is_success else "down"


async def collect_status(settings: Settings, request_id: str) -> PlatformStatus:
    """Probe configured upstreams concurrently with the gateway timeout."""

    services: dict[str, ServiceCondition] = {"gateway": "up"}
    configured: list[tuple[str, str]] = []
    for name, field in UPSTREAM_SETTINGS.items():
        base_url = str(getattr(settings, field)).strip()
        if not base_url:
            services[name] = "unconfigured"
        else:
            configured.append((name, base_url))

    if configured:
        async with httpx.AsyncClient(timeout=settings.gateway_upstream_timeout_seconds) as client:
            results = await asyncio.gather(
                *(_probe(client, base_url, request_id) for _, base_url in configured)
            )
        services.update(
            {name: result for (name, _), result in zip(configured, results, strict=True)}
        )
    ordered = {name: services[name] for name in ("rag", "research", "mao", "repomind", "gateway")}
    return PlatformStatus(version=__version__, services=ordered)


@router.get(
    "/v1/platform/status",
    response_model=PlatformStatus,
    tags=["operations"],
    summary="Aggregated condition of every portfolio service",
    description=STATUS_DESCRIPTION,
    responses=error_responses(401, 429),
    dependencies=[Depends(enforce_rate_limit)],
)
async def platform_status(request: Request) -> PlatformStatus:
    """Return a protected, bounded snapshot of all portfolio services."""

    return await collect_status(request.app.state.settings, str(request.state.request_id))


@router.get(
    "/",
    response_class=HTMLResponse,
    tags=["operations"],
    summary="Read-only operator console",
    description=(
        "Server-rendered HTML view of the same snapshot `/v1/platform/status` returns. Open, "
        "read-only, and it takes no action on any service."
    ),
    responses={200: {"description": "The console page.", "content": {"text/html": {}}}},
)
async def console(request: Request) -> HTMLResponse:
    """Render the open, read-only operator console."""

    snapshot = await collect_status(request.app.state.settings, str(request.state.request_id))
    unconfigured = [
        name
        for name, condition in snapshot.services.items()
        if condition == "unconfigured"
    ]
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "snapshot": snapshot,
            "request_id": request.state.request_id,
            "upstream_count": len(UPSTREAM_SETTINGS),
            "unconfigured_count": len(unconfigured),
            "upstream_variables": UPSTREAM_VARIABLES,
        },
    )
