"""Operational counters exposed by GET /metrics."""

from fastapi.testclient import TestClient

from gateway import __version__
from gateway.main import create_app
from gateway.settings import Settings


def client_for(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(**overrides)))


def test_metrics_is_public_like_health() -> None:
    response = client_for().get("/metrics")

    assert response.status_code == 200
    body = response.json()
    assert body["service"] == "gateway"
    assert body["version"] == __version__
    assert body["uptime_seconds"] >= 0
    assert body["http_requests_total"] == 0


def test_metrics_counts_requests_by_status_class() -> None:
    client = client_for()

    client.get("/health")
    client.get("/v1/platform/status", headers={"X-API-Key": "dev-local"})

    body = client.get("/metrics").json()
    assert body["http_requests_total"] == 2
    assert body["http_requests_by_status_class"]["2xx"] == 2


def test_metrics_counts_unauthorized_and_rate_limited_separately() -> None:
    client = client_for(gateway_rate_limit="1/min")

    client.get("/v1/platform/status")
    client.get("/v1/platform/status", headers={"X-API-Key": "dev-local"})
    client.get("/v1/platform/status", headers={"X-API-Key": "dev-local"})

    body = client.get("/metrics").json()
    assert body["unauthorized_total"] == 1
    assert body["rate_limited_total"] == 1
    assert body["http_requests_by_status_class"] == {"2xx": 1, "4xx": 2}
