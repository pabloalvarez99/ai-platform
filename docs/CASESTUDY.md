# Case study — ai-platform

Four portfolio services already worked on their own. This one is about what happens at the
edge in front of them: who is allowed in, what a caller is allowed to send, what a reviewer can
see, and what happens when an upstream is missing or dead.

The free-path gateway shipped as
[v0.1.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0). The weeks-depth
campaign (request journal, complete OpenAPI, limiter protocol, OTel seam, optional upstreams)
is [v0.2.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.2.0). This case study
explains the decisions that stayed true across both.

## Why a gateway is not “the four systems”

A diagram with five boxes is easy to misread. The honest statement is narrower: **this repository
is the edge**. It authenticates, rate-limits, rewrites four prefixes, journals what one process
just served, and reports whether each optional upstream is configured. It does not implement
retrieval, research agents, multi-agent orchestration, or code Q&A. Those live in four other
repositories, each independently cloneable and runnable without this gateway.

That split is deliberate. Bundling P1–P4 into one compose-by-default monorepo would make the
default experience depend on sibling checkouts, couple four release cadences to one edge policy,
and turn “portfolio of five systems” into “one system with five directories.” The free path
therefore starts **gateway-only**: empty upstream URLs, four `unconfigured` badges, and a typed
`503 upstream_unconfigured` on every proxy call. That is the product working, not a degraded
demo.

The public host is the same claim online:
[pax-ai-gateway.vercel.app](https://pax-ai-gateway.vercel.app). It runs P5 only. Setting sibling
URLs in the Vercel project to make the console look greener would be the specific lie this
repository exists to avoid. Opt-in is local and operator-driven; see
[ADR-0003](adr/0003-optional-upstreams.md).

## Why fixture keys

`dev-local` is printed in the README, the OpenAPI document, the default allowlist, and the
hosted deployment’s environment **on purpose**. It is a published fixture, not a credential.

The free path must demonstrate a protected surface without provisioning a real secret. An opaque
key that looks real is worse than a key that advertises it is fake: reviewers treat the opaque one
as secret, paste it into tickets, and forget to rotate it. A fixture named `dev-local` has no
security value by construction. The blast radius is “anyone can hit a demo that proxies to
nothing,” which is the free path itself.

Anything beyond a demo replaces `GATEWAY_API_KEYS` from a secret store. That replacement is
mandatory language in the README and [ADR-0001](adr/0001-demo-key.md), not a footnote. The journal
never stores the raw key either — only a process-salted `key_id` digest — so even fixture traffic
does not leave a copy of the header on disk.

## Why Fly is still PLANNED

`fly.toml` and a Dockerfile remain in the tree as an alternate long-running host path. Fly is
**not** the live production surface. Creating a Fly app is still blocked on billing in this
account, and the live host is already Vercel: Python 3.12 via `@vercel/python`, git-connected to
`main`, public at `pax-ai-gateway.vercel.app`.

Keeping Fly as PLANNED rather than half-deployed matters for honesty. A `fly.toml` without a
running app is a documented option. A README that says “deployed on Fly” after a failed
`apps create` is a claim the portfolio cannot verify. The weeks-depth work therefore improves the
edge contracts (journal, OpenAPI, limiter protocol, OTel seam) on the host that actually exists,
and leaves Fly labelled PLANNED in SHIP and the release notes.

Serverless has its own honesty tax: rate limits, `/metrics`, and the journal are **per function
instance**, not fleet-wide. Redis limiting is implemented and optional; the public host does not
set `GATEWAY_REDIS_URL`, so it does not claim a global 429. See
[ADR-0002](adr/0002-rate-limiter-backend.md).

## Why `/health` is open and `/v1/*` is not

`/health` answers one question — is this process alive — and it answers it to anyone. That is
what makes it useful: a container orchestrator, a compose healthcheck, a load balancer, and a
reviewer with `curl` all need it *before* they have credentials. It returns `{"status", "service"}`
and nothing else.

Everything under `/v1/*` either reaches an upstream or describes the platform’s shape.
`/v1/platform/status` is protected for that reason — it is the most tempting route to leave open,
and it is the route that tells an unauthenticated caller which upstreams exist and which are
reachable. That is reconnaissance, so it takes a key. The correct path is
`/v1/platform/status`; there is no `/v1/status`.

The console at `/` is the deliberate exception, and it is narrow: it renders the *same* snapshot
server-side, on a route that performs no proxying and accepts no input. `unconfigured` is a
first-class neutral state with a legend, not a red error.

## Why the in-memory rate limit is honest

The default limiter is a fixed window in a Python dict behind a lock. Redis exists as an optional
extra behind the same `RateLimiter` protocol, but CI and the public host use memory. Adding Redis
to the free path would buy a network round trip, a credential, and a failure mode to protect a
demo that proxies to nothing.

So the limit is exactly what it claims: **per key, per process (or per shared store when Redis is
set), fixed window**, returning a typed 429 with `Retry-After`. `/metrics` publishes
`rate_limiter.scope` so the guarantee is data, not prose. Distributed limiting on the public host
stays PLANNED.

## Observability as a seam, not a dependency

Tracing follows the same free-path rule as Redis. Call sites always open a span; the default
`NullTracer` records nothing; `GATEWAY_OTEL=1` plus the optional `.[otel]` extra swaps in a
console exporter. The public host leaves the flag off. Counters on `/metrics` name the decision
(`auth_denied`, `rate_limited`, `upstream_unconfigured`, `upstream_ok`, `upstream_down`) rather
than only the status class, so a free-path 503 is distinguishable from a configured 502.

## What the evidence actually shows

![The status console on the free path: gateway up, all four upstreams unconfigured](assets/ui-status-unconfigured.png)

*Gateway-only free path. Four unconfigured upstreams as a configuration state, gateway up,
request id visible in the footer. The API key in this environment is the fake `dev-local`
fixture.*

![The same console with one upstream reporting up](assets/ui-status-partial.png)

*The same console with one upstream pointed at a local stub that answers `/health`. It shows the
`up` badge rendering; it is not P1, and no portfolio service ran to produce it.*

Both files are generated by `python scripts/capture_ui.py`, which starts the gateway itself on an
ephemeral loopback port with empty upstream URLs, pins the viewport and the request id, and
prints a SHA-256 digest so a second run can be compared byte for byte.

## What this repository does not claim

It does not run P1–P4. It does not carry production traffic. It does not enforce a
deployment-wide rate limit on the public host. It does not ship OpenTelemetry to a collector by
default. Fly remains PLANNED; Vercel is the live free-path host. It does not show that routing
four AI systems through one edge improves any answer. Those absences are named here and in
[SHIP.md](SHIP.md) rather than implied by a diagram.
