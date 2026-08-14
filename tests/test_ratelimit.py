"""Deterministic in-memory rate-limit tests."""

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.ratelimit import FixedWindowRateLimiter
from gateway.settings import Settings


class FakeClock:
    """Mutable monotonic clock for boundary tests."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_third_request_is_typed_429_with_retry_after() -> None:
    clock = FakeClock()
    app = create_app(Settings(gateway_rate_limit="2/min"), clock=clock)
    client = TestClient(app)
    headers = {"X-API-Key": "dev-local"}

    assert client.get("/v1/rag/query", headers=headers).status_code == 503
    assert client.get("/v1/rag/query", headers=headers).status_code == 503
    response = client.get("/v1/rag/query", headers=headers)

    assert response.status_code == 429
    assert response.json()["error_type"] == "rate_limited"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert response.headers["Retry-After"] == "60"


def test_window_resets_after_configured_period() -> None:
    clock = FakeClock()
    limiter = FixedWindowRateLimiter.from_spec("1/second", clock=clock)

    assert limiter.consume("key").allowed is True
    assert limiter.consume("key").allowed is False
    clock.now += 1.0
    assert limiter.consume("key").allowed is True


def test_limits_are_independent_per_api_key() -> None:
    limiter = FixedWindowRateLimiter.from_spec("1/min", clock=lambda: 1.0)

    assert limiter.consume("alpha").allowed is True
    assert limiter.consume("alpha").allowed is False
    assert limiter.consume("beta").allowed is True


def test_invalid_rate_limit_configuration_fails_fast() -> None:
    with pytest.raises(ValueError, match="30/min"):
        FixedWindowRateLimiter.from_spec("unlimited")
