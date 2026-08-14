# Architecture

AI Platform is a policy edge, not a monolith. It forwards protocol-compatible HTTP requests to
independently deployable systems and remains useful when none are running.

```mermaid
flowchart LR
    C[Client] -->|X-API-Key| G[Gateway :8080]
    G --> A[Auth]
    A --> L[Per-key fixed window]
    L --> R[Prefix rewrite]
    R -->|optional HTTP| P1[P1 production-rag]
    R -->|optional HTTP| P2[P2 research agent]
    R -->|optional HTTP| P3[P3 orchestration]
    R -->|optional HTTP| P4[P4 RepoMind]
    G --> S[Status aggregator]
    S -. short /health probe .-> P1
    S -. short /health probe .-> P2
    S -. short /health probe .-> P3
    S -. short /health probe .-> P4
    S --> U[Read-only console]
```

## Request path

```text
request
  → assign/propagate X-Request-ID
  → redact metadata before logging
  → authenticate X-API-Key
  → consume per-key rate-limit slot
  → enforce body size and JSON writes
  → resolve prefix and configured URL
  → forward without gateway credentials
  → return upstream response or typed edge error
```

The gateway rewrites by contract rather than blindly stripping the first path segment. For
example, `/v1/rag/query` becomes P1 `/v1/query`, while `/v1/code/ask` remains P4
`/v1/code/ask`. This keeps client routing stable while respecting the four existing APIs.

## Failure design

| Boundary | HTTP | `error_type` | Behavior |
|---|---:|---|---|
| missing/wrong key | 401 | `unauthorized` | no upstream call |
| rate exceeded | 429 | `rate_limited` | includes `Retry-After` |
| oversized body | 413 | `payload_too_large` | no upstream call |
| non-JSON write | 415 | `unsupported_media_type` | no upstream call |
| URL empty | 503 | `upstream_unconfigured` | immediate, expected free path |
| connection/timeout | 502 | `upstream_down` | bounded by configured timeout |

Expected failures use the shared envelope
`{error, error_type, request_id}`. The status surface intentionally collapses upstream detail to
`up`, `down`, or `unconfigured`; it does not expose response bodies or credentials.

## Observability boundary

`/metrics` is an open JSON endpoint backed by `gateway.metrics.MetricsRegistry`: one lock, four
counters, incremented in the same middleware that assigns the request id, so every response —
including the ones produced by the `GatewayError` handler — is counted exactly once. It is
deliberately not Prometheus, not persistent, and not per-key: a single free-tier process cannot
honestly offer a scrape target that survives a restart, and per-key series would leak which keys
exist. Aggregate counts are the largest claim this deployment can support.

`/v1/platform/journal` sits one level below the counters and answers the other question an
operator asks: not "how many", but "which ones". `gateway.journal.RequestJournal` is a
`deque(maxlen=capacity)` behind the same lock discipline, appended from the same middleware after
the response is produced — so a journal read never contains itself, and the ordering of an entry
is the ordering of a completed response, not of a started request.

Two boundaries define it. The first is identity: the journal stores `key_id`, a SHA-256 digest of
the supplied key salted with a value generated at process start. A truncated digest of a
low-entropy key would otherwise be trivially reversible, and an unsalted one would let two
deployments correlate the same caller; the per-process salt makes the column a correlation handle
inside one process and nothing more. It is never exposed, and the raw key never leaves the header.
The second is retention: the buffer holds `GATEWAY_JOURNAL_CAPACITY` entries in one process's
memory, so the response states `capacity`, `recorded_total`, and `dropped_total` rather than
implying completeness. An audit log needs durable storage and a retention policy; this is neither,
and it says so in its own payload.

Keying the route is not about the data being sensitive — it names no key and no upstream — but
about the shape: an unauthenticated endpoint that lists recent traffic is a free reconnaissance
surface, and `/health` plus `/metrics` already cover what an anonymous monitor legitimately needs.

## Contract boundary

The OpenAPI document is generated, not hand-maintained, but the *failure* half of it is easy to
let rot: examples are strings, and strings do not fail tests. `gateway.errors.ERROR_CATALOG` is
therefore the single place pairing a status code with its `error_type` and a representative
message. The raise sites (`unauthorized()`, `rate_limited()`, `payload_too_large()`,
`unsupported_media_type()`) and the published examples both read from it, and `tests/test_errors.py`
drives a real request per code and asserts the served `error_type` still equals the documented one.
A code path that changes its type without changing the catalog fails; a catalog edited without a
matching implementation fails too.

## Scaling boundary

Rate limiting is a `RateLimiter` protocol with two implementations, chosen by
`build_rate_limiter` from one environment variable. `InMemoryLimiter` is the default and what the
public host runs: thread-safe within one Python process, deterministic in tests, and free. It is
not a distributed quota system, and it no longer has to pretend otherwise — `describe()` reports
`scope: "process"` and `/metrics` publishes it, so the reach of the limit is data rather than a
claim in prose.

`RedisLimiter` is the multi-instance implementation of the same protocol: one Lua script running
`INCR` plus a conditional `PEXPIRE`, so the increment and its TTL cannot be separated by a crash.
It is an optional extra, never installed by CI, imported only when `GATEWAY_REDIS_URL` is set,
and it fails open with a counter when the store is unreachable. The public deployment does not set
that variable, so a deployment-wide 429 remains PLANNED rather than shipped-and-implied. Full
reasoning in [ADR-0002](adr/0002-rate-limiter-backend.md).

## Tracing boundary

Every request opens a span in the same middleware that assigns the request id. The default
implementation is `NullTracer`: a process-singleton span that discards attributes. That is the
production path on the free host — not a stub waiting for a ticket. `GATEWAY_OTEL=1` selects
`OtelTracer`, which imports the optional OpenTelemetry SDK and attaches a console exporter. The
SDK is never a hard dependency; CI does not install it; the public host leaves the flag off.
`/metrics` publishes `tracing: "none"` or `tracing: "otel-console"` so the active backend is
visible without reading environment variables.

## Configuration boundary

The four upstream URL settings, `GATEWAY_REDIS_URL`, and `GATEWAY_OTEL` all default off. Empty
string is the spelled form of "unconfigured" for URLs; non-empty values must be absolute
`http://` or `https://` bases. Nothing in the repository commits a value for any of them. The
status console treats `unconfigured` as a neutral configuration state and names the env var that
would opt each service in. Full reasoning in [ADR-0003](adr/0003-optional-upstreams.md).

Fly remains an alternate Docker host path in `fly.toml` (**PLANNED**). The live free-path host is
Vercel; see [SHIP](SHIP.md).
