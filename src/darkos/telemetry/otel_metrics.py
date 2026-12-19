"""Thread-safe Prometheus metrics instruments and registry with cardinality protection."""

from __future__ import annotations

import enum
import re
import threading
from typing import Any, Optional, Union

from .otel_models import SENSITIVE_PATTERNS

LABEL_NAME_RE = re.compile(r"^[a-zA-Z_][a-zA-Z0-9_]*$")
DEFAULT_HISTOGRAM_BUCKETS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0)


class MetricType(enum.Enum):
    """Prometheus metric instrument types."""
    COUNTER = "counter"
    GAUGE = "gauge"
    HISTOGRAM = "histogram"


def sanitize_labels(labels: Optional[dict[str, Any]]) -> tuple[tuple[str, str], ...]:
    """Sanitize and sort labels into canonical tuple with sensitive value redaction."""
    if not labels:
        return ()
    clean: list[tuple[str, str]] = []
    for k, v in sorted(labels.items()):
        name = str(k).strip()
        if not LABEL_NAME_RE.match(name):
            continue
        val = str(v).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")
        if any(p in name.lower() for p in SENSITIVE_PATTERNS):
            val = "[REDACTED]"
        clean.append((name, val))
    return tuple(clean)


class Counter:
    """Monotonically increasing cumulative metric counter."""

    def __init__(self, name: str, description: str = "", max_cardinality: int = 500) -> None:
        self.name = name
        self.description = description
        self.type = MetricType.COUNTER
        self.max_cardinality = max_cardinality
        self._values: dict[tuple[tuple[str, str], ...], float] = {}
        self._lock = threading.Lock()

    def inc(self, amount: float = 1.0, labels: Optional[dict[str, Any]] = None) -> None:
        """Increment counter by non-negative amount."""
        if amount < 0:
            raise ValueError(f"Counter increment must be non-negative: {amount}")
        key = sanitize_labels(labels)
        with self._lock:
            if key not in self._values and len(self._values) >= self.max_cardinality:
                return
            self._values[key] = self._values.get(key, 0.0) + amount

    def get(self, labels: Optional[dict[str, Any]] = None) -> float:
        """Get current value for specific label combination."""
        key = sanitize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def get_all(self) -> dict[tuple[tuple[str, str], ...], float]:
        """Return snapshot of all label combinations and values."""
        with self._lock:
            return dict(self._values)


class Gauge:
    """Metric instrument that can increase, decrease, or be set arbitrarily."""

    def __init__(self, name: str, description: str = "", max_cardinality: int = 500) -> None:
        self.name = name
        self.description = description
        self.type = MetricType.GAUGE
        self.max_cardinality = max_cardinality
        self._values: dict[tuple[tuple[str, str], ...], float] = {}
        self._lock = threading.Lock()

    def set(self, value: float, labels: Optional[dict[str, Any]] = None) -> None:
        """Set gauge to exact numerical value."""
        key = sanitize_labels(labels)
        with self._lock:
            if key not in self._values and len(self._values) >= self.max_cardinality:
                return
            self._values[key] = float(value)

    def inc(self, amount: float = 1.0, labels: Optional[dict[str, Any]] = None) -> None:
        """Increment gauge by numerical amount."""
        key = sanitize_labels(labels)
        with self._lock:
            if key not in self._values and len(self._values) >= self.max_cardinality:
                return
            self._values[key] = self._values.get(key, 0.0) + float(amount)

    def dec(self, amount: float = 1.0, labels: Optional[dict[str, Any]] = None) -> None:
        """Decrement gauge by numerical amount."""
        self.inc(-amount, labels=labels)

    def get(self, labels: Optional[dict[str, Any]] = None) -> float:
        """Get gauge value for specific label combination."""
        key = sanitize_labels(labels)
        with self._lock:
            return self._values.get(key, 0.0)

    def get_all(self) -> dict[tuple[tuple[str, str], ...], float]:
        """Return snapshot of all label combinations and values."""
        with self._lock:
            return dict(self._values)


