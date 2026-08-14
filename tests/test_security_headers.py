"""Edge hygiene headers ride on every response the middleware returns."""

from fastapi.testclient import TestClient

from gateway.main import SECURITY_HEADERS, create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}


def test_open_and_protected_routes_carry_security_headers() -> None:
    client = TestClient(create_app(Settings()))

    open_response = client.get("/health")
    protected = client.get("/v1/platform/status", headers=AUTH)
    denied = client.get("/v1/platform/status")

    for response in (open_response, protected, denied):
        for name, value in SECURITY_HEADERS.items():
            assert response.headers[name] == value
        assert response.headers["X-Request-ID"]
