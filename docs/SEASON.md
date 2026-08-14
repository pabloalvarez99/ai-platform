# Season plan — ai-platform (P5) toward v1.0

**Status:** Month 3 complete on branch — checklist in §10 (tag **v1.0.0** only after production still four unconfigured)  
**Baseline:** `main@98970d4` · release **v0.3.0** · hosted **https://pax-ai-gateway.vercel.app** (Vercel project **`pax-ai-gateway` only**)  
**Branch / worktree:** `a4/p5-v1-season` · `C:\dev\portfolio-workers\a4-p5-v1-season`  
**Horizon:** ~90 days · three months · season OK only when §10 is green  
**Authority:** portfolio master plan §10 (P5), §13 (security), §30.9 (platform tech), §39 (stretch); ADR-0001–0004; dispatch `2026-08-14-v1-season`

This document is the edge ledger for the quarter. It freezes threat model, invariants, quota-as-data design, audit export shape, proxy/chaos proof plan, load honesty, runbook incidents, and the v1.0 checklist. **Week 1 ships only this design.** Weeks 2–4 implement Month 1 surfaces; Months 2–3 follow only after the prior month’s doors close. No subagents. A4 owns only this repo.

---

## 1. Mission for the quarter

v0.3.0 already proves a **bounded free-path edge**: API-key auth, per-key fixed-window limiter (memory default, Redis opt-in protocol), in-process journal with salted `key_id`, OpenAPI + security headers, sibling **fixture** proxy contracts (`respx`, offline CI), captain-only [PREVIEW-UPSTREAMS.md](PREVIEW-UPSTREAMS.md), production still **four unconfigured**. Fly remains **PLANNED** when billing blocks a free deploy — document, do not theater.

A staff interviewer will still ask:

1. Is **quota policy data** (a file you can review), or an env string + if-statements?
2. Can an operator **export an audit slice** without ever seeing raw keys?
3. Does the proxy **fail typed** under sibling 429/502/timeout, with `request_id` intact?
4. After you put numbers on a slide, are they **single-isolate honesty** or fake capacity planning?

**Season answer:** make the edge **operable** — quota policy as committed data matching today’s `30/min` default; journal audit export as JSONL with hashed keys only; expanded offline sibling contracts + chaos; optional preview (never production); a real load artifact against public **health and 401 only**; runbook for unconfigured / 401 storm / preview-at-prod; CASESTUDY ≥ 1500 words on why the gateway is **not** the four systems; release **v1.0.0** only when the checklist is green **and** production curl still shows four unconfigured.

If “done” means more security headers alone, the assignment was misunderstood.

---

## 2. What is already LIVE (do not regress)

| Surface | Evidence on baseline `98970d4` |
| --- | --- |
| Free-path host | https://pax-ai-gateway.vercel.app — empty upstreams, four `unconfigured` |
| Auth | `X-API-Key`; fixture `dev-local` (published, not a secret); 401 envelope |
| Rate limit | `GATEWAY_RATE_LIMIT` default **`30/min`**; `InMemoryLimiter`; `scope: process` in `/metrics` |
| Limiter protocol | `RateLimiter` + Redis opt-in ([ADR-0002](adr/0002-rate-limiter-backend.md)); no global-429 claim on public host |
| Status | **`GET /v1/platform/status`** (not `/v1/status`); keyed; probes optional `/health` |
| Journal | `GET /v1/platform/journal`; salted `key_id`; ring buffer; no raw keys |
| Proxy prefixes | `/v1/rag/*`, `/v1/research/*`, `/v1/tasks/*`, `/v1/code/*` → typed unconfigured / down |
| Errors | `{error, error_type, request_id}` + OpenAPI catalog |
| Guardrails | max body, JSON content-type on writes |
| Contract tests | `tests/fixtures/siblings/` + `test_proxy_contracts.py` (respx, offline) |
| Preview discipline | [PREVIEW-UPSTREAMS.md](PREVIEW-UPSTREAMS.md); [ADR-0004](adr/0004-production-env-stays-empty.md) |
| OTel | `NullTracer` default; `GATEWAY_OTEL=1` opt-in |
| Fly | **PLANNED** (billing / free-tier theater out of scope until captain unblocks) |

