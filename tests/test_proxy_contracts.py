"""Proxy contracts against committed sibling response shapes.

CI never hits Vercel. Fixtures under ``tests/fixtures/siblings/`` were recorded from the
public P2/P3/P4 hosts and trimmed to stable fields. These tests prove the gateway rewrites
each prefix to the documented upstream path, preserves request ids, types empty-URL and
unreachable cases, and forwards recorded bodies when a URL is set.
"""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "siblings"
AUTH = {"X-API-Key": "dev-local"}
JSON_AUTH = {**AUTH, "Content-Type": "application/json"}


def load_fixture(name: str) -> dict | list:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def client_for(**overrides: object) -> TestClient:
    return TestClient(create_app(Settings(**overrides)))


@pytest.mark.parametrize(
    ("gateway_path", "service"),
    [
        ("/v1/rag/query", "rag"),
        ("/v1/research", "research"),
        ("/v1/tasks", "tasks"),
        ("/v1/code/ask", "code"),
        ("/v1/code/symbols", "code"),
    ],
)
def test_empty_url_is_typed_unconfigured_not_a_hang_or_empty_200(
    gateway_path: str, service: str
) -> None:
    response = client_for().post(
        gateway_path,
        headers=JSON_AUTH,
        json={"probe": True},
    )

    assert response.status_code == 503
    body = response.json()
    assert body["error_type"] == "upstream_unconfigured"
    assert body["request_id"] == response.headers["X-Request-ID"]
    assert service in body["error"]
    # Empty body or a bare 200 would look like success to a cloner.
    assert body.get("error")
    assert "services" not in body


