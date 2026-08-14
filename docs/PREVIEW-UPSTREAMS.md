# Preview upstreams (captain-only)

How to point a **non-production** gateway at sibling hosts for a live proxy demo — without
touching the public free-path deployment.

Production on [pax-ai-gateway.vercel.app](https://pax-ai-gateway.vercel.app) keeps every
upstream URL empty. That is intentional. See [ADR-0003](adr/0003-optional-upstreams.md) and
[ADR-0004](adr/0004-production-env-stays-empty.md).

## Environment names

| Variable | Gateway prefix | Sibling rewrite |
|---|---|---|
| `PRODUCTION_RAG_URL` | `/v1/rag/*` | `{URL}/v1/*` |
| `AGENTIC_RAG_URL` | `/v1/research/*` | `{URL}/v1/research/*` |
| `MAO_URL` | `/v1/tasks/*` | `{URL}/v1/tasks/*` |
| `REPOMIND_URL` | `/v1/code/*` | `{URL}/v1/code/*` |

Values must be absolute `http://` or `https://` base URLs with a hostname (no trailing path).
Empty string means `unconfigured`.

There is **no P1 public host**. Leave `PRODUCTION_RAG_URL` empty unless you are running
`production-rag` yourself on loopback.

## Local preview (recommended)

```powershell
# From a clone with siblings running, or against the public sibling hosts:
$env:AGENTIC_RAG_URL = "https://pax-agentic-rag.vercel.app"
$env:MAO_URL = "https://pax-orchestration.vercel.app"
$env:REPOMIND_URL = "https://pax-repomind.vercel.app"
# Leave PRODUCTION_RAG_URL unset — no P1 host.
$env:GATEWAY_API_KEYS = "dev-local"

py -3.12 -m uvicorn gateway.main:app --port 8080
```

Verify:

```powershell
Invoke-RestMethod http://127.0.0.1:8080/v1/platform/status -Headers @{"X-API-Key"="dev-local"}
# research/mao/repomind should be "up"; rag remains "unconfigured"

Invoke-RestMethod http://127.0.0.1:8080/v1/research -Method POST `
  -Headers @{"X-API-Key"="dev-local"; "Content-Type"="application/json"} `
  -Body '{"question":"what is free path?"}'
```

## Vercel preview deployment (optional)

Only if the Vercel CLI is linked and you are willing to set **Preview** env, never Production:

```powershell
# Preview scope only — do not pass --environment production
vercel env add AGENTIC_RAG_URL preview
vercel env add MAO_URL preview
vercel env add REPOMIND_URL preview
# Skip PRODUCTION_RAG_URL unless you have a private P1 URL for that preview.
vercel --yes
```

Confirm the **production** project still has empty upstreams after any preview experiment:

```powershell
curl -s -H "X-API-Key: dev-local" https://pax-ai-gateway.vercel.app/v1/platform/status
# Must still show four unconfigured.
```

## How to unset

**Local:**

```powershell
Remove-Item Env:AGENTIC_RAG_URL, Env:MAO_URL, Env:REPOMIND_URL, Env:PRODUCTION_RAG_URL -ErrorAction SilentlyContinue
```

**Vercel preview:**

```powershell
vercel env rm AGENTIC_RAG_URL preview
vercel env rm MAO_URL preview
vercel env rm REPOMIND_URL preview
```

Restart or redeploy after unsetting. Status should return every upstream to `unconfigured`.

## What this is not

- Not a production wiring recipe.
- Not permission to commit sibling URLs into `.env.example`, `vercel.json`, or `docker-compose.yml`.
- Not a claim that the public gateway hosts P1–P4. The console and `/v1/platform/status` keep
  `unconfigured` as a first-class neutral state.
- Not a Fly deploy. Fly remains **PLANNED**.

## Offline proof

Contract tests under `tests/test_proxy_contracts.py` replay committed fixtures from
`tests/fixtures/siblings/` via `respx`. CI never needs the Vercel hosts to prove rewrite,
request-id pass-through, empty-URL `503 upstream_unconfigured`, and transport `502`.
