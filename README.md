# AI Platform Gateway

<p align="center">
  <a href="https://github.com/pabloalvarez99/production-rag"><img src="https://img.shields.io/badge/P1-production--rag-0ea5e9" alt="P1 production-rag" /></a>
  <a href="https://github.com/pabloalvarez99/agentic-rag-research"><img src="https://img.shields.io/badge/P2-agentic--rag-a78bfa" alt="P2 agentic-rag" /></a>
  <a href="https://github.com/pabloalvarez99/multi-agent-orchestration"><img src="https://img.shields.io/badge/P3-multi--agent-22c55e" alt="P3 multi-agent" /></a>
  <a href="https://github.com/pabloalvarez99/repomind"><img src="https://img.shields.io/badge/P4-repomind-f59e0b" alt="P4 repomind" /></a>
  <a href="https://github.com/pabloalvarez99/ai-platform"><img src="https://img.shields.io/badge/P5-ai--platform-6b7280" alt="P5 ai-platform" /></a>
</p>

[![CI](https://github.com/pabloalvarez99/ai-platform/actions/workflows/ci.yml/badge.svg)](https://github.com/pabloalvarez99/ai-platform/actions/workflows/ci.yml)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB.svg)](https://www.python.org/)
[![License: MIT](https://img.shields.io/badge/license-MIT-2ea44f.svg)](LICENSE)

> Production-shaped AI systems: free-path demos, real architecture, measurable behavior,
> honest scope.

AI Platform is the operations edge for a five-project AI engineering portfolio. One FastAPI
gateway adds API-key authentication, per-key rate limits, request IDs, bounded prefix proxying,
guardrails, and a status console without bundling or requiring any upstream service.

## Try the gateway

> **The hosted gateway is offline since November 2026.** The Vercel project behind
> `pax-ai-gateway.vercel.app` is paused. Start the gateway locally (next section) and run the
> same block against `http://127.0.0.1:8080`; the responses are the ones described here.

```bash
curl -s http://127.0.0.1:8080/health
curl -s http://127.0.0.1:8080/metrics
curl -s http://127.0.0.1:8080/v1/platform/status          # 401, no key
curl -s -H "X-API-Key: dev-local" http://127.0.0.1:8080/v1/platform/status
curl -s -H "X-API-Key: dev-local" "http://127.0.0.1:8080/v1/platform/journal?limit=5"
curl -s -H "X-API-Key: dev-local" http://127.0.0.1:8080/v1/rag/query   # 503, unconfigured
curl -s http://127.0.0.1:8080/openapi.json
```

The status path is `/v1/platform/status` — there is no `/v1/status`. The four upstreams are
deliberately empty on the public host, so the status snapshot reports four `unconfigured`
services and every `/v1/{rag,research,tasks,code}` call answers with the typed
`503 upstream_unconfigured`. That is the free path working as designed, not an outage.

`dev-local` is a **published fixture, not a credential**. It is printed in this README, in the
OpenAPI document, and in the deployment's own environment on purpose: the hosted gateway proxies
to nothing, so the key gates a demo, not access to data. Anything beyond a demo replaces
`GATEWAY_API_KEYS` from a secret store.

Interactive contract: `/docs` and `/openapi.json` on a local run.

## Try free — gateway only

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python -m pip install -e ".[dev]"
.\.venv\Scripts\python -m uvicorn gateway.main:app --port 8080
```

```powershell
Invoke-RestMethod http://127.0.0.1:8080/health
Invoke-RestMethod http://127.0.0.1:8080/v1/platform/status `
  -Headers @{"X-API-Key"="dev-local"}
Invoke-RestMethod http://127.0.0.1:8080/openapi.json | Select-Object -ExpandProperty info
```

Open `http://127.0.0.1:8080/` for the read-only service console. The default upstream URLs are
empty, so the four services appear as `unconfigured`; this is the expected $0 free path.
Captain-only preview wiring (never production) is documented in
[docs/PREVIEW-UPSTREAMS.md](docs/PREVIEW-UPSTREAMS.md).

![Status console on the free path: gateway up, four upstreams unconfigured](docs/assets/ui-status-unconfigured.png)

Gateway-only, fake key `dev-local`, request id visible in the footer. Regenerate with
`pip install -e ".[docs]" && playwright install chromium && python scripts/capture_ui.py`; the
script starts the gateway itself, pins the viewport and request id, and prints a SHA-256 digest
so a rerun is comparable byte for byte. That comparison is only valid for the pinned
`playwright==1.62.0` and the Chromium build it installs: another version can rasterise the same
DOM differently, so a digest change after an upgrade means "recommit the PNGs", not "the console
changed".

`dev-local` is a public local fixture—not a credential. Replace `GATEWAY_API_KEYS` through a
secret store in any non-demo deployment.

## Delivery status

| Milestone | Status | Evidence |
|---|---|---|
| M0 · gateway health + CI | LIVE | open `/health`; offline CI |
| M1 · four prefix proxies | LIVE | rewrite, 502/503, and request-ID tests |
| M2 · API-key auth | LIVE | typed 401 tests; `/health` remains open |
| M3 · in-memory rate limit | LIVE | per-key fixed window, typed 429 + `Retry-After` |
| M4 · status API + console | LIVE | mocked `up/down/unconfigured` probes and accessible HTML |
| M5 · request guardrails | LIVE | 413, 415, credential/prompt redaction tests |
| M6 · architecture + runbook | LIVE | [architecture](docs/architecture.md) and [SHIP](docs/SHIP.md) |
| M7 · v0.1.0 release | LIVE | changelog, release notes, exact-SHA CI, public tag |
| M8 · status console capture | LIVE | [free-path PNG](docs/assets/ui-status-unconfigured.png) rebuilt by `scripts/capture_ui.py` |
| M9 · live portfolio E2E | LIVE (opt-in) | `pytest -m e2e`, skipped unless `RUN_PORTFOLIO_E2E=1` and four URLs are set |
| M10 · open `/metrics` | LIVE | per-process request, status-class, 401, and 429 counters |
| M11 · request journal | LIVE | keyed `/v1/platform/journal`, salted `key_id`, ring-buffer and drop tests |
| M12 · complete OpenAPI | LIVE | every public route documented; typed 401/404/413/415/429/502/503 examples asserted against live responses |
| M13 · limiter protocol | LIVE | `RateLimiter` + memory default + optional Redis; [ADR-0002](docs/adr/0002-rate-limiter-backend.md); no global-429 claim on the public host |
| M14 · OTel seam + optional upstreams | LIVE | `NullTracer` default; `GATEWAY_OTEL=1` console exporter; empty `*_URL` = unconfigured; [ADR-0003](docs/adr/0003-optional-upstreams.md) |
| M15 · edge hygiene | LIVE | security headers; Redis timeouts/port; journal fixture-key redaction test; hostname-required URLs |
| M16 · sibling proxy contracts | LIVE | `respx` + `tests/fixtures/siblings/*`; empty→503; transport→502; request-id pass-through; no Vercel in CI |
| M17 · preview-only upstream recipe | LIVE | [PREVIEW-UPSTREAMS](docs/PREVIEW-UPSTREAMS.md); production env stays empty ([ADR-0004](docs/adr/0004-production-env-stays-empty.md)) |
| Hosted free-path gateway | **OFFLINE** | `pax-ai-gateway.vercel.app` is paused since November 2026. It ran on Vercel with empty upstreams and `X-API-Key: dev-local`, and did **not** run P1–P4. Fly remains **PLANNED**. |

LIVE means the gateway behavior is implemented and tested. It does **not** mean this repository
runs P1–P4, carries production traffic, or proves that combining the systems improves answer
quality.

The hosted deployment is serverless, and that changes how its numbers should be read. The
fixed-window rate limiter, the `/metrics` counters, and the request journal all live in the memory
of one Vercel function instance — there is no Redis or other shared store — so the limit is
enforced per instance rather than per deployment, concurrent invocations that share an instance
share its window, and a client spread across several warm instances can exceed the advertised
limit in aggregate while `/metrics` and the journal report only that one instance's slice of
traffic. Instances are recycled, so all of it resets without warning and a request that lands on a
cold one pays a cold start of a few hundred milliseconds up to a couple of seconds. The
hosted gateway still runs **P5 only** and never runs P1–P4. Pushes to `main` deploy it
automatically; see [SHIP](docs/SHIP.md) for the connection and the verification curls.

## Routes and rewrite contract

All `/v1/*` routes, including status, require `X-API-Key`. `/`, `/health`, and `/metrics` are open.

| Gateway route | Environment variable | Upstream rewrite |
|---|---|---|
| `/v1/rag/query` | `PRODUCTION_RAG_URL` | `/v1/query` |
| `/v1/research` | `AGENTIC_RAG_URL` | `/v1/research` |
| `/v1/tasks` | `MAO_URL` | `/v1/tasks` |
| `/v1/code/ask` | `REPOMIND_URL` | `/v1/code/ask` |
| `/v1/platform/status` | all four, optional | probes each configured `/health` |
| `/v1/platform/journal` | — | keyed; last N requests this process served; no upstream call |
| `/metrics` | — | open, in-process counters; no upstream call |
| `/openapi.json`, `/docs` | — | open; every route above, with typed 401/413/415/429/502/503 |

`/metrics` returns JSON: uptime, `http_requests_total`, counts per status class, and counters
named after the decision the edge made rather than the status code it produced —
`auth_denied_total`, `rate_limited_total`, `upstream_unconfigured_total`, `upstream_ok_total`,
`upstream_down_total`. The last two are the pair worth watching: a 503 from an empty URL is the
free path behaving correctly, a 502 from a configured one is an incident, and a status class
cannot tell them apart. It also publishes `rate_limiter` — backend, limit, window, and `scope` —
so the reach of the limit is a fact in the payload rather than a claim in the docs.

It is open for the same reason `/health` is: the numbers are aggregates for one process, name no
key and no upstream, and gating them would mean handing out one more secret. Counters live in
memory and reset when the process restarts.

### Request journal

`GET /v1/platform/journal` returns the last requests this gateway process served, newest first:
`request_id`, `method`, `path`, `status`, `key_id`, `upstream`, `latency_ms`, and `ts_offset`.
Add `?limit=N` to narrow the window and `?download=true` to receive the same JSON as a file.

```json
{"request_id":"…","method":"GET","path":"/v1/rag/query","status":503,
 "key_id":"k_9f2c1d0a7b34","upstream":"rag","latency_ms":1.42,"ts_offset":12.8}
```

`key_id` is a digest of the supplied key salted with a value generated when the process starts.
The raw key is never stored, logged, or returned, and the identifier is deliberately not
comparable across restarts or instances — it groups a burst by caller inside one process and
nothing more. The journal is a ring buffer of `GATEWAY_JOURNAL_CAPACITY` entries in that same
process: `dropped_total` reports what it already evicted, both numbers reset when the process
does, and a request never appears in its own response because entries are recorded after the
response is produced. It answers "what did this instance just serve"; it is not an audit log.

The gateway preserves query parameters and JSON bodies, strips its own `X-API-Key`, and forwards
`X-Request-ID` (or creates one). Unset upstreams fail immediately with typed 503; configured but
unreachable upstreams return typed 502.

```json
{"error":"The rag upstream is not configured.","error_type":"upstream_unconfigured","request_id":"…"}
```

## Connect local portfolio services

Set only the services you are actually running:

```powershell
$env:PRODUCTION_RAG_URL="http://127.0.0.1:8000"
$env:AGENTIC_RAG_URL="http://127.0.0.1:8010"
$env:MAO_URL="http://127.0.0.1:8030"
$env:REPOMIND_URL="http://127.0.0.1:8020"
$env:GATEWAY_API_KEYS="dev-local"
```

With all four running, the opt-in end-to-end suite checks the gateway from the outside: liveness,
a typed 401 without a key, a status snapshot with no `unconfigured` service, one small free-path
POST per prefix, and a typed 502 against a deliberately closed port.

```powershell
.\scripts\e2e_local.ps1          # bash: ./scripts/e2e_local.sh
```

The script's header documents how a human starts P1–P4 and the gateway; it checks each `/health`
first and refuses to run if anything is down. It is never called from CI, and these tests are
deselected by default — `pytest` alone runs the mocked free path only.

The upstream repositories remain independent and optional:
[P1 production-rag](https://github.com/pabloalvarez99/production-rag),
[P2 agentic-rag-research](https://github.com/pabloalvarez99/agentic-rag-research),
[P3 multi-agent-orchestration](https://github.com/pabloalvarez99/multi-agent-orchestration), and
[P4 repomind](https://github.com/pabloalvarez99/repomind).

## Configuration

| Variable | Default | Purpose |
|---|---|---|
| `GATEWAY_API_KEYS` | `dev-local` | comma-separated key allowlist |
| `GATEWAY_RATE_LIMIT` | `30/min` | fixed-window limit per API key |
| `GATEWAY_MAX_BODY_BYTES` | `1048576` | maximum proxied request body |
| `GATEWAY_UPSTREAM_TIMEOUT_SECONDS` | `1.0` | proxy and health-probe timeout |
| `GATEWAY_JOURNAL_CAPACITY` | `200` | requests retained by the in-process journal |
| `GATEWAY_REDIS_URL` | empty | opt in to the shared-window limiter; empty means in-memory |
| `GATEWAY_OTEL` | false | opt in to the OpenTelemetry console exporter; default is `NullTracer` |
| four `*_URL` variables | empty | opt in to each upstream; empty stays `unconfigured` ([ADR-0003](docs/adr/0003-optional-upstreams.md)) |

Rate limiting sits behind a `RateLimiter` protocol with two implementations. `InMemoryLimiter` is
the default and what the public host runs: a fixed window per key in one process's memory,
deterministic and dependency-free. `RedisLimiter` is the multi-instance story — one atomic
`INCR` + `PEXPIRE` Lua script so every instance shares one window — and it is used only when
`GATEWAY_REDIS_URL` is set, from the optional extra:

```powershell
.\.venv\Scripts\python -m pip install -e ".[redis]"
$env:GATEWAY_REDIS_URL="redis://127.0.0.1:6379/0"
```

CI runs the memory limiter and installs no Redis. The Redis decision logic is covered on every CI
run through a stub client; the one test that needs a real server is skipped unless `REDIS_URL` is
set. `/metrics` publishes which backend is live and its `scope`, so the reach of the limit is
never something you have to take on trust.

**The public deployment does not set `GATEWAY_REDIS_URL`**, so it does not enforce a
deployment-wide 429 and does not claim to. Shipping the capability is not the same as running it.
Reasoning in [ADR-0002](docs/adr/0002-rate-limiter-backend.md).

Tracing is the same shape: call sites always open a span, the default `NullTracer` records
nothing, and `GATEWAY_OTEL=1` with `pip install -e ".[otel]"` prints spans to the console. The
public host leaves the flag off. Upstream URLs stay empty unless an operator sets them; the
public Vercel project prefers empty over a greener screenshot
([ADR-0003](docs/adr/0003-optional-upstreams.md)).

## Architecture and verification

See [architecture](docs/architecture.md), the [case study](docs/CASESTUDY.md),
[ADR-0001](docs/adr/0001-demo-key.md), [ADR-0002](docs/adr/0002-rate-limiter-backend.md),
[ADR-0003](docs/adr/0003-optional-upstreams.md), and the [compose runbook](docs/SHIP.md).

```powershell
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m mypy src/gateway
.\.venv\Scripts\python -m pytest -q
```

Default tests mock all network calls. P1–P4 and provider keys are never required by pytest or CI;
the `e2e` marker is deselected unless a human opts in as described above.

## Series and license

This is P5—“operate as a platform”—in the
[AI Engineering Portfolio](https://github.com/pabloalvarez99?tab=repositories).
Licensed under [MIT](LICENSE).
