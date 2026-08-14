"""The documented error contract has to match what the gateway actually returns.

`ERROR_CATALOG` feeds the OpenAPI examples. These tests drive real requests through the app
and assert the pairing of status code to `error_type` still holds, so a future change cannot
quietly leave the published contract describing a shape nobody serves.
"""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from gateway.errors import ERROR_CATALOG
from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}
JSON_AUTH = {**AUTH, "Content-Type": "application/json"}


def assert_typed_error(response: httpx.Response, status_code: int) -> None:
    """Assert one response matches the catalog entry for its status code."""

    assert response.status_code == status_code
    body = response.json()
    assert body["error_type"] == ERROR_CATALOG[status_code].error_type
    assert body["error"]
    assert body["request_id"] == response.headers["X-Request-ID"]


def test_missing_key_is_the_catalogued_401() -> None:
    response = TestClient(create_app(Settings())).get("/v1/platform/status")

    assert_typed_error(response, 401)
    assert response.headers["WWW-Authenticate"] == "APIKey"


def test_unknown_prefix_is_the_catalogued_404() -> None:
    response = TestClient(create_app(Settings())).get("/v1/nowhere/at/all", headers=AUTH)

    assert_typed_error(response, 404)


def test_oversized_body_is_the_catalogued_413() -> None:
    client = TestClient(create_app(Settings(gateway_max_body_bytes=8)))

    response = client.post("/v1/rag/query", headers=JSON_AUTH, content=b'{"far":"too large"}')

    assert_typed_error(response, 413)


def test_non_json_write_is_the_catalogued_415() -> None:
    client = TestClient(create_app(Settings()))

    response = client.post(
        "/v1/rag/query",
        headers={**AUTH, "Content-Type": "text/plain"},
        content="not json",
    )

    assert_typed_error(response, 415)


def test_exhausted_window_is_the_catalogued_429_with_retry_after() -> None:
    client = TestClient(
        create_app(
            Settings(gateway_rate_limit="1/min", gateway_quota_policy_path=""),
            clock=lambda: 500.0,
        )
    )
    assert client.get("/v1/platform/status", headers=AUTH).status_code == 200

    response = client.get("/v1/platform/status", headers=AUTH)

    assert_typed_error(response, 429)
    assert int(response.headers["Retry-After"]) >= 1


@respx.mock
def test_unreachable_upstream_is_the_catalogued_502() -> None:
    respx.post("http://rag.local/v1/query").mock(side_effect=httpx.ConnectError("refused"))
    client = TestClient(create_app(Settings(production_rag_url="http://rag.local")))

    response = client.post("/v1/rag/query", headers=JSON_AUTH, json={"question": "hi"})

    assert_typed_error(response, 502)


def test_empty_upstream_is_the_catalogued_503() -> None:
    response = TestClient(create_app(Settings())).get("/v1/rag/query", headers=AUTH)

    assert_typed_error(response, 503)


@pytest.mark.parametrize("status_code", sorted(ERROR_CATALOG))
def test_every_catalogued_code_documents_a_type_and_an_example(status_code: int) -> None:
    contract = ERROR_CATALOG[status_code]

    assert contract.error_type
    assert contract.example_error
    assert contract.description
