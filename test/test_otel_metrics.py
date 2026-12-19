"""Unit and integration tests for Prometheus metrics engine and HTTP exporter."""

import threading
import time
import urllib.request
import pytest

from darkos.telemetry.otel_cockpit_stream import CockpitTelemetryAggregator
from darkos.telemetry.otel_metrics import (
    Counter,
    Gauge,
    Histogram,
    MetricsRegistry,
)
from darkos.telemetry.otel_prometheus import (
    PrometheusExporterServer,
    format_prometheus_metrics,
    init_factory_metrics,
    render_cached_prometheus_metrics,
)


def test_counter_instruments_and_cardinality() -> None:
    """Test Counter increment, label indexing, negative rejection, and cardinality limit."""
    c = Counter("test_counter", "Test description", max_cardinality=3)
    c.inc()
    assert c.get() == 1.0
    c.inc(2.5)
    assert c.get() == 3.5

    with pytest.raises(ValueError, match="non-negative"):
        c.inc(-1.0)

    # Label indexing & secret redaction
    c.inc(1.0, labels={"status": "ok", "api_key": "supersecret"})
    all_vals = c.get_all()
    assert len(all_vals) == 2
    # Ensure secret label is redacted
    found_redacted = False
    for lbls in all_vals:
        for k, v in lbls:
            if k == "api_key":
                assert v == "[REDACTED]"
                found_redacted = True
    assert found_redacted

    # Cardinality limit
    c.inc(1.0, labels={"run": "1"})
    assert len(c.get_all()) == 3
    c.inc(1.0, labels={"run": "2"})  # should be ignored due to limit
    assert len(c.get_all()) == 3


def test_gauge_instruments() -> None:
    """Test Gauge set, increment, and decrement operations."""
    g = Gauge("test_gauge", "Test gauge")
    g.set(10.0, labels={"worker": "0"})
    assert g.get(labels={"worker": "0"}) == 10.0
    g.inc(5.0, labels={"worker": "0"})
    assert g.get(labels={"worker": "0"}) == 15.0
    g.dec(3.0, labels={"worker": "0"})
    assert g.get(labels={"worker": "0"}) == 12.0


def test_histogram_distribution() -> None:
    """Test Histogram cumulative bucket distribution, sum, and sample count."""
    h = Histogram("task_lat", "Task latency", buckets=[0.01, 0.05, 0.1, 0.5])
    h.observe(0.008)
    h.observe(0.04)
    h.observe(0.08)

    data = h.get_all()[()]
    assert data["count"] == 3
    assert abs(data["sum"] - 0.128) < 1e-6
    buckets = data["bucket_counts"]
    assert buckets[0.01] == 1
    assert buckets[0.05] == 2
    assert buckets[0.1] == 3
    assert buckets[0.5] == 3


def test_prometheus_text_formatting_and_caching() -> None:
    """Test text exposition format compliance and cache latency."""
    reg = MetricsRegistry()
    c = reg.register_counter("http_requests_total", "Total requests")
    c.inc(5.0, labels={"code": "200"})
    g = reg.register_gauge("node_memory_bytes", "Memory")
    g.set(1024.0)

    text = format_prometheus_metrics(reg)
    assert "# HELP http_requests_total Total requests" in text
    assert "# TYPE http_requests_total counter" in text
    assert 'http_requests_total{code="200"} 5.0' in text
    assert "# TYPE node_memory_bytes gauge" in text
    assert "node_memory_bytes 1024.0" in text

    # Benchmark cached rendering
    t0 = time.perf_counter()
    for _ in range(100):
        cached = render_cached_prometheus_metrics(reg, cache_ttl=1.0)
        assert len(cached) > 0
    elapsed_ms = (time.perf_counter() - t0) * 1000.0 / 100.0
    assert elapsed_ms < 5.0  # sub-millisecond per call


def test_prometheus_http_server() -> None:
    """Test in-process HTTP metrics server on dynamic port."""
    reg = MetricsRegistry()
    init_factory_metrics(reg)
    server = PrometheusExporterServer(host="127.0.0.1", port=0, registry=reg)
    port = server.start()
    assert port > 0

    try:
        # Test /metrics
        url = f"http://127.0.0.1:{port}/metrics"
        with urllib.request.urlopen(url, timeout=2.0) as resp:
            assert resp.status == 200
            content_type = resp.headers.get("Content-Type", "")
            assert "text/plain" in content_type
            body = resp.read().decode("utf-8")
            assert "darkos_waves_dispatched_total" in body

        # Test /health
        health_url = f"http://127.0.0.1:{port}/health"
        with urllib.request.urlopen(health_url, timeout=2.0) as resp:
            assert resp.status == 200
            assert b"healthy" in resp.read()
    finally:
        server.stop()


def test_cockpit_telemetry_aggregator() -> None:
    """Test cockpit telemetry snapshot and formatting."""
    reg = MetricsRegistry()
    init_factory_metrics(reg)

    reg.register_counter("darkos_waves_dispatched_total").inc(2)
    tasks = reg.register_counter("darkos_wave_tasks_total")
    tasks.inc(5, labels={"status": "completed"})
    tasks.inc(1, labels={"status": "failed"})

    reg.register_gauge("darkos_swarm_active_workers").set(4)
    reg.register_gauge("darkos_raft_term").set(3)
    reg.register_gauge("darkos_raft_is_leader").set(1)

    lat = reg.register_histogram("darkos_task_execution_duration_seconds")
    lat.observe(0.05)
    lat.observe(0.07)

    agg = CockpitTelemetryAggregator(reg)
    snap = agg.get_snapshot()
    assert snap.waves_dispatched == 2
    assert snap.tasks_completed == 5
    assert snap.tasks_failed == 1
    assert snap.active_workers == 4
    assert snap.raft_term == 3
    assert snap.is_leader is True
    assert snap.total_task_count == 2
    assert snap.avg_task_duration_ms == 60.0

    line = agg.format_cockpit_line()
    assert "[TELEMETRY]" in line
    assert "Leader" in line
    assert "60.0ms" in line

    events = list(agg.stream_events(interval_seconds=0.01, max_events=2))
    assert len(events) == 2
    assert "data: {" in events[0]


def test_concurrent_metric_updates() -> None:
    """Test thread-safety of Counter and Gauge under parallel execution."""
    reg = MetricsRegistry()
    c = reg.register_counter("parallel_counter")
    g = reg.register_gauge("parallel_gauge")

    def worker() -> None:
        for _ in range(200):
            c.inc(1.0, labels={"thread": "worker"})
            g.inc(1.0)
            g.dec(1.0)

    threads = [threading.Thread(target=worker) for _ in range(5)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert c.get(labels={"thread": "worker"}) == 1000.0
    assert g.get() == 0.0
