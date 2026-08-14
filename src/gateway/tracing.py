"""Tracing behind one protocol, off by default.

The gateway is the only place in this portfolio that sees a request before and after it
crosses a service boundary, which makes it the only place a trace could be started honestly.
It is also a free-tier process with no collector to send spans to, so tracing is a *seam*
here, not a feature: the call sites exist, the default implementation does nothing, and
``GATEWAY_OTEL=1`` swaps in a real tracer that prints spans to the console.

``NullTracer`` is not a stub waiting to be replaced — it is the production implementation.
Instrumenting through a protocol whose default does nothing costs one attribute lookup and a
context manager per request, and it means enabling real tracing later is an environment
variable rather than a diff through the request path.

The OpenTelemetry SDK is an optional extra (``pip install -e ".[otel]"``) and is imported only
when the flag is set. A console exporter is the honest default for the flag: it proves the
instrumentation produces well-formed spans without implying this deployment ships them anywhere.
"""

from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any, Final, Protocol, runtime_checkable

SpanAttributes = Mapping[str, str | int | float | bool | None]


@runtime_checkable
class Span(Protocol):
    """The slice of a span this gateway sets."""

    def set_attribute(self, key: str, value: str | int | float | bool) -> None:
        """Attach one attribute to the span."""
        ...


@runtime_checkable
class Tracer(Protocol):
    """The contract every tracing backend satisfies."""

    def start_span(self, name: str, attributes: SpanAttributes) -> Any:
        """Return a context manager yielding a :class:`Span` for one operation."""
        ...

    def describe(self) -> str:
        """Name the active backend for ``/metrics`` and the console."""
        ...


class NullSpan:
    """A span that records nothing, allocated once per process."""

    __slots__ = ()

    def set_attribute(self, key: str, value: str | int | float | bool) -> None:
        """Discard the attribute."""


NULL_SPAN: Final[NullSpan] = NullSpan()


class NullTracer:
    """The default: instrumentation call sites exist and cost effectively nothing."""

    @contextmanager
    def start_span(self, name: str, attributes: SpanAttributes) -> Iterator[NullSpan]:
        """Yield the shared no-op span."""

        yield NULL_SPAN

    def describe(self) -> str:
        """Report that tracing is off."""

        return "none"


class OtelTracer:
    """Emit real spans through the OpenTelemetry SDK's console exporter."""

    def __init__(self, tracer: Any) -> None:
        self._tracer = tracer

    @classmethod
    def build(cls, service_name: str, version: str) -> "OtelTracer":
        """Configure a console-exporting tracer provider and return a tracer."""

        try:
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import (
                BatchSpanProcessor,
                ConsoleSpanExporter,
            )
        except ImportError as exc:  # pragma: no cover - exercised by the install matrix
            raise RuntimeError(
                "GATEWAY_OTEL is set but the otel extra is not installed. "
                'Install it with: pip install -e ".[otel]"'
            ) from exc

        resource = Resource.create({"service.name": service_name, "service.version": version})
        provider = TracerProvider(resource=resource)
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))
        return cls(provider.get_tracer("gateway"))

    @contextmanager
    def start_span(self, name: str, attributes: SpanAttributes) -> Iterator[Any]:
        """Start one span, yielding it so the caller can add attributes."""

        clean = {key: value for key, value in attributes.items() if value is not None}
        with self._tracer.start_as_current_span(name, attributes=clean) as span:
            yield span

    def describe(self) -> str:
        """Report the active backend and where its spans go."""

        return "otel-console"


def build_tracer(enabled: bool, service_name: str = "gateway", version: str = "") -> Tracer:
    """Return the tracer this configuration asks for, without importing what it does not."""

    if not enabled:
        return NullTracer()
    return OtelTracer.build(service_name, version)
