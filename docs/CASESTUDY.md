# Case study — ai-platform (P5 edge)

Four portfolio services already worked on their own. This one is about what happens at the
edge in front of them: who is allowed in, what a caller is allowed to send, what a reviewer can
see, and what happens when an upstream is missing or dead.

The free-path gateway shipped as
[v0.1.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0). The weeks-depth
campaign (request journal, complete OpenAPI, limiter protocol, OTel seam, optional upstreams)
is [v0.2.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.2.0). Sibling fixture
contracts and preview-only discipline are [v0.3.0](https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.3.0).
This case study explains the decisions that stayed true across those releases and through the
v1.0 season: **quota policy as data**, **audit export without raw keys**, **proxy chaos with
request ids**, and **honest load numbers on a single serverless isolate**.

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
[ADR-0003](adr/0003-optional-upstreams.md) and [ADR-0004](adr/0004-production-env-stays-empty.md).

Interviewers sometimes push: “but if you already have three live siblings, why not wire them?”
Because **wiring is configuration, not product**. A cloner who forks only `ai-platform` must get
a coherent free path without secret URLs and without discovering that “green badges” required
someone else’s Vercel project. Production empty upstreams are a reproducibility feature. Preview
and local sessions may point at siblings; production does not unless the captain deliberately
breaks that rule — and the season runbook treats “preview pointed at prod” as an incident.

There is still **no P1 public host**. Leaving `PRODUCTION_RAG_URL` empty is not incomplete
homework; it is the true topology. Claiming four live systems behind one gateway would invent a
host that does not exist.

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
does not leave a copy of the header on disk. The v1.0 audit export (`?format=jsonl`) hardens that
rule with a mechanical test: after traffic authenticated as `dev-local`, the export body must not
contain the ASCII string `dev-local` at all.

## Why Fly is still PLANNED

`fly.toml` and a Dockerfile remain in the tree as an alternate long-running host path. Fly is
**not** the live production surface. Creating a Fly app is still blocked on billing in this
account, and the live host is already Vercel: Python 3.12 via `@vercel/python`, git-connected to
`main`, public at `pax-ai-gateway.vercel.app`.

Keeping Fly as PLANNED rather than half-deployed matters for honesty. A `fly.toml` without a
running app is a documented option. A README that says “deployed on Fly” after a failed
`apps create` is a claim the portfolio cannot verify. The depth and season work therefore improve
edge contracts (journal, OpenAPI, limiter protocol, policy file, audit export, chaos fixtures)
on the host that actually exists, and leave Fly labelled PLANNED in SHIP and the release notes.

Serverless has its own honesty tax: rate limits, `/metrics`, and the journal are **per function
instance**, not fleet-wide. Redis limiting is implemented and optional; the public host does not
set `GATEWAY_REDIS_URL`, so it does not claim a global 429. See
[ADR-0002](adr/0002-rate-limiter-backend.md) and [REDIS-MATRIX.md](REDIS-MATRIX.md).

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

Master-plan language sometimes says “token bucket.” What shipped is a **fixed window**. Renaming
the claim without changing the code would be the same class of honesty bug as claiming a global
429 on Vercel memory. The season therefore documents the fixed window and leaves token-bucket as
a future implementation of the same protocol if needed.

## Quota policy as data (v1.0 season)

Until the season, the free-path budget lived as `GATEWAY_RATE_LIMIT=30/min` plus code defaults.
That works, but it is awkward to review: “what is the policy?” becomes “grep the env parser.”
v1.0 adds `config/quota_policy.json` — schema version, window seconds, default limit, optional
per-key overrides — loaded at process start. The committed default is **30 requests per 60
seconds**, including an explicit `dev-local: 30` row so the fixture key is not an invisible
special case.

Characterization tests freeze the equivalence: the file’s default matches `parse_spec("30/min")`.
Blank `GATEWAY_QUOTA_POLICY_PATH` still falls back to the env string for experiments and unit
tests that need a 1/min window. Invalid schema versions and missing configured paths fail closed
rather than silently becoming unlimited — unlimited would be the worst stealth bug an edge can
grow.

Policy identities are **presented API keys**, the same identity the limiter already used. The
journal continues to expose only salted digests. That asymmetry is intentional: policy is an
operator document that must name fixture keys; audit export is a shareable artifact that must
not.

## Audit export without raw keys

