"""OpenTelemetry data models, W3C traceparent codec, and span structures."""

from __future__ import annotations

import enum
import re
import secrets
import time
from dataclasses import dataclass, field
from typing import Any, Optional

SENSITIVE_PATTERNS = ("token", "secret", "key", "password", "auth", "credential", "private")
TRACEPARENT_REGEX = re.compile(r"^00-([0-9a-f]{32})-([0-9a-f]{16})-([0-9a-f]{2})$")


def sanitize_attributes(attrs: dict[str, Any]) -> dict[str, Any]:
    """Sanitize sensitive keys to prevent credential or secret leakage."""
    clean = {}
    for k, v in attrs.items():
        lk = k.lower()
        if any(p in lk for p in SENSITIVE_PATTERNS):
            clean[k] = "[REDACTED]"
        elif isinstance(v, dict):
            clean[k] = sanitize_attributes(v)
        else:
            clean[k] = v
    return clean


class SpanKind(enum.IntEnum):
    """OpenTelemetry span kinds matching OTLP integer definitions."""
    INTERNAL = 1
    SERVER = 2
    CLIENT = 3
    PRODUCER = 4
    CONSUMER = 5


class SpanStatus(enum.IntEnum):
    """OpenTelemetry status codes matching OTLP status definitions."""
    UNSET = 0
    OK = 1
    ERROR = 2


@dataclass(frozen=True)
class TraceContext:
    """W3C distributed trace context."""
    trace_id: str
    span_id: str
    trace_flags: str = "01"
    tracestate: str = ""

    def to_traceparent(self) -> str:
        """Format W3C traceparent header string."""
        return f"00-{self.trace_id}-{self.span_id}-{self.trace_flags}"

    @classmethod
    def from_traceparent(cls, header: str, tracestate: str = "") -> Optional[TraceContext]:
        """Parse W3C traceparent header or return None if malformed."""
        if not header:
            return None
        match = TRACEPARENT_REGEX.match(header.strip().lower())
        if not match:
            return None
        trace_id, span_id, flags = match.groups()
        if trace_id == "0" * 32 or span_id == "0" * 16:
            return None
        return cls(trace_id=trace_id, span_id=span_id, trace_flags=flags, tracestate=tracestate)

    @classmethod
    def generate(cls, sampled: bool = True, tracestate: str = "") -> TraceContext:
        """Generate a new root trace context."""
        return cls(
            trace_id=secrets.token_hex(16),
            span_id=secrets.token_hex(8),
            trace_flags="01" if sampled else "00",
            tracestate=tracestate,
        )

    def spawn_child(self) -> TraceContext:
        """Derive a child span context with identical trace_id and flags."""
        return TraceContext(
            trace_id=self.trace_id,
            span_id=secrets.token_hex(8),
            trace_flags=self.trace_flags,
            tracestate=self.tracestate,
        )


@dataclass
class SpanEvent:
    """An event with timestamp and attributes occurring within a span."""
    name: str
    timestamp_ns: int = field(default_factory=time.time_ns)
    attributes: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.attributes = sanitize_attributes(self.attributes)


@dataclass
class Span:
    """Distributed tracing span tracking a unit of execution."""
    name: str
    context: TraceContext
    parent_span_id: Optional[str] = None
    kind: SpanKind = SpanKind.INTERNAL
    start_time_ns: int = field(default_factory=time.time_ns)
    end_time_ns: Optional[int] = None
    status: SpanStatus = SpanStatus.UNSET
    status_message: Optional[str] = None
    attributes: dict[str, Any] = field(default_factory=dict)
    events: list[SpanEvent] = field(default_factory=list)

    def __post_init__(self) -> None:
        self.attributes = sanitize_attributes(self.attributes)

    def set_attribute(self, key: str, value: Any) -> Span:
        """Set an attribute with automatic redaction if sensitive."""
        clean = sanitize_attributes({key: value})
        self.attributes[key] = clean[key]
        return self

    def add_event(
        self, name: str, attributes: Optional[dict[str, Any]] = None, timestamp_ns: Optional[int] = None
    ) -> Span:
        """Add an event to the span."""
        ts = timestamp_ns if timestamp_ns is not None else time.time_ns()
        event = SpanEvent(name=name, timestamp_ns=ts, attributes=attributes or {})
        self.events.append(event)
        return self

    def set_status(self, status: SpanStatus, message: Optional[str] = None) -> Span:
        """Update span status code and message."""
        self.status = status
        self.status_message = message
        return self

    def end(self, end_time_ns: Optional[int] = None) -> None:
        """Mark span execution as completed."""
        if self.end_time_ns is None:
            self.end_time_ns = end_time_ns if end_time_ns is not None else time.time_ns()

    @property
    def duration_ms(self) -> float:
        """Calculate span duration in milliseconds."""
        end_ts = self.end_time_ns if self.end_time_ns is not None else time.time_ns()
        return max(0.0, (end_ts - self.start_time_ns) / 1_000_000.0)

    def to_dict(self) -> dict[str, Any]:
        """Convert span to canonical dictionary representation."""
        return {
            "name": self.name,
            "trace_id": self.context.trace_id,
            "span_id": self.context.span_id,
            "parent_span_id": self.parent_span_id,
            "kind": self.kind.name,
            "start_time_ns": self.start_time_ns,
            "end_time_ns": self.end_time_ns,
            "duration_ms": round(self.duration_ms, 3),
            "status": self.status.name,
            "status_message": self.status_message,
            "attributes": self.attributes,
            "events": [
                {"name": e.name, "timestamp_ns": e.timestamp_ns, "attributes": e.attributes}
                for e in self.events
            ],
        }

    def to_otlp_dict(self) -> dict[str, Any]:
        """Format span according to standard OTLP v1.0 JSON format."""
        otlp_attrs = []
        for k, v in self.attributes.items():
            if isinstance(v, bool):
                val_node = {"boolValue": v}
            elif isinstance(v, int):
                val_node = {"intValue": str(v)}
            elif isinstance(v, float):
                val_node = {"doubleValue": v}
            else:
                val_node = {"stringValue": str(v)}
            otlp_attrs.append({"key": k, "value": val_node})

        span_dict: dict[str, Any] = {
            "traceId": self.context.trace_id,
            "spanId": self.context.span_id,
            "name": self.name,
            "kind": int(self.kind),
            "startTimeUnixNano": str(self.start_time_ns),
            "endTimeUnixNano": str(self.end_time_ns or self.start_time_ns),
            "attributes": otlp_attrs,
            "status": {"code": int(self.status)},
        }
        if self.parent_span_id:
            span_dict["parentSpanId"] = self.parent_span_id
        if self.status_message:
            span_dict["status"]["message"] = self.status_message
        return span_dict