**Wrong path:** `/v1/status` → `route_not_found`. **No P1 public host.** Never cite `production-rag.vercel.app` (Ipsura). Siblings for optional preview only: `pax-agentic-rag`, `pax-orchestration`, `pax-repomind`.

---

## 3. Threat model (edge, not product SaaS)

| ID | Threat | Failure mode | Season control |
| --- | --- | --- | --- |
| **T1** | **Key leak** | Raw API key in logs, journal, metrics, export, or chat dumps | Never store/return raw keys; journal/export use salted `key_id` only; fixture `dev-local` is public on purpose (ADR-0001); tests assert `dev-local` absent from export bytes (I2, I14) |
| **T2** | **Journal leak / recon** | Unauthenticated traffic map; cross-process key correlation | Journal route requires key; salt is per-process and secret; capacity + `dropped_total` prevent “full audit log” fiction (I2, I13) |
| **T3** | **SSRF via URL env** | Operator sets `*_URL` to internal metadata, link-local, or file schemes; gateway probes/forwards | Settings allow only absolute `http://`/`https://` with hostname; empty = unconfigured; no path in base URL; Season: document forbidden classes in runbook; optional deny-list for link-local/metadata **only if** tests stay free of network (I1, I6, Month 2/3 runbook) |
| **T4** | **Stampede / multi-instance bypass** | Clients fan out across Vercel isolates; aggregate > `30/min` while each process allows | Public host `scope: process` published in `/metrics`; no global-429 claim (I3, I4); Redis is opt-in multi-instance story, fail-open with counter (I12); load artifact labels single isolate (Month 3) |
| **T5** | **Edge pretends to be four systems** | Production upstreams set; README implies hosted P1–P4 | ADR-0004; production curl must stay four unconfigured for v1.0 tag; agents do not set production env (I5, I6, I15) |
| **T6** | **Credential forwarding** | Gateway `X-API-Key` leaked to sibling hosts | Proxy never forwards gateway credentials; only allowlisted headers + minted `X-Request-ID` (I7) |
| **T7** | **Typed-error amnesia** | Upstream 429/502/timeout become opaque 500 or lose `request_id` | Chaos suite Month 2; catalog + request_id on every gateway-generated error (I8, I9) |
| **T8** | **Preview contamination** | Preview env copied to Production; or “preview pointed at prod” without runbook | PREVIEW-UPSTREAMS captain-only; dry-run script if CLI cannot set preview; incident runbook Month 3 (I5, Month 3) |
| **T9** | **Quota opacity** | Limit only in env string / hardcode; no reviewable policy artifact | Month 1 quota policy file as data; default equals today’s 30/min (I10, I11) |
| **T10** | **Fly / Redis theater** | Claim distributed limit or multi-region without deploy | Fly PLANNED if billing blocks; Redis not required on Vercel; matrix docs + skip without `REDIS_URL` (I3, I12, honesty list) |

---

## 4. Fifteen invariants

Each invariant is **normative**. **Test now** = enforced on baseline `98970d4`. **Season** = when remaining proof lands if not already green.

