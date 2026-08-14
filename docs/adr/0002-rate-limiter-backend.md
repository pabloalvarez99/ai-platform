# ADR-0002: One limiter protocol, in-memory by default, Redis by opt-in

- Status: Accepted
- Date: 2026-08-14
- Supersedes nothing. Relates to [ADR-0001](0001-demo-key.md).

## Context

The gateway enforces `GATEWAY_RATE_LIMIT` per API key. Until now that was one concrete class,
`FixedWindowRateLimiter`, holding windows in a dict in process memory. It is correct, thread-safe,
free, and deterministic in tests — and it is also the only thing the code could ever be, because
nothing separated *the policy* ("30 requests per key per minute") from *where the counter lives*.

The hosted deployment made that gap visible. Vercel runs the gateway as Python functions. Under
Fluid Compute, concurrent invocations can share one function instance and therefore one process
memory, while separate warm instances hold entirely separate counters. So the deployed limit is
enforced per instance. A client spread across several warm instances can exceed the advertised
rate in aggregate without any single instance seeing a violation, and nothing in the code or the
response said so.

Three things needed deciding: what the free path runs, what a real multi-instance deployment
would run, and what the public host is allowed to claim.

## Decision

**A `RateLimiter` protocol, two implementations, and the scope published in `/metrics`.**

`gateway.ratelimit.RateLimiter` is a `Protocol` with `consume(identity) -> RateLimitDecision` and
`describe() -> LimiterDescription`. `build_rate_limiter(spec, redis_url)` picks the backend:
empty `GATEWAY_REDIS_URL` — the default everywhere, including production — returns
`InMemoryLimiter` and never imports the optional dependency.

`consume` is `async` even though `InMemoryLimiter` never awaits. A protocol shaped around the
synchronous backend would have to be widened the moment a networked one appeared, and widening a
protocol after call sites exist means editing all of them. The memory backend pays for an
already-scheduled coroutine; that is the cheaper side of the trade.

`describe()` exists so the guarantee is data, not prose. `/metrics` publishes
`{"backend": "memory", "limit": 30, "window_seconds": 60, "scope": "process"}`. `scope` is the
honest field: `process` means the window is shared only by requests that land on the same
instance; `deployment` means every instance consults the same store.

### Why memory is the Vercel default

The free tier has no shared store, and adding one would not buy a stronger guarantee here — it
would buy a weaker system. Redis on the free path means a network round trip on every `/v1/*`
request, a new failure mode, a credential to hold, and a bill, all to coordinate one instance
with itself. The free path's own honesty rule applies: the gateway proxies to nothing on the
public host, so the limit is protecting a demo. Deterministic, dependency-free, and correctly
labelled beats distributed and unpaid-for.

### Why Redis is the multi-instance story

Multiple instances need one atomic counter, which is exactly what Redis is good at.
`RedisLimiter` runs `INCR` plus a conditional `PEXPIRE` inside one Lua script, so the increment
and the TTL cannot be separated by a crash — `INCR` followed by a separate `EXPIRE` leaves a key
with no TTL if the process dies between them, and a key with no TTL locks its caller out
permanently.

Two deliberate properties:

- **Identities are hashed, unsalted, before they become Redis keys.** Every instance must derive
  the same key from the same caller, so the per-process salt used by the request journal is not
  available here. That makes the digest genuinely reversible for a low-entropy key, and it is not
  claimed as a secrecy measure. It exists so an operator running `KEYS gw:rl:*` sees digests
  rather than credentials.
- **It fails open.** If Redis is unreachable, the request is allowed and
  `unavailable_total` counts it. A limiter that refuses traffic when its bookkeeping store is
  down converts a dependency outage into a full outage. Fail-open is only defensible if the
  failure is visible, which is what the counter is for. The Redis client is constructed with
  0.5s connect and command timeouts so a hung store reaches that path instead of holding the
  request open; the port is taken from the URL (default 6379).

Redis is an extra (`pip install -e ".[redis]"`), never installed by CI, and imported only inside
`build_rate_limiter` when a URL is set.

### Why the public host still does not claim a global 429

Because it would not be true. Nothing about adding a Redis backend to the codebase changes what
`pax-ai-gateway.vercel.app` enforces: `GATEWAY_REDIS_URL` is unset there, so the deployment runs
the memory limiter and its windows reach exactly one function instance. Shipping the capability
and then describing production as if it were using it is the specific failure this repository
exists to avoid — the same rule that keeps four upstreams reported as `unconfigured` instead of
mocked. The public host reports `"scope": "process"`, README and SHIP describe a fixed window
scoped to one function instance, and a reader who wants a deployment-wide limit is told exactly
which environment variable turns one on.

## Consequences

- CI stays offline and dependency-free: no Redis service container, no extra install. The Redis
  decision logic is still covered on every run through a stub client; only the
  "does a real server agree" test is skipped, and it is skipped loudly unless `REDIS_URL` is set.
- The optional import is unresolvable in CI by design, so mypy carries a scoped
  `ignore_missing_imports` for `redis.*`. The client is narrowed to the `AsyncRedisClient`
  protocol at the boundary, so nothing downstream of that import is untyped.
- `/metrics` gained a field that can contradict the documentation. That is the point: if someone
  later points production at Redis, `scope` changes without anyone remembering to edit prose.
- A future limiter (token bucket, sliding window, per-route limits) is a third implementation of
  the same protocol rather than a rewrite of the dependency.
- Distributed limiting on the public host remains **PLANNED**, not shipped.