class Histogram:
    """Cumulative histogram tracking sample values across configurable buckets."""

    def __init__(
        self,
        name: str,
        description: str = "",
        buckets: Optional[list[float]] = None,
        max_cardinality: int = 500,
    ) -> None:
        self.name = name
        self.description = description
        self.type = MetricType.HISTOGRAM
        self.buckets = tuple(sorted(buckets or DEFAULT_HISTOGRAM_BUCKETS))
        self.max_cardinality = max_cardinality
        self._data: dict[tuple[tuple[str, str], ...], dict[str, Any]] = {}
        self._lock = threading.Lock()

    def observe(self, amount: float, labels: Optional[dict[str, Any]] = None) -> None:
        """Observe a sample value and update cumulative histogram buckets."""
        key = sanitize_labels(labels)
        val = float(amount)
        with self._lock:
            if key not in self._data:
                if len(self._data) >= self.max_cardinality:
                    return
                self._data[key] = {
                    "bucket_counts": {b: 0 for b in self.buckets},
                    "sum": 0.0,
                    "count": 0,
                }
            entry = self._data[key]
            entry["count"] += 1
            entry["sum"] += val
            for b in self.buckets:
                if val <= b:
                    entry["bucket_counts"][b] += 1

    def get_all(self) -> dict[tuple[tuple[str, str], ...], dict[str, Any]]:
        """Return snapshot of all observed histogram series."""
        with self._lock:
            return {
                k: {
                    "bucket_counts": dict(v["bucket_counts"]),
                    "sum": v["sum"],
                    "count": v["count"],
                }
                for k, v in self._data.items()
            }


class MetricsRegistry:
    """Central registry managing metric instruments and exposition snapshots."""

    def __init__(self, max_cardinality: int = 500) -> None:
        self.max_cardinality = max_cardinality
        self._metrics: dict[str, Union[Counter, Gauge, Histogram]] = {}
        self._cached_prometheus_text: Optional[str] = None
        self._last_render_time: float = 0.0
        self._lock = threading.RLock()

    def register_counter(self, name: str, description: str = "") -> Counter:
        """Register or retrieve existing Counter."""
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Counter(name, description, self.max_cardinality)
            return self._metrics[name]  # type: ignore[return-value]

    def register_gauge(self, name: str, description: str = "") -> Gauge:
        """Register or retrieve existing Gauge."""
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Gauge(name, description, self.max_cardinality)
            return self._metrics[name]  # type: ignore[return-value]

    def register_histogram(
        self, name: str, description: str = "", buckets: Optional[list[float]] = None
    ) -> Histogram:
        """Register or retrieve existing Histogram."""
        with self._lock:
            if name not in self._metrics:
                self._metrics[name] = Histogram(
                    name, description, buckets, self.max_cardinality
                )
            return self._metrics[name]  # type: ignore[return-value]

    def get_metric(self, name: str) -> Optional[Union[Counter, Gauge, Histogram]]:
        """Retrieve instrument by name."""
        with self._lock:
            return self._metrics.get(name)

    def get_all_metrics(self) -> dict[str, Union[Counter, Gauge, Histogram]]:
        """Retrieve snapshot of all registered instruments."""
        with self._lock:
            return dict(self._metrics)

    def clear(self) -> None:
        """Clear all registered instruments and cache from registry."""
        with self._lock:
            self._metrics.clear()
            self._cached_prometheus_text = None
            self._last_render_time = 0.0


_GLOBAL_REGISTRY: Optional[MetricsRegistry] = None
_GLOBAL_LOCK = threading.Lock()


def get_metrics_registry() -> MetricsRegistry:
    """Retrieve global default metrics registry instance."""
    global _GLOBAL_REGISTRY
    if _GLOBAL_REGISTRY is None:
        with _GLOBAL_LOCK:
            if _GLOBAL_REGISTRY is None:
                _GLOBAL_REGISTRY = MetricsRegistry()
    return _GLOBAL_REGISTRY


def reset_metrics_registry() -> None:
    """Reset global metrics registry."""
    global _GLOBAL_REGISTRY
    with _GLOBAL_LOCK:
        _GLOBAL_REGISTRY = None
