"""The tracing port over OpenTelemetry.

Spans are sent with OTLP over HTTP to wherever the standard variables say
(``OTEL_EXPORTER_OTLP_ENDPOINT``, default ``http://localhost:4318``), under
the service name ``OTEL_SERVICE_NAME`` (default ``truejoin``). The provider is
this adapter's own: nothing global is set, so a host application's tracing is
left as it was.

Only the attributes in ``ALLOWED`` are ever put on a span, whatever the caller
passes: a new attribute is a decision made here, in view of the rule that no
question, answer, argument, SQL or value leaves in a trace.
"""

from __future__ import annotations

import logging
import os
from typing import Any

from truejoin.ports.tracing import Attribute, Span

logger = logging.getLogger(__name__)

#: Every attribute a span may carry. Numbers, flags, and names the code chose.
ALLOWED: frozenset[str] = frozenset(
    {
        "provider",
        "model",
        "request_id",
        "outcome",
        "end",
        "steps",
        "tool_calls",
        "input_tokens",
        "output_tokens",
        "duration_ms",
        "model_ms",
        "index",
        "allow_tools",
        "requested",
        "tool",
        "row_count",
        "failed",
    }
)

_PREFIX = "truejoin.assistant."


class OtelSpan:
    """One OpenTelemetry span behind the port."""

    def __init__(self, span: Any) -> None:
        self.span = span
        self._ended = False

    def set(self, **attributes: Attribute) -> None:
        for key, value in attributes.items():
            if key in ALLOWED and value is not None:
                self.span.set_attribute(_PREFIX + key, value)

    def end(self) -> None:
        if not self._ended:
            self._ended = True
            self.span.end()


class OtelTracer:
    """Opens OpenTelemetry spans, each under the parent it is given."""

    def __init__(self, provider: Any) -> None:
        self._provider = provider
        self._tracer = provider.get_tracer("truejoin.assistant")

    def start(self, name: str, parent: Span | None = None, **attributes: Attribute) -> Span:
        from opentelemetry import trace

        # The parent's context is handed over; the current one is never changed.
        context = trace.set_span_in_context(parent.span) if isinstance(parent, OtelSpan) else None
        span = OtelSpan(self._tracer.start_span(name, context=context))
        span.set(**attributes)
        return span

    def close(self) -> None:
        """Send what is waiting and stop."""
        try:
            self._provider.shutdown()
        except Exception:  # an unreachable collector must not stop a server from stopping
            logger.exception("Could not shut the tracer down")


def otlp_tracer() -> OtelTracer:
    """A tracer that exports with OTLP over HTTP.

    Raises:
        RuntimeError: When the ``otel`` extra is not installed.
    """
    try:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import BatchSpanProcessor
    except ImportError as e:
        raise RuntimeError(
            "olap.assistant.tracing is on but OpenTelemetry is not installed: "
            "pip install 'truejoin[otel]'"
        ) from e
    name = os.environ.get("OTEL_SERVICE_NAME", "truejoin")
    provider = TracerProvider(resource=Resource.create({"service.name": name}))
    provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
    return OtelTracer(provider)
