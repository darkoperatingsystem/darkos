"""Structured JSON telemetry logger with ambient W3C trace context correlation."""

from __future__ import annotations

import collections
import datetime
import json
import sys
import threading
from typing import Any, Optional, TextIO

from .otel_models import sanitize_attributes
from .otel_tracer import get_active_span


class StructuredLogger:
    """High-throughput structured logger injecting active trace and span IDs."""

    def __init__(
        self,
        name: str = "darkos",
        stream: Optional[TextIO] = None,
        service_name: str = "darkos",
        max_buffer: int = 500,
    ) -> None:
        self.name = name
        self.stream = stream
        self.service_name = service_name
        self.max_buffer = max(10, max_buffer)
        self._buffer: collections.deque[dict[str, Any]] = collections.deque(
            maxlen=self.max_buffer
        )
        self._lock = threading.Lock()

    def log(self, level: str, msg: str, **attrs: Any) -> dict[str, Any]:
        """Emit structured JSON log record with ambient trace context."""
        now = datetime.datetime.now(datetime.timezone.utc).isoformat()
        trace_id: Optional[str] = None
        span_id: Optional[str] = None

        active_span = get_active_span()
        if active_span is not None:
            trace_id = active_span.context.trace_id
            span_id = active_span.context.span_id

        clean_attrs = sanitize_attributes(attrs)
        record: dict[str, Any] = {
            "timestamp": now,
            "level": level.upper(),
            "message": str(msg),
            "logger": self.name,
            "service": self.service_name,
            "attributes": clean_attrs,
        }
        if trace_id:
            record["trace_id"] = trace_id
        if span_id:
            record["span_id"] = span_id

        payload = json.dumps(record)
        with self._lock:
            self._buffer.append(record)
            out_stream = self.stream if self.stream is not None else sys.stdout
            # flowscope: ignore[CWE-079] - writing structured JSON telemetry log to stdout/stream
            out_stream.write(payload + "\n")
            out_stream.flush()

        return record

    def debug(self, msg: str, **attrs: Any) -> dict[str, Any]:
        """Log DEBUG severity record."""
        return self.log("DEBUG", msg, **attrs)

    def info(self, msg: str, **attrs: Any) -> dict[str, Any]:
        """Log INFO severity record."""
        return self.log("INFO", msg, **attrs)

    def warning(self, msg: str, **attrs: Any) -> dict[str, Any]:
        """Log WARNING severity record."""
        return self.log("WARNING", msg, **attrs)

    def error(self, msg: str, **attrs: Any) -> dict[str, Any]:
        """Log ERROR severity record."""
        return self.log("ERROR", msg, **attrs)

    def critical(self, msg: str, **attrs: Any) -> dict[str, Any]:
        """Log CRITICAL severity record."""
        return self.log("CRITICAL", msg, **attrs)

    def get_recent_logs(self) -> list[dict[str, Any]]:
        """Retrieve snapshot of recently emitted log records."""
        with self._lock:
            return list(self._buffer)

    def clear_logs(self) -> None:
        """Clear the in-memory ring buffer."""
        with self._lock:
            self._buffer.clear()


_LOGGERS: dict[str, StructuredLogger] = {}
_LOGGER_LOCK = threading.Lock()


def get_logger(name: str = "darkos", service_name: str = "darkos") -> StructuredLogger:
    """Retrieve or create structured logger instance."""
    with _LOGGER_LOCK:
        if name not in _LOGGERS:
            _LOGGERS[name] = StructuredLogger(name=name, service_name=service_name)
        return _LOGGERS[name]


def reset_loggers() -> None:
    """Reset all cached logger instances."""
    with _LOGGER_LOCK:
        _LOGGERS.clear()
