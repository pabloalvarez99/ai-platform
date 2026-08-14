"""Request-boundary limits and metadata redaction."""

import re
from typing import Final

from fastapi import Request

from gateway.errors import GatewayError
from gateway.settings import Settings

_SENSITIVE_NAMES: Final[re.Pattern[str]] = re.compile(
    r"(?:authorization|x-api-key|api[-_]?key|access[-_]?token|token|secret|password)",
    re.IGNORECASE,
)
_PROMPT_NAMES: Final[re.Pattern[str]] = re.compile(
    r"(?:question|prompt|input|query)", re.IGNORECASE
)
_BODY_METHODS: Final[frozenset[str]] = frozenset({"POST", "PUT", "PATCH"})
REDACTED: Final[str] = "[REDACTED]"
OMITTED: Final[str] = "[OMITTED]"


def redact_request_metadata(request: Request) -> dict[str, object]:
    """Return log-safe metadata while retaining useful routing context."""

    headers = {
        name: REDACTED if _SENSITIVE_NAMES.search(name) else value
        for name, value in request.headers.items()
    }
    query = {
        name: (
            REDACTED
            if _SENSITIVE_NAMES.search(name)
            else OMITTED
            if _PROMPT_NAMES.search(name)
            else value
        )
        for name, value in request.query_params.multi_items()
    }
    return {
        "method": request.method,
        "path": request.url.path,
        "request_id": getattr(request.state, "request_id", None),
        "headers": headers,
        "query": query,
    }


def _is_json_content_type(content_type: str) -> bool:
    media_type = content_type.partition(";")[0].strip().lower()
    return media_type == "application/json" or media_type.endswith("+json")


async def read_guarded_body(request: Request, settings: Settings) -> bytes:
    """Read a request body once while enforcing edge limits."""

    content_length = request.headers.get("content-length")
    if content_length is not None:
        try:
            declared_length = int(content_length)
        except ValueError:
            declared_length = 0
        if declared_length > settings.gateway_max_body_bytes:
            raise GatewayError(
                status_code=413,
                error="The request body exceeds the configured gateway limit.",
                error_type="payload_too_large",
            )

    body = await request.body()
    if len(body) > settings.gateway_max_body_bytes:
        raise GatewayError(
            status_code=413,
            error="The request body exceeds the configured gateway limit.",
            error_type="payload_too_large",
        )
    if (
        body
        and request.method in _BODY_METHODS
        and not _is_json_content_type(request.headers.get("content-type", ""))
    ):
        raise GatewayError(
            status_code=415,
            error="Gateway write requests require a JSON content type.",
            error_type="unsupported_media_type",
        )
    return body