| # | Invariant | Test now | Season proof |
| ---: | --- | --- | --- |
| **I1** | Empty upstream URL ⇒ **`unconfigured`**, not mocked `up`, not silent invent. Non-empty must be absolute `http://`/`https://` with hostname. | Yes (settings + status + proxy 503) | Keep; Month 1 transcripts; Month 3 still true on production curl |
| **I2** | Journal (and season audit export) store **only salted `key_id` / hashed identity**, never raw keys. Fixture key `dev-local` must **never** appear in export payload bytes. | Partial (journal snapshot + existing redaction test) | **Month 1:** JSONL audit export + explicit `dev-local` absence test |
| **I3** | Default limiter backend is **memory**; public host does **not** claim global/deployment-wide 429. `/metrics.rate_limiter.scope` is truth. | Yes (ADR-0002, metrics) | Keep entire season; load notes say single isolate |
| **I4** | `GATEWAY_RATE_LIMIT` default remains **`30/min`** unless policy file overrides with an equivalent documented default. | Yes (settings default) | Month 1 policy file default matches 30 req / 60 s per key identity |
| **I5** | **Preview ≠ production.** Production `pax-ai-gateway` keeps all four `*_URL` empty (ADR-0004). Agents never set production env. | Process + docs | Month 2 dry-run/preview; Month 3 gate: production still four unconfigured |
| **I6** | Correct status path is **`/v1/platform/status`**. `/v1/status` is not a product path (`route_not_found`). No P1 public host claim. | Yes (routes + OpenAPI) | Hosted 401/200 transcripts Month 1; CASESTUDY Month 3 |
| **I7** | Gateway **does not forward** its own API key (or other credentials) to upstreams. | Yes (proxy header allowlist) | Chaos + contract tests remain green |
| **I8** | Every gateway-generated failure uses `{error, error_type, request_id}` and echoes **`X-Request-ID`**. | Yes (error catalog tests) | Month 2 chaos: sibling 429/502/timeout preserve id |
| **I9** | Transport failure / timeout ⇒ typed **`502 upstream_down`** (or catalog equivalent); empty URL ⇒ **`503 upstream_unconfigured`**; never stack-trace HTML as the free path. | Yes | Month 2 expands chaos matrix |
| **I10** | **Quota policy is data:** a committed file (YAML/JSON) maps key identity → requests-per-window; runtime loads it; default row equals today’s behavior. | No | **Month 1 weeks 2–4** + characterization tests |
| **I11** | Policy change without code change is the design goal: swapping the file (with tests) changes per-key limits; missing file falls back to `GATEWAY_RATE_LIMIT` / default 30/min, fail-closed to safe default not unlimited. | No | Month 1 implementation + tests |
| **I12** | Redis limiter remains **opt-in** (`GATEWAY_REDIS_URL`); CI and public host do not require Redis. Real Redis tests **skip** without `REDIS_URL`. Fail-open + counter when store down. | Yes (skip + stubs) | Month 2 memory-vs-redis matrix doc/tests |
| **I13** | Journal is **process-scoped** ring buffer: not a fleet audit log. Export documents capacity, recorded, dropped. | Yes (API fields) | Month 1 export metadata; CASESTUDY honesty |
| **I14** | Audit export format is **JSONL** (one entry per line), downloadable, hashed keys only, schema versioned. | No | **Month 1** route or CLI export + OpenAPI |
| **I15** | v1.0 release gate: checklist green **and** production status still four `unconfigured`. No retag of v0.3.0. Fly may remain PLANNED. | Process | **Month 3** only |

### Explicit non-invariants (do not “prove” these)

- That the public host enforces a **global** or multi-region 429.
- That this gateway **is** P1–P4 or hosts their business logic.
- Multi-tenant durable audit storage, SIEM shipping, or long retention.
- OAuth / enterprise IdP (stretch §39 — late, optional).
- Prometheus scrape durability across restarts (current `/metrics` is process JSON).
- Production capacity planning from a single-isolate k6 run.
- A P1 public host existing.

---

## 5. Eval / proof plan (edge equivalent of goldens)

P5 is not an answer-producing system; “n ≥ 40” maps to **contract + chaos + policy characterization**, not retrieval hit@k. Free path stays **`$0`**, offline CI, empty paid keys.

### 5.1 Doctrine

