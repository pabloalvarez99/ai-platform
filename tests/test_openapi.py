"""The published contract has to cover every public route and every typed failure."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from gateway.errors import ERROR_CATALOG
from gateway.main import create_app
from gateway.settings import Settings

PUBLIC_PATHS = (
    "/",
    "/health",
    "/metrics",
    "/v1/platform/status",
    "/v1/platform/journal",
    "/v1/{service}",
    "/v1/{service}/{path}",
)
PROXY_FAILURES = (401, 404, 413, 415, 429, 502, 503)


@pytest.fixture(scope="module")
def schema() -> dict[str, Any]:
    document: dict[str, Any] = TestClient(create_app(Settings())).get("/openapi.json").json()
    return document


@pytest.mark.parametrize("path", PUBLIC_PATHS)
def test_every_public_route_is_documented(schema: dict[str, Any], path: str) -> None:
    assert path in schema["paths"]


@pytest.mark.parametrize("path", PUBLIC_PATHS)
def test_every_documented_operation_has_a_summary(schema: dict[str, Any], path: str) -> None:
    for operation in schema["paths"][path].values():
        assert operation.get("summary")
        assert operation.get("description")


@pytest.mark.parametrize("status_code", PROXY_FAILURES)
def test_proxy_documents_each_typed_failure_with_an_example(
    schema: dict[str, Any], status_code: int
) -> None:
    operation = schema["paths"]["/v1/{service}/{path}"]["post"]
    documented = operation["responses"][str(status_code)]
    example = documented["content"]["application/json"]["example"]

    assert example["error_type"] == ERROR_CATALOG[status_code].error_type
    assert example["error"] == ERROR_CATALOG[status_code].example_error
    assert documented["description"]


def test_every_operation_id_is_unique(schema: dict[str, Any]) -> None:
    operation_ids = [
        operation["operationId"]
        for operations in schema["paths"].values()
        for operation in operations.values()
    ]

    assert len(operation_ids) == len(set(operation_ids))


def test_rate_limited_response_documents_retry_after(schema: dict[str, Any]) -> None:
    operation = schema["paths"]["/v1/{service}/{path}"]["get"]

    assert "Retry-After" in operation["responses"]["429"]["headers"]


@pytest.mark.parametrize("path", ("/v1/platform/status", "/v1/platform/journal"))
def test_protected_operations_document_401_and_429(schema: dict[str, Any], path: str) -> None:
    responses = schema["paths"][path]["get"]["responses"]

    assert responses["401"]["content"]["application/json"]["example"]["error_type"] == (
        "unauthorized"
    )
    assert responses["429"]["content"]["application/json"]["example"]["error_type"] == (
        "rate_limited"
    )


@pytest.mark.parametrize("path", ("/health", "/metrics"))
def test_open_operations_do_not_advertise_an_auth_failure(
    schema: dict[str, Any], path: str
) -> None:
    responses = schema["paths"][path]["get"]["responses"]

    assert "401" not in responses


def test_documented_schemas_describe_the_journal_and_the_counters(
    schema: dict[str, Any],
) -> None:
    components = schema["components"]["schemas"]

    assert set(components["JournalEntryModel"]["properties"]) == {
        "request_id",
        "method",
        "path",
        "status",
        "key_id",
        "upstream",
        "latency_ms",
        "ts_offset",
    }
    assert {
        "auth_denied_total",
        "rate_limited_total",
        "upstream_unconfigured_total",
        "upstream_ok_total",
        "rate_limiter",
        "tracing",
    } <= set(components["MetricsSnapshot"]["properties"])
    assert "error_type" in components["GatewayErrorResponse"]["properties"]


def test_the_contract_states_the_free_path_scope(schema: dict[str, Any]) -> None:
    description = schema["info"]["description"]

    assert "P5 only" in description
    assert "unconfigured" in description
