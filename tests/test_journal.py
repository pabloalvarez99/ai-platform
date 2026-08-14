"""Request journal tests: bounded, key-free, and honest about what it dropped."""

import json

from fastapi.testclient import TestClient

from gateway import __version__
from gateway.journal import ANONYMOUS_KEY_ID, RequestJournal
from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}


def test_journal_records_the_requests_the_gateway_served() -> None:
    client = TestClient(create_app(Settings()))
    client.get("/health")
    client.get("/v1/rag/query", headers=AUTH)

    page = client.get("/v1/platform/journal", headers=AUTH).json()

    assert page["version"] == __version__
    assert page["returned"] == len(page["entries"])
    paths = [entry["path"] for entry in page["entries"]]
    # Newest first, and the read itself is absent: entries are recorded after the
    # response is produced, so a journal request never appears in its own answer.
    assert paths == ["/v1/rag/query", "/health"]
    proxied = next(entry for entry in page["entries"] if entry["path"] == "/v1/rag/query")
    assert proxied["status"] == 503
    assert proxied["upstream"] == "rag"
    assert proxied["latency_ms"] >= 0
    assert proxied["ts_offset"] >= 0


def test_journal_never_stores_the_supplied_api_key() -> None:
    secret_key = "fixture-key-that-must-not-appear"
    client = TestClient(create_app(Settings(gateway_api_keys=secret_key)))
    client.get("/health")
    client.get("/v1/platform/status", headers={"X-API-Key": secret_key})

    response = client.get("/v1/platform/journal", headers={"X-API-Key": secret_key})

    assert secret_key not in response.text
    key_ids = {entry["key_id"] for entry in response.json()["entries"]}
    assert ANONYMOUS_KEY_ID in key_ids
    assert any(key_id.startswith("k_") for key_id in key_ids)


def test_journal_never_contains_the_published_fixture_key() -> None:
    """dev-local is printed in the README; the journal still stores only key_id digests."""

    client = TestClient(create_app(Settings()))
    client.get("/health")
    client.get("/v1/platform/status", headers=AUTH)
    client.get("/v1/rag/query", headers=AUTH)

    response = client.get("/v1/platform/journal", headers=AUTH)
    payload = response.text

    assert response.status_code == 200
    assert "dev-local" not in payload
    assert "X-API-Key" not in payload
    for entry in response.json()["entries"]:
        assert entry["key_id"] != "dev-local"
        assert "dev-local" not in entry["key_id"]
        if entry["path"] != "/health":
            assert entry["key_id"].startswith("k_")


def test_key_id_is_stable_within_a_process_and_not_across_them() -> None:
    first = RequestJournal(4)
    second = RequestJournal(4)

    assert first.key_id("dev-local") == first.key_id("dev-local")
    assert first.key_id("dev-local") != first.key_id("other-key")
    assert first.key_id("dev-local") != second.key_id("dev-local")
    assert first.key_id(None) == ANONYMOUS_KEY_ID


def test_ring_buffer_caps_entries_and_reports_what_it_dropped() -> None:
    client = TestClient(create_app(Settings(gateway_journal_capacity=3)))
    for _ in range(5):
        client.get("/health")

    page = client.get("/v1/platform/journal", headers=AUTH).json()

    assert page["capacity"] == 3
    assert len(page["entries"]) == 3
    assert page["recorded_total"] == 5
    assert page["dropped_total"] == 2


def test_limit_query_parameter_narrows_the_window() -> None:
    client = TestClient(create_app(Settings()))
    for _ in range(4):
        client.get("/health")

    page = client.get("/v1/platform/journal?limit=2", headers=AUTH).json()

    assert page["returned"] == 2
    assert len(page["entries"]) == 2


def test_journal_requires_a_key_and_download_returns_an_attachment() -> None:
    client = TestClient(create_app(Settings()))

    denied = client.get("/v1/platform/journal")
    assert denied.status_code == 401
    assert denied.json()["error_type"] == "unauthorized"

    download = client.get("/v1/platform/journal?download=true", headers=AUTH)
    assert download.status_code == 200
    assert download.headers["Content-Disposition"] == (
        'attachment; filename="gateway-journal.json"'
    )
    assert json.loads(download.text)["capacity"] == 200
