"""Aggregated status API and console tests."""

import httpx
import pytest
import respx
from fastapi.testclient import TestClient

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
        "version": "0.1.0",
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
