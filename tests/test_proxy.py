"""Prefix proxy behavior without live upstream services."""

import asyncio
import json
import re

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings


def client_for(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(**overrides)))


def test_unconfigured_upstream_is_typed_503() -> None:
    response = client_for().post(
        "/v1/rag/query",
        headers={"X-API-Key": "dev-local"},
        json={"question": "offline?"},
    )

    assert response.status_code == 503
    assert response.json()["error_type"] == "upstream_unconfigured"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]
    assert re.fullmatch(r"[0-9a-f-]{36}", response.json()["request_id"])


@respx.mock
def test_rag_prefix_rewrites_path_and_propagates_request_id() -> None:
    route = respx.post("http://rag.local/v1/query", params={"top_k": "3"}).mock(
        return_value=httpx.Response(200, json={"answer": "grounded"})
    )

    response = client_for(production_rag_url="http://rag.local").post(
        "/v1/rag/query?top_k=3",
        headers={"X-Request-ID": "req-from-client", "X-API-Key": "dev-local"},
        json={"question": "How?"},
    )

    assert response.status_code == 200
    assert response.json() == {"answer": "grounded"}
    assert response.headers["X-Request-ID"] == "req-from-client"
    assert route.called
    upstream_request = route.calls.last.request
    assert upstream_request.headers["X-Request-ID"] == "req-from-client"
    assert "X-API-Key" not in upstream_request.headers
    assert json.loads(upstream_request.content) == {"question": "How?"}


@respx.mock
def test_down_upstream_is_typed_502() -> None:
    respx.get("http://research.local/v1/research").mock(side_effect=httpx.ConnectError("offline"))

    response = client_for(agentic_rag_url="http://research.local").get(
        "/v1/research", headers={"X-API-Key": "dev-local"}
    )

    assert response.status_code == 502
    assert response.json()["error_type"] == "upstream_down"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


def test_unknown_prefix_is_typed_404() -> None:
    response = client_for().get("/v1/unknown/path", headers={"X-API-Key": "dev-local"})

    assert response.status_code == 404
    assert response.json()["error_type"] == "route_not_found"


@pytest.mark.parametrize(
    ("setting", "gateway_path", "upstream_path"),
    [
        ("production_rag_url", "/v1/rag/query", "/v1/query"),
        ("agentic_rag_url", "/v1/research", "/v1/research"),
        ("mao_url", "/v1/tasks", "/v1/tasks"),
        ("repomind_url", "/v1/code/ask", "/v1/code/ask"),
    ],
)
@respx.mock
def test_every_documented_prefix_rewrites_to_its_upstream_contract(
    setting: str, gateway_path: str, upstream_path: str
) -> None:
    upstream_url = f"http://service.local{upstream_path}"
    route = respx.post(upstream_url).mock(return_value=httpx.Response(200, json={"ok": True}))
    app = create_app(Settings(**{setting: "http://service.local"}))

    response = TestClient(app).post(
        gateway_path, headers={"X-API-Key": "dev-local"}, json={"probe": True}
    )

    assert response.status_code == 200
    assert route.call_count == 1


@pytest.mark.parametrize(
    "path",
    [
        "%2e%2e/%2e%2e/admin",
        "..%2f..%2fadmin",
        "ask/%2e%2e/%2e%2e/%2e%2e/admin",
        "%2e/ask",
        "%5c..%5c..%5cadmin",
    ],
)
@respx.mock
def test_dot_segments_never_reach_the_upstream(path: str) -> None:
    route = respx.route(host="code.local").mock(return_value=httpx.Response(200, json={}))

    response = client_for(repomind_url="http://code.local").get(
        f"/v1/code/{path}", headers={"X-API-Key": "dev-local"}
    )

    assert not route.called
    assert response.status_code == 404
    assert response.json()["error_type"] == "route_not_found"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.parametrize(
    ("sent", "forwarded"),
    [
        ("a%3Fadmin=1", b"/v1/code/a%3Fadmin=1?top_k=3"),
        ("a%23b", b"/v1/code/a%23b?top_k=3"),
        ("%252e%252e/admin", b"/v1/code/%252e%252e/admin?top_k=3"),
        ("a%20b", b"/v1/code/a%20b?top_k=3"),
        ("a..b/v1.2/...", b"/v1/code/a..b/v1.2/...?top_k=3"),
        ("caf%C3%A9:run", b"/v1/code/caf%C3%A9:run?top_k=3"),
    ],
)
@respx.mock
def test_path_characters_stay_in_the_path(sent: str, forwarded: bytes) -> None:
    route = respx.route(host="code.local").mock(return_value=httpx.Response(200, json={}))

    # TestClient decodes the path twice; ASGITransport decodes it once, like a real server.
    async def send() -> httpx.Response:
        app = create_app(Settings(repomind_url="http://code.local"))
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://edge") as client:
            return await client.get(f"/v1/code/{sent}?top_k=3", headers={"X-API-Key": "dev-local"})

    response = asyncio.run(send())

    assert response.status_code == 200
    assert route.calls.last.request.url.raw_path == forwarded
