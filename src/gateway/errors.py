"""Stable gateway errors shared across edge policies.

Every failure this gateway produces on purpose uses one envelope — ``error``,
``error_type``, ``request_id`` — and one catalog. ``ERROR_CATALOG`` is the single
place that says which ``error_type`` belongs to which status code, so the OpenAPI
examples and the running code cannot drift apart quietly: ``tests/test_errors.py``
drives real requests and asserts the pairing still holds.
"""

from collections.abc import Mapping
from typing import Any, Final

from pydantic import BaseModel, Field


class GatewayError(Exception):
    """An expected request failure rendered with the portfolio error contract."""

    def __init__(
        self,
        *,
        status_code: int,
        error: str,
        error_type: str,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        super().__init__(error)
        self.status_code = status_code
        self.error = error
        self.error_type = error_type
        self.headers = dict(headers or {})


class GatewayErrorResponse(BaseModel):
    """The one error shape every gateway route returns."""

    error: str = Field(description="Human-readable description of what was refused.")
    error_type: str = Field(description="Stable machine-readable code for this failure.")
    request_id: str | None = Field(
        default=None, description="Correlation id echoed in the X-Request-ID header."
    )


class ErrorContract(BaseModel):
    """Documented status code, its ``error_type``, and a representative message."""

    description: str
    error_type: str
    example_error: str


ERROR_CATALOG: Final[dict[int, ErrorContract]] = {
    401: ErrorContract(
        description="The X-API-Key header is missing or not in the configured allowlist.",
        error_type="unauthorized",
        example_error="A valid X-API-Key header is required.",
    ),
    404: ErrorContract(
        description="The path does not match a documented gateway service prefix.",
        error_type="route_not_found",
        example_error="Unknown gateway service prefix: unknown",
    ),
    413: ErrorContract(
        description="The request body is larger than GATEWAY_MAX_BODY_BYTES.",
        error_type="payload_too_large",
        example_error="The request body exceeds the configured gateway limit.",
    ),
    415: ErrorContract(
        description="A write request carried a body that is not a JSON content type.",
        error_type="unsupported_media_type",
        example_error="Gateway write requests require a JSON content type.",
    ),
    429: ErrorContract(
        description=(
            "The key exhausted its window. Retry-After carries the seconds to wait. "
            "How far the window reaches depends on the configured limiter backend; "
            "read `rate_limiter.scope` on `/metrics` (`process` for in-memory, "
            "`deployment` when Redis is configured)."
        ),
        error_type="rate_limited",
        example_error="The API key exceeded its configured request rate.",
    ),
    502: ErrorContract(
        description="A configured upstream did not answer within the gateway timeout.",
        error_type="upstream_down",
        example_error="The rag upstream could not be reached.",
    ),
    503: ErrorContract(
        description=(
            "The upstream URL for this prefix is empty. This is the expected free-path "
            "answer, not an incident."
        ),
        error_type="upstream_unconfigured",
        example_error="The rag upstream is not configured.",
    ),
}

_RETRY_AFTER_HEADER: Final[dict[str, dict[str, Any]]] = {
    "Retry-After": {
        "description": "Whole seconds until the caller's window resets.",
        "schema": {"type": "integer", "minimum": 1},
    }
}


def error_responses(*status_codes: int) -> dict[int | str, dict[str, Any]]:
    """Build OpenAPI ``responses`` entries for the documented failure codes."""

    responses: dict[int | str, dict[str, Any]] = {}
    for status_code in status_codes:
        contract = ERROR_CATALOG[status_code]
        entry: dict[str, Any] = {
            "model": GatewayErrorResponse,
            "description": contract.description,
            "content": {
                "application/json": {
                    "example": {
                        "error": contract.example_error,
                        "error_type": contract.error_type,
                        "request_id": "3f1c0b9e-8f0e-4f57-9f1a-0b2b2b0f4a11",
                    }
                }
            },
        }
        if status_code == 429:
            entry["headers"] = dict(_RETRY_AFTER_HEADER)
        responses[status_code] = entry
    return responses


def unauthorized() -> GatewayError:
    """Refuse a request with no usable API key."""

    contract = ERROR_CATALOG[401]
    return GatewayError(
        status_code=401,
        error=contract.example_error,
        error_type=contract.error_type,
        headers={"WWW-Authenticate": "APIKey"},
    )


def rate_limited(retry_after: int) -> GatewayError:
    """Refuse a request that exhausted its key's window."""

    contract = ERROR_CATALOG[429]
    return GatewayError(
        status_code=429,
        error=contract.example_error,
        error_type=contract.error_type,
        headers={"Retry-After": str(retry_after)},
    )


def payload_too_large() -> GatewayError:
    """Refuse a body larger than the configured edge limit."""

    contract = ERROR_CATALOG[413]
    return GatewayError(
        status_code=413,
        error=contract.example_error,
        error_type=contract.error_type,
    )


def unsupported_media_type() -> GatewayError:
    """Refuse a write request whose body is not JSON."""

    contract = ERROR_CATALOG[415]
    return GatewayError(
        status_code=415,
        error=contract.example_error,
        error_type=contract.error_type,
    )
