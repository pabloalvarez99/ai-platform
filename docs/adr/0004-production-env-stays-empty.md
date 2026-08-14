# ADR-0004: Production environment stays empty of upstream URLs

- Status: Accepted
- Date: 2026-08-14
- Relates to [ADR-0003](0003-optional-upstreams.md). Runbook: [PREVIEW-UPSTREAMS](../PREVIEW-UPSTREAMS.md).

## Context

v0.2.0 proved the gateway free path: public host, empty upstreams, four `unconfigured` badges.
v0.3.0 proves the **proxy contract** against recorded sibling shapes in CI. That makes it
tempting to "finish the demo" by setting `AGENTIC_RAG_URL`, `MAO_URL`, and `REPOMIND_URL` on
the production Vercel project so `/v1/research` returns a real body from the live host.

That temptation is exactly how the free path dies:

1. A cloner hits production, sees three green badges, copies the curl, and cannot reproduce it.
2. README and status UI start implying "four systems hosted here" even if the HTML still says
   unconfigured on cold days when someone unset one variable.
3. CI cannot assert the production claim offline once production diverges from the empty default.

Sibling hosts exist (`pax-agentic-rag`, `pax-orchestration`, `pax-repomind`). There is still no
P1 public host. Wiring production to three of four siblings is a partial live system, not the
portfolio product claim for P5.

## Decision

**Production env for `pax-ai-gateway` keeps all four upstream variables empty.**

- Preview and local sessions may set URLs. Production does not.
- Captain-only steps live in `docs/PREVIEW-UPSTREAMS.md` (how to set, how to unset, never
  production).
- Contract tests use `respx` + committed fixtures; they never require Vercel in CI.
- Status UI and OpenAPI keep `unconfigured` as a first-class neutral state. Copy must never
  claim that this deployment hosts the four systems.

## Consequences

- Public curls in the README remain true forever: four `unconfigured`, typed
  `503 upstream_unconfigured` on every proxy prefix.
- A live multi-upstream demo is a local or preview act, documented and reversible.
- Tagging a release that wires production would violate this ADR even if every test is green.
