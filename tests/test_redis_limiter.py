"""Redis limiter tests.

The decision logic runs against a stub client and therefore always runs, redis installed or
not: the parts worth pinning are how a Lua reply becomes an allow/deny, that the raw key never
reaches the store, and that an unreachable store fails open and counts it.

The integration test at the bottom needs a real server and is skipped unless ``REDIS_URL`` is
set. CI does not set it, by design — see ADR-0002.
"""

import os
from typing import Any

import pytest

from gateway.ratelimit import RateLimiter
from gateway.redis_limiter import KEY_PREFIX, RedisLimiter, identity_key

REDIS_URL = os.getenv("REDIS_URL", "")


class StubRedis:
    """Minimal async client that replays scripted ``(count, ttl_ms)`` pairs."""

    def __init__(self, replies: list[tuple[int, int]]) -> None:
        self._replies = list(replies)
        self.calls: list[tuple[Any, ...]] = []
        self.closed = False

    async def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> list[int]:
        self.calls.append(keys_and_args)
        count, ttl_ms = self._replies.pop(0)
        return [count, ttl_ms]

    async def aclose(self) -> None:
        self.closed = True


class BrokenRedis(StubRedis):
    """Client that behaves like an unreachable server."""

    async def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> list[int]:
        raise ConnectionError("redis is unreachable")


def limiter_for(replies: list[tuple[int, int]]) -> tuple[RedisLimiter, StubRedis]:
    client = StubRedis(replies)
    return RedisLimiter(client, limit=2, window_seconds=60.0), client


async def test_requests_inside_the_window_are_allowed() -> None:
    limiter, _ = limiter_for([(1, 60_000), (2, 45_000)])

    assert (await limiter.consume("dev-local")).allowed is True
    assert (await limiter.consume("dev-local")).allowed is True


async def test_the_request_past_the_limit_is_denied_with_the_remaining_ttl() -> None:
    limiter, _ = limiter_for([(3, 12_400)])

    decision = await limiter.consume("dev-local")

    assert decision.allowed is False
    # 12.4s remaining rounds up: a client that waits 12s would be refused again.
    assert decision.retry_after == 13


async def test_a_missing_ttl_charges_the_full_window_rather_than_zero() -> None:
    limiter, _ = limiter_for([(3, -1)])

    assert (await limiter.consume("dev-local")).retry_after == 60


async def test_the_raw_key_never_reaches_the_store() -> None:
    secret_key = "fixture-key-that-must-not-appear"
    limiter, client = limiter_for([(1, 60_000)])

    await limiter.consume(secret_key)

    (sent_key, window_ms) = client.calls[0]
    assert secret_key not in str(sent_key)
    assert sent_key.startswith(KEY_PREFIX)
    assert sent_key == identity_key(secret_key)
    assert window_ms == 60_000


async def test_an_unreachable_store_fails_open_and_counts_it() -> None:
    limiter = RedisLimiter(BrokenRedis([]), limit=1, window_seconds=60.0)

    first = await limiter.consume("dev-local")
    second = await limiter.consume("dev-local")

    assert first.allowed is True
    assert second.allowed is True
    assert limiter.unavailable_total == 2


def test_redis_limiter_satisfies_the_protocol_and_claims_deployment_scope() -> None:
    limiter, _ = limiter_for([])

    assert isinstance(limiter, RateLimiter)
    description = limiter.describe()
    assert description.backend == "redis"
    assert description.scope == "deployment"


async def test_closing_the_limiter_releases_the_client() -> None:
    limiter, client = limiter_for([])

    async with limiter:
        pass

    assert client.closed is True


def test_a_configured_url_selects_redis_or_says_which_extra_is_missing() -> None:
    """Whichever way the extra is installed, the failure mode must be legible."""

    from gateway.ratelimit import build_rate_limiter

    try:
        import redis.asyncio  # noqa: F401
    except ImportError:
        with pytest.raises(RuntimeError, match=r'pip install -e ".\[redis\]"'):
            build_rate_limiter("30/min", "redis://127.0.0.1:6379/0")
        return

    limiter = build_rate_limiter("30/min", "redis://127.0.0.1:6379/0")
    # Constructing a client opens no connection, so this asserts selection, not reachability.
    assert limiter.describe().backend == "redis"


async def test_from_url_sets_connect_and_command_timeouts_and_reads_port() -> None:
    """A hung Redis must fail open; that only works if the client is bounded."""

    try:
        import redis.asyncio  # noqa: F401
    except ImportError:
        pytest.skip("redis extra is not installed")

    from gateway.redis_limiter import (
        REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS,
        REDIS_SOCKET_TIMEOUT_SECONDS,
        RedisLimiter,
    )

    limiter = RedisLimiter.from_url("redis://127.0.0.1:6381/0", "30/min")
    try:
        # redis-py stores kwargs on the connection pool; assert the bounds we set.
        pool = limiter._client.connection_pool  # type: ignore[attr-defined]
        kwargs = pool.connection_kwargs
        assert kwargs["port"] == 6381
        assert kwargs["socket_connect_timeout"] == REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS
        assert kwargs["socket_timeout"] == REDIS_SOCKET_TIMEOUT_SECONDS
    finally:
        await limiter.aclose()


@pytest.mark.skipif(not REDIS_URL, reason="REDIS_URL is not set; CI runs the memory limiter")
async def test_a_real_redis_shares_one_window_across_limiters() -> None:
    """Two limiters on the same store must behave as one, which is the entire point."""

    import uuid

    identity = f"integration-{uuid.uuid4()}"
    first = RedisLimiter.from_url(REDIS_URL, "2/min")
    second = RedisLimiter.from_url(REDIS_URL, "2/min")
    try:
        assert (await first.consume(identity)).allowed is True
        assert (await second.consume(identity)).allowed is True
        denied = await second.consume(identity)
        assert denied.allowed is False
        assert denied.retry_after >= 1
    finally:
        await first.aclose()
        await second.aclose()
