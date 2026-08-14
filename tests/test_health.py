"""Health endpoint tests."""

from fastapi.testclient import TestClient

from gateway.main import app


def test_health_is_public_and_identifies_gateway() -> None:
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "gateway"}
