"""Opt-in end-to-end checks against locally running P1-P4 services.

Every test in this module is marked ``e2e`` and is deselected by the default pytest
configuration. CI never runs it, and it never becomes a required gate. To run it, start the
four upstream services and the gateway as described in ``scripts/e2e_local.ps1`` (or ``.sh``),
then set ``RUN_PORTFOLIO_E2E=1`` together with the four upstream URLs:

    RUN_PORTFOLIO_E2E=1 pytest -m e2e

Nothing here is mocked: requests cross real sockets to processes the operator started. That is
exactly why it is opt-in — the gateway repository does not own, deploy, or operate P1-P4.
"""

import os
import socket
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings

UPSTREAM_ENVIRONMENT_VARIABLES = (
    "PRODUCTION_RAG_URL",
    "AGENTIC_RAG_URL",
    "MAO_URL",
    "REPOMIND_URL",
)
GATEWAY_URL = os.environ.get("GATEWAY_URL", "http://127.0.0.1:8080").rstrip("/")
API_KEY = os.environ.get("GATEWAY_API_KEYS", "dev-local").split(",")[0].strip()
E2E_TIMEOUT_SECONDS = float(os.environ.get("PORTFOLIO_E2E_TIMEOUT_SECONDS", "30"))
# Statuses the gateway returns on its own, without ever contacting an upstream.
GATEWAY_ORIGINATED_STATUSES = frozenset({401, 404, 413, 415, 429, 502, 503})

# One tiny free-path payload per prefix, taken from each upstream's own README example.
PREFIX_PAYLOADS: dict[str, dict[str, object]] = {
    "/v1/rag/query": {"question": "Why does hybrid search use reciprocal rank fusion?"},
    "/v1/research": {"question": "Why use reciprocal rank fusion?", "retriever": "fake"},
    "/v1/tasks": {"task": "Audit retrieval risk", "budget": {"max_handoffs": 2}},
    "/v1/code/ask": {"question": "Where is create_app defined?", "repo_id": "mini"},
}

_missing_urls = [name for name in UPSTREAM_ENVIRONMENT_VARIABLES if not os.environ.get(name, "")]
pytestmark = [
    pytest.mark.e2e,
    pytest.mark.skipif(
        os.environ.get("RUN_PORTFOLIO_E2E") != "1",
        reason="live portfolio E2E is opt-in; set RUN_PORTFOLIO_E2E=1",
    ),
    pytest.mark.skipif(
        bool(_missing_urls),
        reason=f"live portfolio E2E needs upstream URLs: {', '.join(_missing_urls)}",
    ),
]


@pytest.fixture(scope="module")
def client() -> Iterator[httpx.Client]:
    """Talk to the gateway process the operator started, over real HTTP."""

    with httpx.Client(base_url=GATEWAY_URL, timeout=E2E_TIMEOUT_SECONDS) as http_client:
        yield http_client


@contextmanager
def _closed_local_port() -> Iterator[int]:
    """Hold a bound-but-not-listening loopback port so connections are refused, not hung.

    The socket stays bound for the whole ``with`` block on purpose. Releasing it before the
    assertion would let any other process on the machine grab the same ephemeral port and answer
    the gateway's probe, which would turn the expected 502 into a flaky pass or failure.
    """

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        yield int(probe.getsockname()[1])


def test_gateway_health_is_open(client: httpx.Client) -> None:
    """The liveness route stays reachable without a key against a live process."""

    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "gateway"}
    assert response.headers["X-Request-ID"]


def test_status_requires_an_api_key(client: httpx.Client) -> None:
    """Authentication is enforced by the running process, not only by unit tests."""

    response = client.get("/v1/platform/status")

    assert response.status_code == 401
    body = response.json()
    assert body["error_type"] == "unauthorized"
    assert body["request_id"]


def test_status_reports_the_four_services_as_configured(client: httpx.Client) -> None:
    """With all four URLs set, no service may report ``unconfigured``."""

    response = client.get("/v1/platform/status", headers={"X-API-Key": API_KEY})

    assert response.status_code == 200
    services = response.json()["services"]
    assert services["gateway"] == "up"
    unconfigured = sorted(name for name, state in services.items() if state == "unconfigured")
    assert not unconfigured, f"upstream URLs are set but the gateway sees: {unconfigured}"


@pytest.mark.parametrize("route", sorted(PREFIX_PAYLOADS))
def test_each_prefix_reaches_its_upstream(client: httpx.Client, route: str) -> None:
    """One POST per prefix proves the documented rewrite lands on a real service.

    The assertion is deliberately about routing, not answer quality: a rejected schema still
    proves the request crossed the gateway and was handled by the upstream. This repository
    does not claim to verify P1-P4 output.

    Every rejected status is one the gateway itself can produce before forwarding — 401
    (auth), 404 (unknown prefix), 413 (body too large), 415 (unsupported media type), 429
    (rate limit), 502/503 (upstream dead or unset). Seeing any of them means the request never
    reached the upstream, so it proves nothing about the rewrite.
    """

    response = client.post(route, json=PREFIX_PAYLOADS[route], headers={"X-API-Key": API_KEY})

    assert response.status_code not in GATEWAY_ORIGINATED_STATUSES, response.text
    assert response.headers["X-Request-ID"]


def test_closed_upstream_port_returns_a_typed_502() -> None:
    """A configured but dead upstream degrades into the documented error envelope."""

    with _closed_local_port() as port:
        settings = Settings(
            production_rag_url=f"http://127.0.0.1:{port}",
            gateway_api_keys=API_KEY,
        )
        with TestClient(create_app(settings)) as local_client:
            response = local_client.post(
                "/v1/rag/query",
                json=PREFIX_PAYLOADS["/v1/rag/query"],
                headers={"X-API-Key": API_KEY},
            )

        assert response.status_code == 502
        body = response.json()
        assert body["error_type"] == "upstream_down"
        assert body["request_id"]
