"""Chaos: sibling 429/502/timeout → correct edge behaviour, request_id preserved.

Application-level upstream statuses (429, 502 body) are forwarded with the gateway
``X-Request-ID``. Transport failures (connect/timeout) become typed
``502 upstream_down`` with ``request_id`` in the envelope. CI stays offline (respx).
"""

from __future__ import annotations

import httpx
import respx
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}
JSON_AUTH = {**AUTH, "Content-Type": "application/json"}


def client_for(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(**overrides)))


@respx.mock
def test_sibling_429_is_forwarded_with_request_id() -> None:
    respx.post("http://p2.local/v1/research").mock(
        return_value=httpx.Response(
            429,
            json={"error": "research rate limit", "error_type": "rate_limited"},
            headers={"Retry-After": "12"},
        )
    )

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research",
        headers={**JSON_AUTH, "X-Request-ID": "chaos-429"},
        json={"question": "busy"},
    )

    assert response.status_code == 429
    assert response.headers["X-Request-ID"] == "chaos-429"
    assert response.json()["error_type"] == "rate_limited"
    # Gateway credentials never leave the edge even under pressure.
    assert "X-API-Key" not in respx.calls.last.request.headers


@respx.mock
def test_sibling_application_502_body_is_forwarded_with_request_id() -> None:
    upstream_body = {"error": "specialist down", "error_type": "backend_unavailable"}
    respx.post("http://p3.local/v1/tasks").mock(
        return_value=httpx.Response(502, json=upstream_body)
    )

    response = client_for(mao_url="http://p3.local").post(
        "/v1/tasks",
        headers={**JSON_AUTH, "X-Request-ID": "chaos-502-app"},
        json={"task": "smoke"},
    )

    assert response.status_code == 502
    assert response.headers["X-Request-ID"] == "chaos-502-app"
    assert response.json() == upstream_body


@respx.mock
def test_sibling_connect_error_is_typed_upstream_down_with_request_id() -> None:
    respx.post("http://p2.local/v1/research").mock(side_effect=httpx.ConnectError("refused"))

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research",
        headers={**JSON_AUTH, "X-Request-ID": "chaos-connect"},
        json={"question": "down"},
    )

    assert response.status_code == 502
    body = response.json()
    assert body["error_type"] == "upstream_down"
    assert body["request_id"] == "chaos-connect"
    assert response.headers["X-Request-ID"] == "chaos-connect"


@respx.mock
def test_sibling_timeout_is_typed_upstream_down_with_request_id() -> None:
    respx.get("http://p4.local/v1/code/symbols").mock(side_effect=httpx.ReadTimeout("slow"))

    response = client_for(repomind_url="http://p4.local").get(
        "/v1/code/symbols",
        headers={**AUTH, "X-Request-ID": "chaos-timeout"},
    )

    assert response.status_code == 502
    body = response.json()
    assert body["error_type"] == "upstream_down"
    assert body["request_id"] == "chaos-timeout"
    assert response.headers["X-Request-ID"] == "chaos-timeout"


@respx.mock
def test_sibling_write_timeout_preserves_request_id_on_typed_502() -> None:
    respx.post("http://p4.local/v1/code/ask").mock(side_effect=httpx.WriteTimeout("stall"))

    response = client_for(repomind_url="http://p4.local").post(
        "/v1/code/ask",
        headers={**JSON_AUTH, "X-Request-ID": "chaos-write-timeout"},
        json={"question": "where is foo?", "repo_id": "mini_js"},
    )

    assert response.status_code == 502
    assert response.json()["error_type"] == "upstream_down"
    assert response.json()["request_id"] == "chaos-write-timeout"


@respx.mock
def test_empty_url_still_unconfigured_under_chaos_headers() -> None:
    """Chaos must not invent an upstream when the env is empty."""

    response = client_for().post(
        "/v1/research",
        headers={**JSON_AUTH, "X-Request-ID": "chaos-empty"},
        json={"question": "offline"},
    )

    assert response.status_code == 503
    assert response.json()["error_type"] == "upstream_unconfigured"
    assert response.json()["request_id"] == "chaos-empty"