| Tier | Season role |
| --- | --- |
| **0 Ops** | `/metrics` counters, journal/export integrity, `rate_limiter.scope`, unconfigured counts |
| **1 Contract** | every PR: auth, limiter default, proxy fixtures, policy load, export redaction, OpenAPI drift |
| **2 Live / preview** | opt-in only; never default CI; never production env mutation by agents |

### 5.2 Baseline contract surface (v0.3)

Existing: auth, ratelimit, journal, proxy happy/unconfigured, sibling fixture shapes (research done/refused, mao task, repomind ask/symbols), security headers, settings URL validation, redis skip/stub.

### 5.3 Target proof set (season)

| Slice | Min cases / artifacts | Difficulty / honesty predicate |
| --- | ---: | --- |
| **Policy characterization** | ≥ 5 | Default file ≡ 30/min; unknown key falls back; per-key override; unlimited never accidental; invalid policy fails closed |
| **Audit export redaction** | ≥ 3 | Export after traffic with `dev-local`; assert substring `dev-local` absent; only `k_…` / anonymous; schema version present |
| **Sibling v0.3 shapes** | ≥ 6 new fixtures | research **compare**, mao **replay**, repomind **refs** + **history** (plus keep existing); offline respx only |
| **Chaos** | ≥ 6 | sibling 429, 502 body, connect error, timeout, malformed JSON optional; **request_id** stable end-to-end |
| **Hosted transcripts** | ≥ 4 files | status 401, status 200 four unconfigured, journal 401, journal 200 (redacted); Month 1 |
| **Load** | 1 artifact | health + 401 only; n, p50/p95, region, “single isolate” label; Month 3 |
| **Production gate** | 1 curl transcript | four unconfigured immediately before v1.0 tag |

**What we do not measure:** sibling product quality, multi-region RPS, Redis as mandatory free path, “global 429 works on Vercel without Redis”.

---

## 6. Quota policy as data (design; implement Month 1 weeks 2–4)

### 6.1 File shape (normative draft)

Committed path (proposed): `config/quota_policy.json` (or `.yaml` if the repo already prefers YAML — prefer JSON for schema tests).

```json
{
  "schema_version": 1,
  "window_seconds": 60,
  "default_limit": 30,
  "keys": {
    "dev-local": 30
  },
  "notes": "Default matches GATEWAY_RATE_LIMIT 30/min. Identities are API key strings as presented to the edge, not journal key_id digests."
}
```

| Field | Rule |
| --- | --- |
| `schema_version` | Integer; loaders reject unknown major without a migration |
| `window_seconds` | Default 60; must match fixed-window semantics already shipped |
| `default_limit` | Used when key not listed; **30** on free path |
| `keys` | Map of raw key string → positive int limit per window |
| Identity vs `key_id` | Policy keys off the **presented API key** (same as today’s limiter). Journal continues to expose only salted digests. Never put secrets that are not fixtures into this file in git |

### 6.2 Runtime

1. On startup, load policy file if present; else use `GATEWAY_RATE_LIMIT` alone (backward compatible).
2. `consume(identity)` uses per-key limit from policy, else `default_limit`.
3. `/metrics` continues to publish backend + scope; may add `policy_schema_version` later (additive).
4. Characterization tests freeze “empty/default policy ≡ current 30/min behavior”.

### 6.3 Explicit non-goals Month 1

- Sliding window / token bucket rewrite (master plan §30.9 says “token bucket” aspirationally; shipped code is fixed window — do not rename claims without code).
- Distributed quota without Redis.
- Per-route quotas (optional later, not v1.0 gate).

---

## 7. Audit export (design; implement Month 1)

### 7.1 Shape

**JSONL**, one `JournalEntry`-compatible object per line, plus a header line or sidecar metadata:

```json
{"type":"meta","schema_version":1,"capacity":200,"recorded_total":12,"dropped_total":0,"exported_at_offset":1.23}
{"type":"entry","request_id":"…","method":"GET","path":"/v1/platform/status","status":200,"key_id":"k_…","upstream":null,"latency_ms":1.2,"ts_offset":0.4}
```

