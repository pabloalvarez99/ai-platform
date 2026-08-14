"""Operational counters exposed by GET /metrics."""

import httpx
import respx
from fastapi.testclient import TestClient

from gateway import __version__
from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}
JSON_AUTH = {**AUTH, "Content-Type": "application/json"}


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
    assert body["tracing"] == "none"
    assert body["rate_limiter"]["backend"] == "memory"
    assert body["rate_limiter"]["scope"] == "process"


def test_metrics_counts_requests_by_status_class() -> None:
    client = client_for()

    client.get("/health")
    client.get("/v1/platform/status", headers=AUTH)

    body = client.get("/metrics").json()
    assert body["http_requests_total"] == 2
    assert body["http_requests_by_status_class"]["2xx"] == 2


def test_metrics_counts_auth_denied_and_rate_limited_separately() -> None:
    client = client_for(gateway_rate_limit="1/min", gateway_quota_policy_path="")

    client.get("/v1/platform/status")
    client.get("/v1/platform/status", headers=AUTH)
    client.get("/v1/platform/status", headers=AUTH)

    body = client.get("/metrics").json()
    assert body["auth_denied_total"] == 1
    assert body["rate_limited_total"] == 1
    assert body["http_requests_by_status_class"] == {"2xx": 1, "4xx": 2}


def test_unconfigured_upstreams_are_counted_apart_from_other_failures() -> None:
    client = client_for()

    client.get("/v1/rag/query", headers=AUTH)
    client.get("/v1/tasks", headers=AUTH)
    client.get("/v1/nowhere", headers=AUTH)

    body = client.get("/metrics").json()
    # A 404 is a client mistake, not an unconfigured upstream, and must not inflate the count.
    assert body["upstream_unconfigured_total"] == 2
    assert body["upstream_ok_total"] == 0
    assert body["upstream_down_total"] == 0


@respx.mock
def test_a_reached_upstream_counts_as_ok_even_when_it_refuses_the_request() -> None:
    respx.post("http://rag.local/v1/query").mock(return_value=httpx.Response(422, json={}))
    client = client_for(production_rag_url="http://rag.local")

    client.post("/v1/rag/query", headers=JSON_AUTH, json={"question": "hi"})

    body = client.get("/metrics").json()
    assert body["upstream_ok_total"] == 1
    assert body["upstream_down_total"] == 0
    assert body["upstream_unconfigured_total"] == 0


@respx.mock
def test_an_unreachable_upstream_counts_as_down() -> None:
    respx.post("http://rag.local/v1/query").mock(side_effect=httpx.ConnectError("refused"))
    client = client_for(production_rag_url="http://rag.local")

    client.post("/v1/rag/query", headers=JSON_AUTH, json={"question": "hi"})

    body = client.get("/metrics").json()
    assert body["upstream_down_total"] == 1
    assert body["upstream_ok_total"] == 0
