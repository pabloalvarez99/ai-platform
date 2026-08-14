"""Body-limit, content-type, and redaction tests."""

import logging

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings


def test_oversized_body_is_typed_413_before_upstream_lookup() -> None:
    app = create_app(Settings(gateway_max_body_bytes=8))

    response = TestClient(app).post(
        "/v1/rag/query",
        headers={"X-API-Key": "dev-local", "Content-Type": "application/json"},
        content=b'{"too":"large"}',
    )

    assert response.status_code == 413
    assert response.json()["error_type"] == "payload_too_large"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_non_json_write_is_typed_415() -> None:
    response = TestClient(create_app(Settings())).post(
        "/v1/rag/query",
        headers={"X-API-Key": "dev-local", "Content-Type": "text/plain"},
        content="not json",
    )

    assert response.status_code == 415
    assert response.json()["error_type"] == "unsupported_media_type"


def test_logs_mask_credentials_tokens_and_prompts(caplog: pytest.LogCaptureFixture) -> None:
    secret_key = "local-fixture-that-must-not-appear"
    settings = Settings(gateway_api_keys=secret_key)
    logger_name = "gateway.request"

    with caplog.at_level(logging.INFO, logger=logger_name):
        response = TestClient(create_app(settings)).get(
            "/v1/rag/query?access_token=query-secret&question=private-prompt",
            headers={
                "X-API-Key": secret_key,
                "Authorization": "Bearer authorization-secret",
            },
        )

    assert response.status_code == 503
    serialized_records = repr([record.__dict__ for record in caplog.records])
    assert secret_key not in serialized_records
    assert "query-secret" not in serialized_records
    assert "private-prompt" not in serialized_records
    assert "authorization-secret" not in serialized_records
    assert "[REDACTED]" in serialized_records
    assert "[OMITTED]" in serialized_records