- Download via existing journal route extension (`format=jsonl` / `download=1`) **or** dedicated `/v1/platform/journal/export` — choose the smaller OpenAPI surface in implementation week; prefer additive query on journal if it stays clear.
- **Hashed keys only** (`key_id`). Test: after requests with `X-API-Key: dev-local`, export body must not contain the ASCII string `dev-local`.
- Still process-scoped; export is not fleet SIEM.

### 7.2 OpenAPI

Document parameters, media type `application/x-ndjson` or `application/jsonl`, 401/429, and the redaction guarantee in the description (description is not the test — tests are).

---

## 8. Month plan

### Month 1 — Policy + audit (Week 1 = this file only)

| Week | Deliverable | Stop condition |
| --- | --- | --- |
| **1** | **`docs/SEASON.md` only** (this file). Commit. **No Month 2 implementation in that commit.** | Design committed |
| **2** | Quota policy file + loader; characterization ≡ 30/min; unit tests | Policy green in CI |
| **3** | Audit export JSONL; `dev-local` never in export; OpenAPI complete for export + policy-related fields if any | Redaction tests green |
| **4** | Hosted transcripts: status 401/200, journal 401/200 (and export if live); archive under `docs/assets/transcripts/` or vault cli-log pointer | Month 1 door below |

**Month 1 exit criteria (not season OK):**

- [ ] SEASON.md on branch with 15 invariants + threat model
- [ ] Quota policy as data; default matches today’s limiter
- [ ] Audit JSONL export; hashed keys only; `dev-local` absence test
- [ ] OpenAPI covers new surfaces
- [ ] Hosted journal + status 401/200 transcripts
- [ ] Digest append for the month
- [ ] Production still four unconfigured (spot check)

### Month 2 — Prove the proxy without lying

1. **Expand respx fixtures** to v0.3 sibling shapes: research **compare**, mao **replay**, repomind **refs/history**. CI stays offline.
2. **Chaos:** sibling 429 / 502 / timeout → typed gateway errors; **`request_id` preserved**.
3. **Optional preview** per PREVIEW-UPSTREAMS.md. If preview env cannot be set, **dry-run script** and stop. **Never set production env.**
4. **Redis matrix:** memory vs redis behavior table; skip real Redis without `REDIS_URL`. Do not require Redis on Vercel.

**Month 2 exit criteria:**

- [ ] New sibling fixtures + contract tests green offline
- [ ] Chaos matrix green
- [ ] Preview dry-run or real preview documented; production untouched
- [ ] Redis matrix + skip discipline
- [ ] Digest append

### Month 3 — Operate + v1.0

1. **Load:** k6 or script against public host **health and 401 only** (do not burn sibling quotas). Publish n, p50/p95, region, **“single isolate”**.
2. **Runbook** incidents: “all unconfigured”, “401 storm”, “preview pointed at prod”.
3. **CASESTUDY ≥ 1500 words:** expand [CASESTUDY.md](CASESTUDY.md) — why the gateway is not the four systems; quota-as-data; audit honesty; limiter scope.
4. **`gh release create v1.0.0`** only if checklist green **and** production curl still four unconfigured. List PLANNED (Fly, global 429 without Redis, OAuth, durable SIEM).

**Month 3 / season OK gate:** full checklist in §10.

---

## 9. Load artifact (design; implement Month 3)

| Rule | Detail |
| --- | --- |
| Targets | `GET /health` (or `/`) and unauthenticated `GET /v1/platform/status` expecting **401** |
| Forbidden | Authenticated floods that hammer journal; proxy prefixes that would hit siblings if misconfigured |
| Metrics | n, p50, p95, error rate, wall time, region (e.g. caller network + Vercel region if known) |
| Label | **Single isolate / serverless honesty — not production capacity planning** |
| Artifact path | `docs/assets/load/` or `docs/releases/v1.0.0-load.md` + raw JSON |

