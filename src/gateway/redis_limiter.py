"""Optional Redis-backed fixed-window limiter for multi-instance deployments.

This module is imported only when ``GATEWAY_REDIS_URL`` is set. The public deployment never
sets it: one free-tier host has nothing to share a window with, and paying for a store to
coordinate a single instance with itself would be theatre. See
`ADR-0002 <../../docs/adr/0002-rate-limiter-backend.md>`_.

Two decisions worth stating outright.

**The key is never a Redis key.** Identities are hashed with an unsalted SHA-256 before they
reach the store, because every instance must derive the same key from the same caller — a
per-process salt would defeat the whole point. So this digest is genuinely reversible for a
low-entropy key, and it is not offered as a secrecy measure; it exists so an operator running
``KEYS gw:rl:*`` sees digests instead of credentials.

**It fails open.** If Redis is unreachable the request is allowed and
``limiter_unavailable_total`` counts it. A limiter that refuses traffic when its bookkeeping
store is down converts a dependency outage into a full outage, and this gateway's limit protects
a demo, not a payment system. The counter is what makes it honest: fail-open is only acceptable
if the failure is visible.
"""

import hashlib
import math
from types import TracebackType
from typing import Any, Final, Protocol

from gateway.ratelimit import LimiterDescription, RateLimitDecision, parse_spec

KEY_PREFIX: Final[str] = "gw:rl:"
# Bound every Redis hop so a stalled store fails open instead of holding a request open.
# Connect and command timeouts are separate: a reachable host that never answers a command is
# the same availability problem as an unreachable one.
REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS: Final[float] = 0.5
REDIS_SOCKET_TIMEOUT_SECONDS: Final[float] = 0.5

# One round trip, one atomic decision. INCR then a separate EXPIRE would leak a key with no TTL
# whenever the process dies between the two, and a key with no TTL locks its caller out forever.
_CONSUME_SCRIPT: Final[str] = """
local count = redis.call('INCR', KEYS[1])
if count == 1 then
  redis.call('PEXPIRE', KEYS[1], ARGV[1])
end
return {count, redis.call('PTTL', KEYS[1])}
"""


class AsyncRedisClient(Protocol):
    """The slice of ``redis.asyncio.Redis`` this limiter uses."""

    async def eval(self, script: str, numkeys: int, *keys_and_args: Any) -> Any:
        """Run a Lua script server-side and return its reply."""
        ...

    async def aclose(self) -> None:
        """Release the connection pool."""
        ...


class RedisUnavailableError(Exception):
    """Raised by a client when the store cannot be reached."""


def identity_key(identity: str) -> str:
    """Return the Redis key for one caller, digested rather than raw."""

    return f"{KEY_PREFIX}{hashlib.sha256(identity.encode()).hexdigest()}"


class RedisLimiter:
    """Share one fixed window across every instance pointed at the same Redis."""

    def __init__(self, client: AsyncRedisClient, limit: int, window_seconds: float) -> None:
        self._client = client
        self.limit = limit
        self.window_seconds = window_seconds
        self.unavailable_total = 0

    @classmethod
    def from_url(cls, url: str, spec: str) -> "RedisLimiter":
        """Build a limiter from a Redis URL and a rate spec such as ``30/min``."""

        try:
            from redis.asyncio import Redis
        except ImportError as exc:  # pragma: no cover - exercised by the install matrix
            raise RuntimeError(
                "GATEWAY_REDIS_URL is set but the redis extra is not installed. "
                'Install it with: pip install -e ".[redis]"'
            ) from exc
        limit, window_seconds = parse_spec(spec)
        # Explicit port comes from the URL (default 6379). Timeouts are not optional: without
        # them a hung Redis turns every /v1/* into a wait, which defeats fail-open.
        client: AsyncRedisClient = Redis.from_url(
            url,
            decode_responses=False,
            socket_connect_timeout=REDIS_SOCKET_CONNECT_TIMEOUT_SECONDS,
            socket_timeout=REDIS_SOCKET_TIMEOUT_SECONDS,
        )
        return cls(client, limit, window_seconds)

    async def consume(self, identity: str) -> RateLimitDecision:
        """Consume one slot for ``identity`` from the shared window."""

        window_ms = int(self.window_seconds * 1000)
        try:
            reply = await self._client.eval(
                _CONSUME_SCRIPT, 1, identity_key(identity), window_ms
            )
        except Exception:
            # Fail open, and count it. See the module docstring.
            self.unavailable_total += 1
            return RateLimitDecision(allowed=True, retry_after=0)

        count = int(reply[0])
        ttl_ms = int(reply[1])
        if count <= self.limit:
            return RateLimitDecision(allowed=True, retry_after=0)
        # A negative PTTL means "no expiry recorded"; charge the full window rather than
        # reporting a retry time that has already passed.
        remaining_ms = ttl_ms if ttl_ms > 0 else window_ms
        return RateLimitDecision(allowed=False, retry_after=max(1, math.ceil(remaining_ms / 1000)))

    def describe(self) -> LimiterDescription:
        """Report a shared window that reaches every instance on this store."""

        return LimiterDescription(
            backend="redis",
            limit=self.limit,
            window_seconds=self.window_seconds,
            scope="deployment",
        )

    async def aclose(self) -> None:
        """Release the underlying connection pool."""

        await self._client.aclose()

    async def __aenter__(self) -> "RedisLimiter":
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()
