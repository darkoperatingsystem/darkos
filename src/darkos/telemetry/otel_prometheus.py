"""Prometheus text format v0.0.4 exporter and in-process HTTP endpoint."""

from __future__ import annotations

import http.server
import threading
import time
from typing import Optional

from .otel_metrics import (
    Counter,
    Gauge,
    Histogram,
    MetricsRegistry,
    get_metrics_registry,
)



def _format_labels(labels: tuple[tuple[str, str], ...], extra: Optional[tuple[str, str]] = None) -> str:
    all_pairs = list(labels)
    if extra:
        all_pairs.append(extra)
    if not all_pairs:
        return ""
    rendered = ",".join(f'{k}="{v}"' for k, v in all_pairs)
    return f"{{{rendered}}}"


def format_prometheus_metrics(registry: Optional[MetricsRegistry] = None) -> str:
    """Format all registered metrics into standard Prometheus text format v0.0.4."""
    reg = registry or get_metrics_registry()
    lines: list[str] = []

    for name, metric in sorted(reg.get_all_metrics().items()):
        desc = metric.description or f"DarkOS operational metric {name}"
        lines.append(f"# HELP {name} {desc}")
        lines.append(f"# TYPE {name} {metric.type.value}")

        if isinstance(metric, (Counter, Gauge)):
            for labels, val in sorted(metric.get_all().items()):
                lbl_str = _format_labels(labels)
                lines.append(f"{name}{lbl_str} {val}")
        elif isinstance(metric, Histogram):
            for labels, data in sorted(metric.get_all().items()):
                bucket_counts = data["bucket_counts"]
                for b, count in sorted(bucket_counts.items()):
                    lbl_str = _format_labels(labels, extra=("le", str(b)))
                    lines.append(f"{name}_bucket{lbl_str} {count}")
                inf_lbl = _format_labels(labels, extra=("le", "+Inf"))
                lines.append(f"{name}_bucket{inf_lbl} {data['count']}")
                base_lbl = _format_labels(labels)
                lines.append(f"{name}_sum{base_lbl} {data['sum']}")
                lines.append(f"{name}_count{base_lbl} {data['count']}")
        lines.append("")

    return "\n".join(lines) + "\n" if lines else ""


def render_cached_prometheus_metrics(
    registry: Optional[MetricsRegistry] = None, cache_ttl: float = 0.25
) -> str:
    """Render metrics with cache-backed DoS protection (Inv-Metric-02)."""
    reg = registry or get_metrics_registry()
    now = time.time()
    with reg._lock:
        if (
            reg._cached_prometheus_text is not None
            and (now - reg._last_render_time) < cache_ttl
        ):
            return reg._cached_prometheus_text
        rendered = format_prometheus_metrics(reg)
        reg._cached_prometheus_text = rendered
        reg._last_render_time = now
        return rendered


def clear_metrics_cache(registry: Optional[MetricsRegistry] = None) -> None:
    """Clear cached metrics rendering."""
    reg = registry or get_metrics_registry()
    with reg._lock:
        reg._cached_prometheus_text = None
        reg._last_render_time = 0.0


def init_factory_metrics(registry: Optional[MetricsRegistry] = None) -> None:
    """Pre-register standard Dark Software Factory operational metrics."""
    reg = registry or get_metrics_registry()
    reg.register_counter("darkos_waves_dispatched_total", "Total waves dispatched across fleet")
    reg.register_counter("darkos_wave_tasks_total", "Total wave tasks by status and wave")
    reg.register_histogram("darkos_task_execution_duration_seconds", "Task duration in seconds")
    reg.register_gauge("darkos_raft_term", "Current Raft consensus term")
    reg.register_gauge("darkos_raft_is_leader", "Current node Raft leader status (1=leader, 0=follower)")
    reg.register_gauge("darkos_swarm_active_workers", "Active speculative swarm workers")


class PrometheusMetricsHandler(http.server.BaseHTTPRequestHandler):
    """HTTP request handler serving Prometheus text format on /metrics."""

    registry: Optional[MetricsRegistry] = None

    def do_GET(self) -> None:
        if self.path in ("/metrics", "/metrics/"):
            output = render_cached_prometheus_metrics(self.registry).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4; charset=utf-8")
            self.send_header("Content-Length", str(len(output)))
            self.end_headers()
            self.wfile.write(output)
        elif self.path in ("/health", "/live"):
            body = b'{"status":"healthy"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: object) -> None:
        pass


class PrometheusExporterServer:
    """Zero-dependency in-process HTTP server for Prometheus scraping."""

    def __init__(
        self, host: str = "127.0.0.1", port: int = 8000, registry: Optional[MetricsRegistry] = None
    ) -> None:
        self.host = host
        self.port = port
        self.registry = registry or get_metrics_registry()
        self._server: Optional[http.server.HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> int:
        """Start background daemon HTTP server, returning active port."""

        class BoundHandler(PrometheusMetricsHandler):
            registry = self.registry

        self._server = http.server.HTTPServer((self.host, self.port), BoundHandler)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self.port

    def stop(self) -> None:
        """Shut down background HTTP server."""
        if self._server:
            self._server.shutdown()
            self._server.server_close()
            self._server = None
        if self._thread:
            self._thread.join(timeout=1.0)
            self._thread = None