---

## 10. v1.0.0 checklist (season OK requires all)

- [x] This `docs/SEASON.md` lists 15 invariants and which have tests
- [x] Threat model (key leak, journal leak, SSRF via URL env, stampede) still accurate
- [x] Quota policy as data; default ≡ 30/min; characterization tests
- [x] Audit export JSONL; hashed keys only; `dev-local` never in export
- [x] OpenAPI complete for journal/export/status/proxy errors
- [x] Hosted transcripts: status + journal 401/200
- [x] Sibling v0.3 fixture contracts + chaos (429/502/timeout) offline
- [x] Preview dry-run or preview-only wiring; **production env empty**
- [x] Redis matrix documented; no Redis required on Vercel
- [x] Load artifact: health + 401 only; n; p50/p95; single-isolate label
- [x] Runbook: unconfigured, 401 storm, preview→prod
- [x] CASESTUDY ≥ 1500 words; no invented SOTA; gateway ≠ four systems
- [x] Offline free path tests green on season branch (CI on main after merge)
- [x] Production curl: **four unconfigured** immediately before tag (re-check at release)
- [x] Release notes v1.0.0 list what is still **PLANNED**
- [ ] Tag **v1.0.0** only once; do not retag v0.3.0 *(release step)*
- [x] Fly: explicitly **PLANNED** with billing/block note (no theater)

---

## 11. Still PLANNED after v1.0 (honesty list)

- **Fly.io** multi-region gateway deploy (if billing still blocks free path — say so)
- Deployment-wide 429 on the **public** Vercel host without Redis (and Redis-backed public host is a captain decision, not agent default)
- Durable multi-instance audit log / SIEM export
- OAuth / Auth0 / WorkOS (§39 stretch)
- Prometheus-compatible long-lived `/metrics`
- Token-bucket limiter (if fixed window remains, do not claim token bucket)
- P1 public host integration on production gateway
- Committing live sibling URLs into production config

---

## 12. Hosted and CI contracts

| Surface | Rule |
| --- | --- |
| Project | **`pax-ai-gateway`** |
| URL | **https://pax-ai-gateway.vercel.app** |
| Status path | **`/v1/platform/status`** only |
| Fixture key | `X-API-Key: dev-local` (public fixture) |
| Production upstreams | **All empty** unless captain sets them (agents do not) |
| CI | Offline; respx fixtures; Redis/OTel optional extras skipped or stubbed |
| Preview | Captain-only; PREVIEW-UPSTREAMS.md; never production |
| Load | Health + 401 only against public host |
| P1 host | **None** — leave `PRODUCTION_RAG_URL` empty on public demos |

---

## 13. Failure taxonomy (edge)

| `error_type` | Meaning this season |
| --- | --- |
| `unauthorized` | Missing/wrong key (401) |
| `rate_limited` | Window exhausted (429 + `Retry-After`); scope from `/metrics` |
| `payload_too_large` | Body over `GATEWAY_MAX_BODY_BYTES` (413) |
| `unsupported_media_type` | Non-JSON write (415) |
| `route_not_found` | Unknown prefix or wrong path e.g. `/v1/status` (404) |
| `upstream_unconfigured` | Empty URL for prefix (503) — free path success mode |
| `upstream_down` | Connect/timeout/transport (502) |
| Upstream 4xx/5xx bodies | Forwarded when configured; chaos documents preservation of gateway `request_id` header even when body is upstream’s |

---

## 14. Week 1 stop line

**This commit must contain design only:** `docs/SEASON.md`.

Do **not** in the Week 1 commit: implement policy loader, export route, new fixtures, k6, Fly deploy, production env, or claim Month 1/season OK.

Next session starts Month 1 Week 2 at §6–§7 implementation against characterization tests.
