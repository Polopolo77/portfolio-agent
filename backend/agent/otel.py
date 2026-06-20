"""OpenTelemetry GenAI tracing — standards-compliant spans alongside the Step trace.

The agent already captures exactly what the OpenTelemetry *GenAI semantic
conventions* want (model, tokens per call, tool name + args, latency per hop,
retries/fallbacks). This module emits that data as OTel spans in parallel with
the existing bespoke Step trace (which the dashboard depends on), turning a
custom dashboard into a portable, standards-based tracing story.

Two backends, chosen at runtime with zero config:

  * If `opentelemetry-sdk` is installed, real OTel spans are created. By default
    they go to a console exporter (no paid backend). Set OTEL_EXPORTER_OTLP_ENDPOINT
    to ship to any OTLP collector (e.g. self-hosted Arize Phoenix / Jaeger).
  * Otherwise a tiny built-in tracer emits the same span shape as JSON lines to
    stderr (or a file via AGENT_OTEL_FILE), so the instrumentation always runs.

Either way the call sites in the loop are identical. Span/attribute names follow
the GenAI conventions: gen_ai.system, gen_ai.request.model, gen_ai.operation.name,
gen_ai.usage.input_tokens / output_tokens, plus tool.name for tool spans.
"""

from __future__ import annotations

import json
import os
import sys
import time
from contextlib import contextmanager
from typing import Any, Iterator, Optional

# Off by default so tests and offline trace generation stay quiet; flip with
# AGENT_OTEL=1 (or set OTEL_EXPORTER_OTLP_ENDPOINT to ship to a collector).
_ENABLED = (
    os.environ.get("AGENT_OTEL", "0") not in ("0", "false", "False", "")
    or bool(os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"))
)


# --------------------------------------------------------------------------- #
# real OpenTelemetry backend (optional dependency)
# --------------------------------------------------------------------------- #
def _try_real_tracer():
    try:
        from opentelemetry import trace
        from opentelemetry.sdk.resources import Resource
        from opentelemetry.sdk.trace import TracerProvider
        from opentelemetry.sdk.trace.export import (
            BatchSpanProcessor,
            ConsoleSpanExporter,
            SimpleSpanProcessor,
        )
    except Exception:
        return None

    provider = TracerProvider(
        resource=Resource.create({"service.name": "research-assistant-agent"})
    )
    endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if endpoint:
        try:
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                OTLPSpanExporter,
            )

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        except Exception:
            provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    else:
        provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
    trace.set_tracer_provider(provider)
    return trace.get_tracer("research-assistant-agent")


# --------------------------------------------------------------------------- #
# fallback tracer — same span shape, JSON-lines, no dependency
# --------------------------------------------------------------------------- #
class _JsonSpan:
    def __init__(self, name: str, attributes: dict[str, Any], sink):
        self._name = name
        self._attrs = dict(attributes)
        self._events: list[dict[str, Any]] = []
        self._sink = sink
        self._start = time.time()

    def set_attribute(self, key: str, value: Any) -> None:
        self._attrs[key] = value

    def add_event(self, name: str, attributes: Optional[dict[str, Any]] = None) -> None:
        self._events.append({"name": name, "attributes": attributes or {},
                             "ts": round(time.time(), 6)})

    def _finish(self) -> None:
        record = {
            "span": self._name,
            "attributes": self._attrs,
            "events": self._events,
            "duration_ms": int((time.time() - self._start) * 1000),
        }
        self._sink(json.dumps(record, ensure_ascii=False, default=str))


class _JsonTracer:
    def __init__(self):
        path = os.environ.get("AGENT_OTEL_FILE")
        if path:
            self._fh = open(path, "a", encoding="utf-8")
            self._sink = lambda line: (self._fh.write(line + "\n"), self._fh.flush())
        else:
            self._fh = None
            self._sink = lambda line: print(line, file=sys.stderr)

    @contextmanager
    def start_as_current_span(self, name: str, attributes: Optional[dict[str, Any]] = None):
        span = _JsonSpan(name, attributes or {}, self._sink)
        try:
            yield span
        finally:
            span._finish()


# --------------------------------------------------------------------------- #
# unified facade
# --------------------------------------------------------------------------- #
class _NoopSpan:
    def set_attribute(self, *a, **k): ...
    def add_event(self, *a, **k): ...


class _NoopTracer:
    @contextmanager
    def start_as_current_span(self, name, attributes=None):
        yield _NoopSpan()


_tracer: Any = None


def get_tracer():
    """Return a tracer: real OTel if available, else JSON-lines, else no-op."""
    global _tracer
    if _tracer is None:
        if not _ENABLED:
            _tracer = _NoopTracer()
        else:
            _tracer = _try_real_tracer() or _JsonTracer()
    return _tracer


@contextmanager
def span(name: str, **attributes: Any) -> Iterator[Any]:
    """Start a GenAI span with the given attributes."""
    with get_tracer().start_as_current_span(name, attributes) as s:
        yield s


# GenAI semantic-convention attribute keys (subset we populate).
GENAI = {
    "system": "gen_ai.system",
    "model": "gen_ai.request.model",
    "operation": "gen_ai.operation.name",
    "input_tokens": "gen_ai.usage.input_tokens",
    "output_tokens": "gen_ai.usage.output_tokens",
    "tool": "tool.name",
}
