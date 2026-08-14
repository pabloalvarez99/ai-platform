"""Aggregated service status API and operator console."""

import asyncio
from pathlib import Path
from typing import Final, Literal

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from gateway import __version__
from gateway.ratelimit import enforce_rate_limit
from gateway.settings import Settings

ServiceCondition = Literal["up", "down", "unconfigured"]
UPSTREAM_SETTINGS: Final[dict[str, str]] = {
    "rag": "production_rag_url",
    "research": "agentic_rag_url",
    "mao": "mao_url",
    "repomind": "repomind_url",
}
PACKAGE_ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=PACKAGE_ROOT / "templates")

router = APIRouter()


class PlatformStatus(BaseModel):
    """Public operational view without upstream response details."""

    version: str
    services: dict[str, ServiceCondition]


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
    dependencies=[Depends(enforce_rate_limit)],
)
async def platform_status(request: Request) -> PlatformStatus:
    """Return a protected, bounded snapshot of all portfolio services."""

    return await collect_status(request.app.state.settings, str(request.state.request_id))


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def console(request: Request) -> HTMLResponse:
    """Render the open, read-only operator console."""

    snapshot = await collect_status(request.app.state.settings, str(request.state.request_id))
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={"snapshot": snapshot, "request_id": request.state.request_id},
    )
