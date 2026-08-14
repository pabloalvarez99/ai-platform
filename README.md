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
```

Open `http://127.0.0.1:8080/` for the read-only service console. The default upstream URLs are
empty, so the four services appear as `unconfigured`; this is the expected $0 free path.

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
| Hosted free-path gateway | **LIVE** | [pax-ai-gateway.vercel.app](https://pax-ai-gateway.vercel.app) — Vercel, empty upstreams, `X-API-Key: dev-local`. Does **not** run P1–P4. |

LIVE means the gateway behavior is implemented and tested. It does **not** mean this repository
runs P1–P4, carries production traffic, or proves that combining the systems improves answer
quality.

The hosted deployment is serverless, and that changes how two numbers should be read. Rate limits
and `/metrics` counters live in the memory of a single Vercel isolate — there is no Redis or other
shared store — so the limit is enforced per isolate rather than per deployment, and a client spread
across several warm isolates can exceed it in aggregate while `/metrics` reports only one isolate's
slice of traffic. Isolates are recycled, so those counters reset without warning and a request that
lands on a cold one pays a cold start of a few hundred milliseconds up to a couple of seconds. The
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
| `/metrics` | — | open, in-process counters; no upstream call |

`/metrics` returns JSON: uptime, `http_requests_total`, counts per status class, and separate
`unauthorized_total` / `rate_limited_total`. It is open for the same reason `/health` is — the
numbers are aggregates for one process, name no key and no upstream, and gating them would mean
handing out one more secret. Counters live in memory and reset when the process restarts.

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
| four `*_URL` variables | empty | opt in to each upstream |

The limiter is intentionally process-local: it is deterministic and dependency-free for the
portfolio path, but counters are not shared across replicas. A distributed store remains PLANNED.

## Architecture and verification

See [architecture](docs/architecture.md), the [case study](docs/CASESTUDY.md),
[ADR-0001](docs/adr/0001-demo-key.md), and the [compose runbook](docs/SHIP.md).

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