@respx.mock
def test_research_prefix_returns_recorded_p2_done_shape() -> None:
    fixture = load_fixture("p2_research_done.json")
    route = respx.post("http://p2.local/v1/research").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research",
        headers={**JSON_AUTH, "X-Request-ID": "research-req-1"},
        json={"question": "what is free path?"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "research-req-1"
    body = response.json()
    assert body["status"] == "done"
    assert "report" in body
    assert isinstance(body["citations"], list)
    assert body["steps_used"] >= 1
    assert route.called
    upstream = route.calls.last.request
    assert upstream.headers["X-Request-ID"] == "research-req-1"
    assert "X-API-Key" not in upstream.headers
    assert json.loads(upstream.content) == {"question": "what is free path?"}


@respx.mock
def test_research_prefix_returns_recorded_p2_refused_shape() -> None:
    fixture = load_fixture("p2_research_refused.json")
    respx.post("http://p2.local/v1/research").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research",
        headers=JSON_AUTH,
        json={"question": "zzzz nonexistant topic xyzzy 99999"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "refused"
    assert body["citations"] == []
    assert "Refused" in body["report"] or "refused" in body["report"].lower()


@respx.mock
def test_tasks_prefix_returns_recorded_p3_done_shape() -> None:
    fixture = load_fixture("p3_tasks_done.json")
    route = respx.post("http://p3.local/v1/tasks").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(mao_url="http://p3.local").post(
        "/v1/tasks",
        headers={**JSON_AUTH, "X-Request-ID": "tasks-req-1"},
        json={"task": "summarize free path", "research": "fake", "seed": 1},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "tasks-req-1"
    body = response.json()
    assert body["trace_schema"] == 1
    assert body["status"] == "done"
    assert body["stop_reason"]
    assert body["result_author"]
    assert "orchestrator" in body["agents_involved"]
    assert isinstance(body["trace"], list) and body["trace"]
    assert route.calls.last.request.headers["X-Request-ID"] == "tasks-req-1"


@respx.mock
def test_code_ask_prefix_returns_recorded_p4_path_line_shape() -> None:
    fixture = load_fixture("p4_code_ask_mini_js.json")
    route = respx.post("http://p4.local/v1/code/ask").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(repomind_url="http://p4.local").post(
        "/v1/code/ask",
        headers={**JSON_AUTH, "X-Request-ID": "code-req-1"},
        json={"question": "where is foo defined?", "repo_id": "mini_js"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "code-req-1"
    body = response.json()
    assert "foo" in body["answer"]
    citation = body["citations"][0]
    assert citation["path"] == "src/foo.js"
    assert citation["start_line"] == 6
    assert citation["end_line"] == 8
    assert route.called


@respx.mock
def test_code_symbols_prefix_returns_recorded_p4_outline() -> None:
    fixture = load_fixture("p4_code_symbols_mini_js.json")
    route = respx.get("http://p4.local/v1/code/symbols", params={"repo_id": "mini_js"}).mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(repomind_url="http://p4.local").get(
        "/v1/code/symbols?repo_id=mini_js",
        headers={**AUTH, "X-Request-ID": "symbols-req-1"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "symbols-req-1"
    body = response.json()
    assert isinstance(body, list)
    assert any(item["qualname"] == "foo" and item["path"] == "src/foo.js" for item in body)
    assert route.called


def test_rag_prefix_stays_unconfigured_when_production_rag_url_empty() -> None:
    """P1 has no public host; the free path must never invent one."""

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/rag/query",
        headers=JSON_AUTH,
        json={"question": "offline?"},
    )

    assert response.status_code == 503
    assert response.json()["error_type"] == "upstream_unconfigured"
    assert "rag" in response.json()["error"]


@respx.mock
def test_sibling_5xx_body_is_forwarded_with_request_id() -> None:
    """Upstream application errors pass through; only transport failures become typed 502."""

    fixture = load_fixture("upstream_500_detail.json")
    respx.post("http://p2.local/v1/research").mock(
        return_value=httpx.Response(500, json=fixture)
    )

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research",
        headers={**JSON_AUTH, "X-Request-ID": "five-xx-1"},
        json={"question": "boom"},
    )

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "five-xx-1"
    assert response.json() == fixture


@respx.mock
def test_sibling_connect_failure_is_typed_502_with_request_id() -> None:
    respx.post("http://p3.local/v1/tasks").mock(side_effect=httpx.ConnectError("refused"))

    response = client_for(mao_url="http://p3.local").post(
        "/v1/tasks",
        headers={**JSON_AUTH, "X-Request-ID": "down-1"},
        json={"task": "smoke"},
    )

    assert response.status_code == 502
    body = response.json()
    assert body["error_type"] == "upstream_down"
    assert body["request_id"] == "down-1"
    assert response.headers["X-Request-ID"] == "down-1"


@respx.mock
def test_sibling_timeout_is_typed_502() -> None:
    respx.get("http://p4.local/v1/code/symbols").mock(side_effect=httpx.ReadTimeout("slow"))

    response = client_for(repomind_url="http://p4.local").get(
        "/v1/code/symbols", headers=AUTH
    )

    assert response.status_code == 502
    assert response.json()["error_type"] == "upstream_down"
    assert response.json()["request_id"] == response.headers["X-Request-ID"]


@respx.mock
def test_research_compare_prefix_returns_recorded_p2_compare_shape() -> None:
    fixture = load_fixture("p2_research_compare.json")
    route = respx.post("http://p2.local/v1/research/compare").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(agentic_rag_url="http://p2.local").post(
        "/v1/research/compare",
        headers={**JSON_AUTH, "X-Request-ID": "compare-req-1"},
        json={"left": {"status": "done"}, "right": {"status": "refused"}},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "compare-req-1"
    body = response.json()
    assert body["compare_mode"] == "payload"
    assert body["identical"] is False
    assert isinstance(body["field_diffs"], list) and body["field_diffs"]
    assert route.called
    assert "X-API-Key" not in route.calls.last.request.headers


@respx.mock
def test_tasks_replay_prefix_returns_recorded_p3_replay_shape() -> None:
    fixture = load_fixture("p3_tasks_replay.json")
    route = respx.post("http://p3.local/v1/tasks/replay").mock(
        return_value=httpx.Response(200, json=fixture)
    )

    response = client_for(mao_url="http://p3.local").post(
        "/v1/tasks/replay",
        headers={**JSON_AUTH, "X-Request-ID": "replay-req-1"},
        json={"trace": fixture["trace"], "seed": 1},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "replay-req-1"
    body = response.json()
    assert body["trace_schema"] == 1
    assert body["replay"] is True
    assert body["source"] == "file"
    assert body["status"] == "done"
    assert isinstance(body["trace"], list) and body["trace"]
    assert route.called


@respx.mock
def test_code_refs_prefix_returns_recorded_p4_refs_shape() -> None:
    fixture = load_fixture("p4_code_refs_mini_js.json")
    route = respx.get(
        "http://p4.local/v1/code/refs",
        params={"repo_id": "mini_js", "symbol": "foo"},
    ).mock(return_value=httpx.Response(200, json=fixture))

    response = client_for(repomind_url="http://p4.local").get(
        "/v1/code/refs?repo_id=mini_js&symbol=foo",
        headers={**AUTH, "X-Request-ID": "refs-req-1"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "refs-req-1"
    body = response.json()
    assert body["repo_id"] == "mini_js"
    assert body["symbol"] == "foo"
    assert any(ref["kind"] == "definition" and ref["path"] == "src/foo.js" for ref in body["refs"])
    assert route.called


@respx.mock
def test_code_history_prefix_returns_recorded_p4_history_shape() -> None:
    fixture = load_fixture("p4_code_history_mini_js.json")
    route = respx.get(
        "http://p4.local/v1/code/history",
        params={"repo_id": "mini_js", "path": "src/foo.js"},
    ).mock(return_value=httpx.Response(200, json=fixture))

    response = client_for(repomind_url="http://p4.local").get(
        "/v1/code/history?repo_id=mini_js&path=src/foo.js",
        headers={**AUTH, "X-Request-ID": "history-req-1"},
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "history-req-1"
    body = response.json()
    assert body["git"] is False
    assert body["source"] == "content_addressed_index"
    assert len(body["snapshots"]) >= 2
    assert route.called


def test_committed_fixtures_cover_each_proxyable_sibling() -> None:
    expected = {
        "p2_research_done.json",
        "p2_research_refused.json",
        "p2_research_compare.json",
        "p3_tasks_done.json",
        "p3_tasks_replay.json",
        "p4_code_ask_mini_js.json",
        "p4_code_symbols_mini_js.json",
        "p4_code_refs_mini_js.json",
        "p4_code_history_mini_js.json",
        "upstream_500_detail.json",
    }
    present = {path.name for path in FIXTURES.glob("*.json")}
    assert expected <= present
