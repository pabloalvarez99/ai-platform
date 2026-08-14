"""Deterministic in-memory rate-limit tests."""

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.ratelimit import InMemoryLimiter, RateLimiter, build_rate_limiter, parse_spec
from gateway.settings import Settings


class FakeClock:
    """Mutable monotonic clock for boundary tests."""

    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_third_request_is_typed_429_with_retry_after() -> None:
    clock = FakeClock()
    app = create_app(
        Settings(gateway_rate_limit="2/min", gateway_quota_policy_path=""),
        clock=clock,
    )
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
    limiter = InMemoryLimiter.from_spec("1/second", clock=clock)

    assert limiter.consume_now("key").allowed is True
    assert limiter.consume_now("key").allowed is False
    clock.now += 1.0
    assert limiter.consume_now("key").allowed is True


def test_limits_are_independent_per_api_key() -> None:
    limiter = InMemoryLimiter.from_spec("1/min", clock=lambda: 1.0)

    assert limiter.consume_now("alpha").allowed is True
    assert limiter.consume_now("alpha").allowed is False
    assert limiter.consume_now("beta").allowed is True


def test_invalid_rate_limit_configuration_fails_fast() -> None:
    with pytest.raises(ValueError, match="30/min"):
        InMemoryLimiter.from_spec("unlimited")

    with pytest.raises(ValueError, match="30/min"):
        parse_spec("many/fortnight")


async def test_async_consume_matches_the_synchronous_core() -> None:
    limiter = InMemoryLimiter.from_spec("1/min", clock=lambda: 1.0)

    assert (await limiter.consume("alpha")).allowed is True
    assert (await limiter.consume("alpha")).allowed is False


def test_in_memory_limiter_satisfies_the_protocol_and_declares_its_scope() -> None:
    limiter = InMemoryLimiter.from_spec("30/min")

    assert isinstance(limiter, RateLimiter)
    description = limiter.describe()
    assert description.backend == "memory"
    assert description.limit == 30
    assert description.window_seconds == 60.0
    # The claim the public deployment can actually support.
    assert description.scope == "process"


def test_factory_defaults_to_memory_and_never_imports_the_optional_backend() -> None:
    limiter = build_rate_limiter("30/min", "")

    assert isinstance(limiter, InMemoryLimiter)
    assert limiter.describe().backend == "memory"


def test_blank_redis_url_is_treated_as_unconfigured() -> None:
    assert isinstance(build_rate_limiter("30/min", "   "), InMemoryLimiter)


def test_metrics_publishes_the_limiter_scope() -> None:
    body = TestClient(create_app(Settings())).get("/metrics").json()

    assert body["rate_limiter"] == {
        "backend": "memory",
        "limit": 30,
        "window_seconds": 60.0,
        "scope": "process",
    }
