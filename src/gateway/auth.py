"""API-key authentication at the gateway boundary."""

import hmac

from fastapi import Request

from gateway.errors import unauthorized
from gateway.settings import Settings


def configured_api_keys(settings: Settings) -> tuple[str, ...]:
    """Parse the comma-separated allowlist without retaining empty entries."""

    return tuple(key.strip() for key in settings.gateway_api_keys.split(",") if key.strip())


async def require_api_key(request: Request) -> str:
    """Authenticate a protected request and return its rate-limit identity."""

    supplied = request.headers.get("x-api-key", "")
    keys = configured_api_keys(request.app.state.settings)
    # compare_digest raises TypeError on non-ASCII text, which would turn a bad key into a 500.
    # Headers arrive decoded as latin-1, so encoding them back gives the bytes the client sent.
    sent = supplied.encode("latin-1")
    if not sent or not any(hmac.compare_digest(sent, key.encode()) for key in keys):
        raise unauthorized()
    return supplied
