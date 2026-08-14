"""API-key authentication at the gateway boundary."""

import hmac

from fastapi import Request

from gateway.errors import GatewayError
from gateway.settings import Settings


def configured_api_keys(settings: Settings) -> tuple[str, ...]:
    """Parse the comma-separated allowlist without retaining empty entries."""

    return tuple(key.strip() for key in settings.gateway_api_keys.split(",") if key.strip())


async def require_api_key(request: Request) -> str:
    """Authenticate a protected request and return its rate-limit identity."""

    supplied = request.headers.get("x-api-key", "")
    keys = configured_api_keys(request.app.state.settings)
    if not supplied or not any(hmac.compare_digest(supplied, key) for key in keys):
        raise GatewayError(
            status_code=401,
            error="A valid X-API-Key header is required.",
            error_type="unauthorized",
            headers={"WWW-Authenticate": "APIKey"},
        )
    return supplied
