"""Prefix routing and bounded upstream forwarding."""

from dataclasses import dataclass
from typing import Any, Final
from urllib.parse import quote

import httpx
from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse, Response

from gateway.errors import ERROR_CATALOG, error_responses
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
PATH_SAFE_CHARACTERS: Final[str] = "/:@!$&'()*+,;="
PROXY_METHODS: Final[list[str]] = ["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"]
PROXY_DESCRIPTION: Final[str] = """
Forward one request to the upstream that owns this prefix.

| Prefix | Environment variable | Upstream path |
|---|---|---|
| `rag` | `PRODUCTION_RAG_URL` | `/v1` |
| `research` | `AGENTIC_RAG_URL` | `/v1/research` |
| `tasks` | `MAO_URL` | `/v1/tasks` |
| `code` | `REPOMIND_URL` | `/v1/code` |

On the public deployment all four variables are empty, so every call here answers with the
typed `503 upstream_unconfigured`. That is the free path working, not an outage. The gateway
never forwards its own `X-API-Key`; it forwards or mints `X-Request-ID`.
"""
PROXY_RESPONSES: Final[dict[int | str, Any]] = {
    200: {
        "description": (
            "The upstream answered successfully. Body and content type are the upstream's; "
            "the gateway adds X-Request-ID."
        ),
        "content": {"application/json": {}},
    },
    "default": {
        "description": (
            "Any other upstream status is forwarded as-is (body and Content-Type preserved). "
            "Gateway-generated failures use the typed envelope documented under 401-503."
        ),
        "content": {"application/json": {}},
    },
    **error_responses(401, 404, 413, 415, 429, 502, 503),
}

router = APIRouter(tags=["gateway"], dependencies=[Depends(enforce_rate_limit)])


def error_response(
    *, status_code: int, error: str, error_type: str, request_id: str
) -> JSONResponse:
    """Build the stable cross-project error envelope."""

    return JSONResponse(
        status_code=status_code,
        content={"error": error, "error_type": error_type, "request_id": request_id},
    )


def leaves_prefix(path: str) -> bool:
    """Tell whether a decoded path has dot segments, which resolve outside the prefix."""

    return any(segment in {".", ".."} for segment in path.replace("\\", "/").split("/"))


def upstream_url(settings: Settings, service: str, path: str) -> str | None:
    """Resolve a gateway route into its documented upstream URL."""

    route = ROUTES.get(service)
    if route is None:
        return None
    base_url = str(getattr(settings, route.settings_field)).strip().rstrip("/")
    if not base_url:
        return ""
    # The framework hands over a decoded path. Encode it again so a "?", "#" or "%" the caller
    # escaped stays part of the path instead of changing the upstream URL.
    suffix = f"/{quote(path.lstrip('/'), safe=PATH_SAFE_CHARACTERS)}" if path else ""
    return f"{base_url}{route.upstream_prefix}{suffix}"


async def proxy_request(request: Request, service: str, path: str = "") -> Response:
    """Forward one request while keeping gateway credentials at the edge."""

    request_id = str(request.state.request_id)
    settings: Settings = request.app.state.settings
    if service in ROUTES:
        request.state.upstream = service
    body = await read_guarded_body(request, settings)
    target_url = upstream_url(settings, service, path)
    if target_url is None:
        return error_response(
            status_code=404,
            error=f"Unknown gateway service prefix: {service}",
            error_type=ERROR_CATALOG[404].error_type,
            request_id=request_id,
        )
    if leaves_prefix(path):
        return error_response(
            status_code=404,
            error="The path must not contain dot segments.",
            error_type=ERROR_CATALOG[404].error_type,
            request_id=request_id,
        )
    if target_url == "":
        request.state.upstream_outcome = "unconfigured"
        return error_response(
            status_code=503,
            error=f"The {service} upstream is not configured.",
            error_type=ERROR_CATALOG[503].error_type,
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
        request.state.upstream_outcome = "down"
        return error_response(
            status_code=502,
            error=f"The {service} upstream could not be reached.",
            error_type=ERROR_CATALOG[502].error_type,
            request_id=request_id,
        )

    # "ok" means the upstream answered, not that it liked the request: a 4xx it produced itself
    # is still evidence the hop worked, which is what this counter is for.
    request.state.upstream_outcome = "ok"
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


# One route per method, not one multi-method route. FastAPI derives an operation id per
# *route*, so a single route answering six methods publishes the same operationId six times
# and any generated client collides on it. Registering them separately also lets the
# operation ids be spelled out here instead of guessed from set iteration order.
for _method in PROXY_METHODS:
    for _path, _suffix in (("/v1/{service}", "service"), ("/v1/{service}/{path:path}", "path")):
        router.add_api_route(
            _path,
            proxy_request,
            methods=[_method],
            operation_id=f"proxy_{_suffix}_{_method.lower()}",
            summary=f"Proxy a {_method} request to one portfolio upstream",
            description=PROXY_DESCRIPTION,
            responses=PROXY_RESPONSES,
        )