Operators ask two questions: “how many?” (`/metrics`) and “which ones?” (journal). Neither is a
fleet SIEM. The journal is a ring buffer in one process; `dropped_total` and `capacity` are part
of the payload so nobody mistakes it for complete history. The season adds JSONL export via
`GET /v1/platform/journal?format=jsonl`: a meta line with schema version and totals, then one
entry per line with `key_id` only.

Why JSONL instead of only pretty JSON? Because export is for tooling — stream-friendly lines,
easy redaction tests, easy append into larger investigations without pretending the gateway
stores durable multi-tenant audit logs. OpenAPI documents the media type
`application/x-ndjson` so the contract is not a hidden query flag.

Threat model here is **journal leak** and **key leak**: the route stays keyed; digests stay
salted per process; export tests forbid the fixture string `dev-local` in the body. If a real
key ever appears in a log destined for the second brain, it must be redacted before archival —
the same portfolio-wide rule, enforced here with a unit test rather than hope.

## Proxy contracts and chaos without lying

v0.3 proved prefix rewrites against recorded sibling shapes offline. v1.0 expands those fixtures
to research **compare**, multi-agent **replay**, and repomind **refs/history** — still via
`respx`, still without calling Vercel from CI. That matters because CI that needs sibling hosts
is CI that fails when a demo is recycled, and because contract tests should pin **gateway
behaviour**, not sibling product quality.

Chaos is the other half: when a sibling returns 429 or an application 502, the gateway
**forwards** the status and body while keeping `X-Request-ID` stable and never forwarding
`X-API-Key`. When the network itself fails (connect error, read/write timeout), the gateway
synthesizes a typed `502 upstream_down` envelope with `request_id` in the JSON body. Empty URL
still short-circuits to `503 upstream_unconfigured` even if chaos headers look exciting. Those
distinctions are how an edge stays debuggable: transport vs application vs configuration are
different operator stories.

## Preview is not production

[PREVIEW-UPSTREAMS.md](PREVIEW-UPSTREAMS.md) is captain-only on purpose. Agents do not set
production env. When preview credentials or CLI access are unavailable, `scripts/preview_upstreams_dry_run.ps1`
prints the intended Preview variables, refuses to write production, and can read-only check that
production still shows four unconfigured. That is enough for the season: the **procedure** is
proven; the temptation to “just set prod so the demo looks better” is named as an incident in
[RUNBOOK.md](RUNBOOK.md).

## Load numbers that refuse capacity theater

Month 3 publishes `docs/assets/load.json` from `scripts/load_public_edge.py`. The script hits
only public **health** (expect 200) and unauthenticated **status** (expect 401), with N≥100 per
target. It does not authenticate, does not call journal, and does not touch proxy prefixes that
might hammer siblings if production were ever miswired.

The artifact includes p50, p95, per-target ok counts, a region note, and the label **single
isolate**. That label is not modesty theater; it is the correct claim for a Vercel Python
function under one caller network path. Using those numbers to sell multi-region capacity or to
prove a global rate limit would invert the whole honesty project. The runbook’s “401 storm”
section also exists so load tools aimed at `/v1/*` are recognized as noise, not outages.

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

Hosted HTTP transcripts under `docs/assets/transcripts/` capture production status and journal
at 401 and 200 without inventing success paths that production does not offer. Load numbers live
in `docs/assets/load.json` with the single-isolate disclaimer.

## What this repository does not claim

It does not run P1–P4. It does not carry production traffic. It does not enforce a
deployment-wide rate limit on the public host. It does not ship OpenTelemetry to a collector by
default. Fly remains PLANNED; Vercel is the live free-path host. It does not show that routing
four AI systems through one edge improves any answer. It does not provide multi-tenant durable
audit storage, OAuth, or Prometheus scrape durability across restarts. Those absences are named
here, in [SHIP.md](SHIP.md), in [SEASON.md](SEASON.md), and in the v1.0.0 release notes rather
than implied by a diagram with five green boxes.

## Closing

Staff-level edge work is mostly refusal: refuse to store keys, refuse to claim global limits you
do not enforce, refuse to wire production to make a screenshot prettier, refuse to call a load
test a capacity plan, refuse to pretend the gateway *is* the four systems it can optionally
proxy. What remains is small, testable, and operable — policy as a file, export as JSONL, chaos
with stable request ids, and a free path that still shows four `unconfigured` badges on purpose.
