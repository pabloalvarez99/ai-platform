"""Audit export JSONL: hashed keys only; fixture key never appears in the body."""

import json

from fastapi.testclient import TestClient

from gateway.journal import AUDIT_EXPORT_SCHEMA_VERSION, JSONL_MEDIA_TYPE
from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}


def test_jsonl_export_never_contains_dev_local() -> None:
    client = TestClient(create_app(Settings()))
    client.get("/health")
    client.get("/v1/platform/status", headers=AUTH)
    client.get("/v1/rag/query", headers=AUTH)

    response = client.get(
        "/v1/platform/journal?format=jsonl&limit=50",
        headers=AUTH,
    )

    assert response.status_code == 200
    assert JSONL_MEDIA_TYPE in response.headers["content-type"]
    body = response.text
    assert "dev-local" not in body
    assert "X-API-Key" not in body

    lines = [line for line in body.splitlines() if line.strip()]
    assert lines
    meta = json.loads(lines[0])
    assert meta["type"] == "meta"
    assert meta["schema_version"] == AUDIT_EXPORT_SCHEMA_VERSION
    assert meta["returned"] == len(lines) - 1

    for line in lines[1:]:
        entry = json.loads(line)
        assert entry["type"] == "entry"
        assert entry["key_id"] != "dev-local"
        assert "dev-local" not in entry["key_id"]
        if entry["path"] != "/health":
            assert entry["key_id"].startswith("k_")


def test_jsonl_download_attachment_and_secret_key_redaction() -> None:
    secret = "super-secret-operator-key-never-export"
    client = TestClient(create_app(Settings(gateway_api_keys=secret)))
    client.get("/v1/platform/status", headers={"X-API-Key": secret})

    response = client.get(
        "/v1/platform/journal?format=jsonl&download=true",
        headers={"X-API-Key": secret},
    )

    assert response.status_code == 200
    assert response.headers["Content-Disposition"] == (
        'attachment; filename="gateway-audit.jsonl"'
    )
    assert secret not in response.text
    assert "dev-local" not in response.text


def test_default_journal_format_remains_json_page() -> None:
    client = TestClient(create_app(Settings()))
    client.get("/health")
    page = client.get("/v1/platform/journal", headers=AUTH).json()
    assert "entries" in page
    assert "capacity" in page


def test_openapi_documents_jsonl_export_on_journal() -> None:
    schema = TestClient(create_app(Settings())).get("/openapi.json").json()
    operation = schema["paths"]["/v1/platform/journal"]["get"]
    params = {p["name"]: p for p in operation["parameters"]}
    assert "format" in params
    assert "jsonl" in params["format"]["schema"]["pattern"]
    content = operation["responses"]["200"]["content"]
    assert JSONL_MEDIA_TYPE in content
    assert "audit" in operation["description"].lower() or "jsonl" in operation["description"]
