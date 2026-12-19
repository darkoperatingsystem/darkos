"""Zero-dependency OpenTelemetry SpanTracer with contextvars and ring buffer."""

from __future__ import annotations

import collections
import contextvars
import threading
from typing import Any, Optional, Union

from .otel_models import (
    Span,
    SpanKind,
    SpanStatus,
    TraceContext,
)

_ACTIVE_SPAN: contextvars.ContextVar[Optional[Span]] = contextvars.ContextVar(
    "darkos_active_span", default=None
)
_DEFAULT_TRACER: Optional[SpanTracer] = None
_TRACER_LOCK = threading.Lock()


class SpanContextManager:
    """Context manager for span activation, auto-completion, and error logging."""

    def __init__(self, tracer: SpanTracer, span: Span) -> None:
        self.tracer = tracer
        self.span = span
        self._token: Optional[contextvars.Token] = None

    def __enter__(self) -> Span:
        self._token = _ACTIVE_SPAN.set(self.span)
        return self.span

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> bool:
        if exc_type is not None:
            self.span.set_status(SpanStatus.ERROR, str(exc_val))
            self.span.add_event(
                "exception",
                {
                    "exception.type": getattr(exc_type, "__name__", str(exc_type)),
                    "exception.message": str(exc_val),
                },
            )
        elif self.span.status == SpanStatus.UNSET:
            self.span.set_status(SpanStatus.OK)

        self.span.end()
        if self._token is not None:
            _ACTIVE_SPAN.reset(self._token)
            self._token = None
        self.tracer.record_span(self.span)
        return False


class SpanTracer:
    """Thread-safe and async-safe tracer with ring-buffer storage."""

    def __init__(self, service_name: str = "darkos", max_spans: int = 1000) -> None:
        self.service_name = service_name
        self.max_spans = max(10, max_spans)
        self._spans: collections.deque[Span] = collections.deque(maxlen=self.max_spans)
        self._lock = threading.Lock()

    def start_span(
        self,
        name: str,
        parent: Optional[Union[Span, TraceContext]] = None,
        kind: SpanKind = SpanKind.INTERNAL,
        attributes: Optional[dict[str, Any]] = None,
    ) -> SpanContextManager:
        """Start a new span, deriving context from parent or ambient ContextVar."""
        parent_span_id: Optional[str] = None
        context: TraceContext

        effective_parent = parent if parent is not None else _ACTIVE_SPAN.get()
        if isinstance(effective_parent, Span):
            context = effective_parent.context.spawn_child()
            parent_span_id = effective_parent.context.span_id
        elif isinstance(effective_parent, TraceContext):
            context = effective_parent.spawn_child()
            parent_span_id = effective_parent.span_id
        else:
            context = TraceContext.generate()

        span = Span(
            name=name,
            context=context,
            parent_span_id=parent_span_id,
            kind=kind,
            attributes=attributes or {},
        )
        span.set_attribute("service.name", self.service_name)
        return SpanContextManager(tracer=self, span=span)

    def record_span(self, span: Span) -> None:
        """Record completed span in thread-safe ring buffer."""
        with self._lock:
            self._spans.append(span)

    def get_spans(self) -> list[Span]:
        """Retrieve snapshot of all currently buffered spans."""
        with self._lock:
            return list(self._spans)

    def clear(self) -> None:
        """Clear all buffered spans."""
        with self._lock:
            self._spans.clear()

    @staticmethod
    def inject(carrier: dict[str, str], context: Optional[TraceContext] = None) -> dict[str, str]:
        """Inject trace context into dictionary carrier (HTTP headers, env, metadata)."""
        ctx = context
        if ctx is None:
            active = _ACTIVE_SPAN.get()
            if active is not None:
                ctx = active.context
        if ctx is not None:
            carrier["traceparent"] = ctx.to_traceparent()
            if ctx.tracestate:
                carrier["tracestate"] = ctx.tracestate
        return carrier

    @staticmethod
    def extract(carrier: dict[str, str]) -> Optional[TraceContext]:
        """Extract TraceContext case-insensitively from carrier."""
        tp: Optional[str] = None
        ts: str = ""
        for k, v in carrier.items():
            lower_k = k.lower()
            if lower_k == "traceparent":
                tp = str(v)
            elif lower_k == "tracestate":
                ts = str(v)
        if tp:
            return TraceContext.from_traceparent(tp, tracestate=ts)
        return None


def get_active_span() -> Optional[Span]:
    """Return active span in current async or thread context."""
    return _ACTIVE_SPAN.get()


def get_tracer(service_name: str = "darkos") -> SpanTracer:
    """Retrieve global default tracer instance."""
    global _DEFAULT_TRACER
    if _DEFAULT_TRACER is None:
        with _TRACER_LOCK:
            if _DEFAULT_TRACER is None:
                _DEFAULT_TRACER = SpanTracer(service_name=service_name)
    return _DEFAULT_TRACER


def set_tracer(tracer: SpanTracer) -> None:
    """Explicitly configure global default tracer."""
    global _DEFAULT_TRACER
    with _TRACER_LOCK:
        _DEFAULT_TRACER = tracer


def reset_tracer() -> None:
    """Reset global default tracer and clear ambient active span."""
    global _DEFAULT_TRACER
    with _TRACER_LOCK:
        _DEFAULT_TRACER = None
