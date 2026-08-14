"""Tracing is a seam, and the default has to stay free and silent."""

import pytest
from fastapi.testclient import TestClient

from gateway.main import create_app
from gateway.settings import Settings
from gateway.tracing import NullTracer, Tracer, build_tracer


class RecordingSpan:
    """Span that keeps the attributes the middleware set on it."""

    def __init__(self) -> None:
        self.attributes: dict[str, object] = {}

    def set_attribute(self, key: str, value: str | int | float | bool) -> None:
        self.attributes[key] = value


class RecordingTracer:
    """Tracer that satisfies the protocol and remembers every span it opened."""

    def __init__(self) -> None:
        self.spans: list[tuple[str, dict[str, object], RecordingSpan]] = []

    def start_span(self, name: str, attributes: object) -> "RecordingTracer":
        assert isinstance(attributes, dict)
        self._pending = (name, dict(attributes), RecordingSpan())
        return self

    def __enter__(self) -> RecordingSpan:
        self.spans.append(self._pending)
        return self._pending[2]

    def __exit__(self, *exc_info: object) -> None:
        return None

    def describe(self) -> str:
        return "recording"


def test_tracing_is_off_by_default() -> None:
    tracer = build_tracer(False)

    assert isinstance(tracer, NullTracer)
    assert isinstance(tracer, Tracer)
    assert tracer.describe() == "none"


def test_the_null_tracer_still_yields_a_usable_span() -> None:
    with NullTracer().start_span("GET /health", {"url.path": "/health"}) as span:
        span.set_attribute("http.response.status_code", 200)


def test_metrics_reports_the_active_tracer() -> None:
    body = TestClient(create_app(Settings())).get("/metrics").json()

    assert body["tracing"] == "none"


def test_the_default_app_creates_no_span_recorder() -> None:
    app = create_app(Settings())

    assert isinstance(app.state.tracer, NullTracer)


def test_one_span_per_request_carries_the_route_status_and_upstream() -> None:
    app = create_app(Settings())
    tracer = RecordingTracer()
    app.state.tracer = tracer
    client = TestClient(app)

    client.get("/v1/rag/query", headers={"X-API-Key": "dev-local"})

    assert len(tracer.spans) == 1
    name, attributes, span = tracer.spans[0]
    assert name == "GET /v1/rag/query"
    assert attributes["http.request.method"] == "GET"
    assert attributes["url.path"] == "/v1/rag/query"
    assert attributes["gateway.request_id"]
    assert span.attributes["http.response.status_code"] == 503
    assert span.attributes["gateway.upstream"] == "rag"
    assert span.attributes["gateway.upstream_outcome"] == "unconfigured"


def test_a_gateway_local_route_records_no_upstream_attributes() -> None:
    app = create_app(Settings())
    tracer = RecordingTracer()
    app.state.tracer = tracer
    TestClient(app).get("/health")

    _, _, span = tracer.spans[0]
    assert "gateway.upstream" not in span.attributes
    assert "gateway.upstream_outcome" not in span.attributes


def test_the_span_never_carries_the_api_key() -> None:
    secret_key = "fixture-key-that-must-not-appear"
    app = create_app(Settings(gateway_api_keys=secret_key))
    tracer = RecordingTracer()
    app.state.tracer = tracer
    TestClient(app).get("/v1/platform/status", headers={"X-API-Key": secret_key})

    _, attributes, span = tracer.spans[0]
    assert secret_key not in str(attributes)
    assert secret_key not in str(span.attributes)


def test_enabling_otel_selects_it_or_says_which_extra_is_missing() -> None:
    try:
        import opentelemetry.sdk.trace  # noqa: F401
    except ImportError:
        with pytest.raises(RuntimeError, match=r'pip install -e ".\[otel\]"'):
            build_tracer(True)
        return

    assert build_tracer(True).describe() == "otel-console"
