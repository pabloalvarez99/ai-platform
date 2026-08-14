"""Quota policy as data — default matches today's 30/min free path."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from gateway.main import create_app
from gateway.quota_policy import (
    QuotaPolicyDocument,
    default_policy_path,
    load_quota_policy,
)
from gateway.ratelimit import InMemoryLimiter, build_rate_limiter, parse_spec
from gateway.settings import Settings

REPO_ROOT = Path(__file__).resolve().parents[1]
COMMITTED_POLICY = REPO_ROOT / "config" / "quota_policy.json"


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def test_committed_policy_file_matches_thirty_per_minute() -> None:
    assert COMMITTED_POLICY.is_file()
    policy = load_quota_policy(COMMITTED_POLICY)
    assert policy is not None
    assert policy.schema_version == 1
    assert policy.default_limit == 30
    assert policy.window_seconds == 60.0
    assert policy.keys["dev-local"] == 30
    # Equivalence to the historical env default.
    limit, window = parse_spec("30/min")
    assert policy.default_limit == limit
    assert policy.window_seconds == window


def test_default_settings_load_committed_policy() -> None:
    app = create_app(Settings())
    policy = app.state.quota_policy
    limiter = app.state.rate_limiter

    assert policy is not None
    assert policy.default_limit == 30
    assert isinstance(limiter, InMemoryLimiter)
    assert limiter.limit == 30
    assert limiter.window_seconds == 60.0
    assert limiter.limit_for("dev-local") == 30
    assert limiter.describe().scope == "process"


def test_blank_policy_path_falls_back_to_gateway_rate_limit() -> None:
    app = create_app(Settings(gateway_rate_limit="5/min", gateway_quota_policy_path=""))
    assert app.state.quota_policy is None
    limiter = app.state.rate_limiter
    assert isinstance(limiter, InMemoryLimiter)
    assert limiter.limit == 5
    assert limiter.window_seconds == 60.0


def test_per_key_override_from_policy_file(tmp_path: Path) -> None:
    path = tmp_path / "quota.json"
    path.write_text(
        '{"schema_version":1,"window_seconds":60,"default_limit":30,'
        '"keys":{"busy-key":2,"dev-local":30}}',
        encoding="utf-8",
    )
    clock = FakeClock()
    app = create_app(
        Settings(gateway_api_keys="busy-key,dev-local", gateway_quota_policy_path=str(path)),
        clock=clock,
    )
    client = TestClient(app)
    busy = {"X-API-Key": "busy-key"}
    roomy = {"X-API-Key": "dev-local"}

    assert client.get("/v1/rag/query", headers=busy).status_code == 503
    assert client.get("/v1/rag/query", headers=busy).status_code == 503
    denied = client.get("/v1/rag/query", headers=busy)
    assert denied.status_code == 429
    assert denied.json()["error_type"] == "rate_limited"
    # Another key still has the default 30 budget.
    assert client.get("/v1/rag/query", headers=roomy).status_code == 503


def test_unknown_key_uses_default_limit_not_unlimited(tmp_path: Path) -> None:
    path = tmp_path / "quota.json"
    path.write_text(
        '{"schema_version":1,"window_seconds":60,"default_limit":1,"keys":{"named":5}}',
        encoding="utf-8",
    )
    policy = load_quota_policy(path)
    assert policy is not None
    limiter = InMemoryLimiter.from_policy(policy, clock=FakeClock())
    assert limiter.limit_for("anonymous-caller") == 1
    assert limiter.consume_now("anonymous-caller").allowed is True
    assert limiter.consume_now("anonymous-caller").allowed is False


def test_invalid_policy_fails_closed(tmp_path: Path) -> None:
    path = tmp_path / "bad.json"
    path.write_text(
        '{"schema_version":99,"window_seconds":60,"default_limit":30,"keys":{}}',
        encoding="utf-8",
    )
    with pytest.raises(ValidationError):
        load_quota_policy(path)


def test_missing_configured_policy_path_raises() -> None:
    with pytest.raises(FileNotFoundError, match="not found"):
        load_quota_policy(REPO_ROOT / "config" / "does-not-exist.json")


def test_factory_with_policy_builds_memory_limiter_without_redis() -> None:
    policy = load_quota_policy(default_policy_path())
    assert policy is not None
    limiter = build_rate_limiter("99/hour", "", policy=policy)
    assert isinstance(limiter, InMemoryLimiter)
    assert limiter.limit == 30
    assert limiter.describe().backend == "memory"


def test_metrics_still_publish_process_scope_under_policy() -> None:
    body = TestClient(create_app(Settings())).get("/metrics").json()
    assert body["rate_limiter"] == {
        "backend": "memory",
        "limit": 30,
        "window_seconds": 60.0,
        "scope": "process",
    }


def test_quota_policy_document_rejects_zero_limits() -> None:
    with pytest.raises(ValidationError):
        QuotaPolicyDocument.model_validate(
            {
                "schema_version": 1,
                "window_seconds": 60,
                "default_limit": 30,
                "keys": {"x": 0},
            }
        )
