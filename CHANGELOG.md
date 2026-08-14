# Changelog

All notable changes to this project are documented in this file. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added

- Series navigation badges (P1–P5) and `docs/CASESTUDY.md`.
- `scripts/capture_ui.py` and the regenerated free-path status console captures in
  `docs/assets/`.
- Opt-in live end-to-end suite (`tests/test_e2e_live.py`, marker `e2e`), skipped unless
  `RUN_PORTFOLIO_E2E=1` and the four upstream URLs are set, with `scripts/e2e_local.ps1` and
  `scripts/e2e_local.sh` documenting the human-run setup. Default pytest and CI are unchanged:
  gateway-only, mocked, no upstream required.
- Open `GET /metrics` reporting process uptime, total HTTP requests, requests per status class,
  and separate unauthorized (401) and rate-limited (429) counters, in memory and per process.
- `fly.toml` for a gateway-only public deployment: existing Dockerfile, forced HTTPS,
  `/health` check, one 256 MB shared machine that auto-stops, empty upstreams. Not deployed —
  `fly apps create` is blocked on Fly billing, so the hosted milestone stays PLANNED and no URL
  is published.

### Changed

- `[docs]` pins `playwright==1.62.0` exactly, and the capture script and README now state that
  byte-stability of the committed PNGs holds only for that pin and its Chromium build.
- The opt-in E2E port probe keeps its loopback socket bound until the 502 assertion finishes, so
  another process cannot claim the port mid-test, and the per-prefix routing assertion now also
  rejects 413, 415, and 429 as "the gateway answered, the upstream never saw it".

## [0.1.0] - 2026-08-14

### Added

- FastAPI gateway with open health and a credential-free local path.
- Four explicit prefix rewrites with typed unconfigured/down failures and request-ID propagation.
- API-key authentication and per-key in-memory fixed-window rate limiting.
- Protected aggregate status API and accessible read-only console.
- Body-size, JSON content-type, and sensitive metadata redaction guardrails.
- Gateway-only Dockerfile, optional-profile Compose topology, architecture, ADR, and SHIP runbook.
- Offline CI with Ruff, strict mypy, and pytest; no upstream or provider credential required.

[Unreleased]: https://github.com/pabloalvarez99/ai-platform/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/pabloalvarez99/ai-platform/releases/tag/v0.1.0
