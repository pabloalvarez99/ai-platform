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
