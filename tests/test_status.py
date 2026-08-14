"""Aggregated status API and console tests."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

from gateway import __version__
from gateway.main import create_app
from gateway.settings import Settings

AUTH = {"X-API-Key": "dev-local"}


def test_status_marks_all_optional_services_unconfigured(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail_if_client_is_built(*args: object, **kwargs: object) -> None:
        del args, kwargs
        raise AssertionError("Unconfigured status must not build an HTTP client.")

    monkeypatch.setattr("gateway.status.httpx.AsyncClient", fail_if_client_is_built)
    response = TestClient(create_app(Settings())).get("/v1/platform/status", headers=AUTH)

    assert response.status_code == 200
    assert response.json() == {
        "version": __version__,
        "services": {
            "rag": "unconfigured",
            "research": "unconfigured",
            "mao": "unconfigured",
            "repomind": "unconfigured",
            "gateway": "up",
        },
    }


@respx.mock
def test_status_distinguishes_up_and_down_services() -> None:
    respx.get("http://rag.local/health").mock(return_value=httpx.Response(200))
    respx.get("http://research.local/health").mock(return_value=httpx.Response(503))
    app = create_app(
        Settings(
            production_rag_url="http://rag.local",
            agentic_rag_url="http://research.local",
        )
    )

    response = TestClient(app).get(
        "/v1/platform/status",
        headers={**AUTH, "X-Request-ID": "status-check"},
    )

    assert response.status_code == 200
    assert response.json()["services"]["rag"] == "up"
    assert response.json()["services"]["research"] == "down"
    assert response.headers["X-Request-ID"] == "status-check"
    assert respx.calls[0].request.headers["X-Request-ID"] == "status-check"


@respx.mock
def test_connection_failure_is_down() -> None:
    respx.get("http://mao.local/health").mock(side_effect=httpx.ConnectError("offline"))
    app = create_app(Settings(mao_url="http://mao.local"))

    response = TestClient(app).get("/v1/platform/status", headers=AUTH)

    assert response.status_code == 200
    assert response.json()["services"]["mao"] == "down"


def test_console_is_open_accessible_and_shows_request_id() -> None:
    response = TestClient(create_app(Settings())).get(
        "/", headers={"X-Request-ID": "console-request"}
    )

    assert response.status_code == 200
    assert 'id="service-status-heading"' in response.text
    assert '<caption class="sr-only">' in response.text
    assert "unconfigured" in response.text
    assert "console-request" in response.text
    assert "https://" not in response.text


def test_console_presents_unconfigured_as_a_state_not_a_failure() -> None:
    response = TestClient(create_app(Settings())).get("/")

    assert response.status_code == 200
    # The summary names the count and says outright that nothing is failing.
    assert "<strong>4 of 4</strong>" in response.text
    assert "nothing here is failing" in response.text
    # Never claim this deployment hosts the four portfolio systems.
    assert "does not host the four portfolio systems" in response.text
    assert "four systems hosted" not in response.text.lower()
    # Each unconfigured row names the variable that would opt it in.
    for variable in ("PRODUCTION_RAG_URL", "AGENTIC_RAG_URL", "MAO_URL", "REPOMIND_URL"):
        assert variable in response.text
    assert "No URL set. Nothing was probed." in response.text
    # The gateway row is the process answering, not a probe result.
    assert "Serving this page. Not probed over the network." in response.text
    # And the legend explains which state actually means something is wrong.
    assert "is a configuration state, not an incident" in response.text
    assert "is the state that means something is wrong" in response.text


@respx.mock
def test_console_summary_reflects_a_configured_upstream() -> None:
    respx.get("http://rag.local/health").mock(return_value=httpx.Response(200))
    app = create_app(Settings(production_rag_url="http://rag.local"))

    response = TestClient(app).get("/")

    assert "<strong>3 of 4</strong>" in response.text
    assert "Answered its health probe within the gateway timeout." in response.text
