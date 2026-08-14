# Runbook — ai-platform gateway (P5)

Operator notes for the free-path edge at https://pax-ai-gateway.vercel.app.

**Status path:** `GET /v1/platform/status` (not `/v1/status`).  
**Fixture key:** `X-API-Key: dev-local` (public, not a secret).  
**Production rule:** four upstream URLs stay empty unless the captain changes them (ADR-0004).

---

## Incident: status all unconfigured

### Symptom

```json
{"services":{"rag":"unconfigured","research":"unconfigured","mao":"unconfigured","repomind":"unconfigured","gateway":"up"}}
```

Proxy prefixes return `503` with `error_type: upstream_unconfigured`.

### Is this broken?

**Usually no.** On the public free path this is the **designed** state. The gateway is up; optional upstreams are empty. Treat it as healthy free-path operation unless someone expected a local/preview wiring.

### Checks

1. Confirm host is production free-path, not a mis-copied preview URL.
2. `GET /health` → 200 `{"status":"ok","service":"gateway"}`.
3. `GET /metrics` → `rate_limiter.scope` is `process` on the public host.
4. If a **local** demo expected siblings: set env per [PREVIEW-UPSTREAMS.md](PREVIEW-UPSTREAMS.md); do not set production.

### Resolution

- Public demo: document and continue; no code change.
- Local/preview demo: set `AGENTIC_RAG_URL` / `MAO_URL` / `REPOMIND_URL` only in that environment; leave `PRODUCTION_RAG_URL` empty (no P1 host).

---

## Incident: 401 storm

### Symptom

Sudden rise in `auth_denied_total` on `/metrics`, or many clients receiving:

```json
{"error":"A valid X-API-Key header is required.","error_type":"unauthorized","request_id":"…"}
```

### Likely causes

1. Clients omitted `X-API-Key` (scrapers, bad scripts, load tools aimed at `/v1/*`).
2. Wrong key after someone rotated `GATEWAY_API_KEYS` away from `dev-local` without updating clients.
3. Intentional unauthenticated probes (status is protected on purpose).

### Checks

1. Sample `/v1/platform/journal?format=jsonl` (with a valid key) — look for `status: 401` paths; never expect raw keys in the export.
2. Confirm allowlist env on the deployment (fixture vs real secret store).
3. If load testing: only hit `/health` and unauthenticated status (expect 401); do not authenticate flood journal.

### Resolution

- For demo hosts using `dev-local`: publish the fixture key in README; no rotation drama.
- For non-demo keys: rotate out-of-band, update clients, do not paste secrets into the vault or Notion.

---

## Incident: preview accidentally pointed at prod

### Symptom

A “preview” demo shows sibling hosts as `up`, but the URL is still `pax-ai-gateway.vercel.app` production, or production env vars were written while following a preview recipe.

### Why it matters

Production four-unconfigured is a portfolio honesty contract (ADR-0004). Wiring siblings into production turns “edge that proxies nothing” into “partial live platform” that cloners cannot reproduce without those env values.

### Checks

```powershell
curl -s -H "X-API-Key: dev-local" https://pax-ai-gateway.vercel.app/v1/platform/status
# Must show four unconfigured.
```

Or:

```powershell
pwsh -File scripts/preview_upstreams_dry_run.ps1 -CheckProduction
```

### Resolution

1. **Unset production** upstream env vars on the Vercel project (`PRODUCTION_RAG_URL`, `AGENTIC_RAG_URL`, `MAO_URL`, `REPOMIND_URL`).
2. Redeploy production if needed; re-check status.
3. Use local env or **Preview** scope only for live sibling demos ([PREVIEW-UPSTREAMS.md](PREVIEW-UPSTREAMS.md)).
4. Prefer `scripts/preview_upstreams_dry_run.ps1` when unsure — it never writes production.

---

## Quick reference

| Path | Auth | Free-path expectation |
| --- | --- | --- |
| `/health` | no | 200 ok |
| `/metrics` | no | process counters + limiter scope |
| `/v1/platform/status` | yes | gateway up, four unconfigured |
| `/v1/platform/journal` | yes | recent entries; `?format=jsonl` audit export |
| `/v1/rag|research|tasks|code/*` | yes | 503 unconfigured on public host |

**Fly:** PLANNED if billing blocks deploy — do not claim Fly is live.  
**Global 429:** not claimed on the public host without Redis (`scope: process`).
