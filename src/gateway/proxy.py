"""Prefix routing and bounded upstream forwarding."""

from dataclasses import dataclass
from typing import Final

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from gateway.guardrails import read_guarded_body
from gateway.ratelimit import enforce_rate_limit
from gateway.settings import Settings


@dataclass(frozen=True)
class UpstreamRoute:
    """Configuration field and upstream base path for one gateway prefix."""

    settings_field: str
    upstream_prefix: str


ROUTES: Final[dict[str, UpstreamRoute]] = {
    "rag": UpstreamRoute("production_rag_url", "/v1"),
    "research": UpstreamRoute("agentic_rag_url", "/v1/research"),
    "tasks": UpstreamRoute("mao_url", "/v1/tasks"),
    "code": UpstreamRoute("repomind_url", "/v1/code"),
}
FORWARDED_REQUEST_HEADERS: Final[tuple[str, ...]] = ("accept", "content-type")
FORWARDED_RESPONSE_HEADERS: Final[tuple[str, ...]] = ("content-type",)

router = APIRouter(tags=["gateway"], dependencies=[Depends(enforce_rate_limit)])


def error_response(
    *, status_code: int, error: str, error_type: str, request_id: str
) -> JSONResponse:
    """Build the stable cross-project error envelope."""

    return JSONResponse(
        status_code=status_code,
        content={"error": error, "error_type": error_type, "request_id": request_id},
    )


def upstream_url(settings: Settings, service: str, path: str) -> str | None:
    """Resolve a gateway route into its documented upstream URL."""

    route = ROUTES.get(service)
    if route is None:
        return None
    base_url = str(getattr(settings, route.settings_field)).strip().rstrip("/")
    if not base_url:
        return ""
    suffix = f"/{path.lstrip('/')}" if path else ""
    return f"{base_url}{route.upstream_prefix}{suffix}"


@router.api_route("/v1/{service}", methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@router.api_route(
    "/v1/{service}/{path:path}",
    methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
)
async def proxy_request(request: Request, service: str, path: str = "") -> Response:
    """Forward one request while keeping gateway credentials at the edge."""

    request_id = str(request.state.request_id)
    settings: Settings = request.app.state.settings
    body = await read_guarded_body(request, settings)
    target_url = upstream_url(settings, service, path)
    if target_url is None:
        return error_response(
            status_code=404,
            error=f"Unknown gateway service prefix: {service}",
            error_type="route_not_found",
            request_id=request_id,
        )
    if target_url == "":
        return error_response(
            status_code=503,
            error=f"The {service} upstream is not configured.",
            error_type="upstream_unconfigured",
            request_id=request_id,
        )

    headers = {
        name: request.headers[name] for name in FORWARDED_REQUEST_HEADERS if name in request.headers
    }
    headers["X-Request-ID"] = request_id
    try:
        async with httpx.AsyncClient(timeout=settings.gateway_upstream_timeout_seconds) as client:
            upstream = await client.request(
                request.method,
                target_url,
                params=request.query_params,
                content=body,
                headers=headers,
            )
    except httpx.HTTPError:
        return error_response(
            status_code=502,
            error=f"The {service} upstream could not be reached.",
            error_type="upstream_down",
            request_id=request_id,
        )

    response_headers = {
        name: upstream.headers[name]
        for name in FORWARDED_RESPONSE_HEADERS
        if name in upstream.headers
    }
    return Response(
        content=upstream.content,
        status_code=upstream.status_code,
        headers=response_headers,
    )
