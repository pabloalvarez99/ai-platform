"""Authentication policy tests."""

import httpx
import respx
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings


def test_missing_api_key_is_typed_401() -> None:
    response = TestClient(create_app(Settings())).get("/v1/rag/query")

    assert response.status_code == 401
    assert response.json()["error_type"] == "unauthorized"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert response.headers["WWW-Authenticate"] == "APIKey"


def test_wrong_api_key_is_typed_401() -> None:
    response = TestClient(create_app(Settings())).get(
        "/v1/rag/query", headers={"X-API-Key": "wrong"}
    )

    assert response.status_code == 401
    assert response.json()["error_type"] == "unauthorized"


def test_non_ascii_api_key_is_typed_401() -> None:
    client = TestClient(create_app(Settings()), raise_server_exceptions=False)

    response = client.get("/v1/rag/query", headers={"X-API-Key": "clavé".encode()})

    assert response.status_code == 401
    assert response.json()["error_type"] == "unauthorized"


def test_non_ascii_configured_key_does_not_break_the_others() -> None:
    client = TestClient(
        create_app(Settings(gateway_api_keys="clavé,plain")), raise_server_exceptions=False
    )

    for key in ("clavé", "plain"):
        response = client.get("/v1/rag/query", headers={"X-API-Key": key.encode()})
        assert response.json()["error_type"] == "upstream_unconfigured"


@respx.mock
def test_documented_demo_key_reaches_protected_route() -> None:
    respx.get("http://rag.local/v1/query").mock(
        return_value=httpx.Response(200, json={"status": "proxied"})
    )
    app = create_app(Settings(production_rag_url="http://rag.local"))

    response = TestClient(app).get("/v1/rag/query", headers={"X-API-Key": "dev-local"})

    assert response.status_code == 200
    assert response.json() == {"status": "proxied"}


def test_health_remains_open() -> None:
    response = TestClient(create_app(Settings())).get("/health")

    assert response.status_code == 200
