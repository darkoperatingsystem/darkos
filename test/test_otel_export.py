"""Unit and integration tests for structured logging, OTLP export, and telemetry CLI."""

import argparse
import http.server
import io
import json
import threading
import urllib.request
from pathlib import Path
import pytest

from darkos.commands.telemetry import TelemetryCommand
from darkos.telemetry.otel_exporter import OTLPExporter, build_otlp_traces_payload
from darkos.telemetry.otel_logger import StructuredLogger, get_logger, reset_loggers
from darkos.telemetry.otel_models import Span, TraceContext
from darkos.telemetry.otel_tracer import SpanTracer, reset_tracer, set_tracer


def test_structured_logger_with_trace_correlation() -> None:
    """Test structured logging with ambient trace context injection and secret redaction."""
    stream = io.StringIO()
    logger = StructuredLogger(name="test_log", stream=stream, service_name="test_svc")

    # Log without active span
    rec1 = logger.info("Worker started", worker_id=42, secret_token="my-token")
    assert rec1["message"] == "Worker started"
    assert rec1["level"] == "INFO"
    assert rec1["attributes"]["worker_id"] == 42
    assert rec1["attributes"]["secret_token"] == "[REDACTED]"
    assert "trace_id" not in rec1

    # Log with active span
    tracer = SpanTracer()
    set_tracer(tracer)
    with tracer.start_span("exec_task") as span:
        rec2 = logger.error("Task failed", error_code=500)
        assert rec2["trace_id"] == span.context.trace_id
        assert rec2["span_id"] == span.context.span_id
        assert rec2["level"] == "ERROR"

    recent = logger.get_recent_logs()
    assert len(recent) == 2
    assert recent[1]["message"] == "Task failed"
    reset_tracer()


def test_otlp_traces_payload_format() -> None:
    """Test OTLP v1.0 resourceSpans formatting compliance."""
    ctx = TraceContext.generate()
    span = Span(name="test_op", context=ctx, attributes={"count": 10, "label": "alpha"})
    span.end()

    payload = build_otlp_traces_payload([span], service_name="custom_svc", service_version="2.0.0")
    assert "resourceSpans" in payload
    r_spans = payload["resourceSpans"][0]
    res_attrs = {a["key"]: a["value"]["stringValue"] for a in r_spans["resource"]["attributes"]}
    assert res_attrs["service.name"] == "custom_svc"
    assert res_attrs["service.version"] == "2.0.0"

    spans_list = r_spans["scopeSpans"][0]["spans"]
    assert len(spans_list) == 1
    assert spans_list[0]["name"] == "test_op"
    assert spans_list[0]["traceId"] == ctx.trace_id


def test_otlp_http_export_and_offline_spool(tmp_path: Path) -> None:
    """Test OTLP HTTP transmission and offline disk spooling with FIFO pruning."""
    received_requests: list[dict] = []
    received_auth: list[str] = []

    class MockOTLPHandler(http.server.BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            auth = self.headers.get("Authorization", "")
            received_auth.append(auth)
            content_len = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(content_len)
            received_requests.append(json.loads(body.decode("utf-8")))
            self.send_response(200)
            self.end_headers()

        def log_message(self, *args: object) -> None:
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), MockOTLPHandler)
    port = server.server_address[1]
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()

    try:
        ctx = TraceContext.generate()
        span = Span(name="net_span", context=ctx)
        span.end()

        # 1. Successful HTTP export
        exporter = OTLPExporter(
            endpoint=f"http://127.0.0.1:{port}",
            auth_token="bearer-12345",
            spool_dir=tmp_path / "spool",
        )
        res1 = exporter.export_spans([span])
        assert res1["status"] == "exported"
        assert len(received_requests) == 1
        assert received_auth[0] == "Bearer bearer-12345"

        # 2. Offline spooling when endpoint unreachable
        offline_exporter = OTLPExporter(
            endpoint="http://127.0.0.1:1",  # guaranteed offline
            spool_dir=tmp_path / "spool",
            max_spool_bytes=2000,  # budget allows ~2 files
            timeout_seconds=0.2,
        )
        res2 = offline_exporter.export_spans([span])
        assert res2["status"] == "spooled"
        spool_files = list((tmp_path / "spool").glob("*.json"))
        assert len(spool_files) >= 1

        # 3. FIFO pruning
        for _ in range(5):
            offline_exporter.export_spans([span])
        total_spool_size = sum(p.stat().st_size for p in (tmp_path / "spool").glob("*.json"))
        assert total_spool_size <= 2000

        # 4. Spool flushing to live server
        flush_exporter = OTLPExporter(
            endpoint=f"http://127.0.0.1:{port}",
            spool_dir=tmp_path / "spool",
        )
        flushed = flush_exporter.flush_spool()
        assert flushed >= 1
    finally:
        server.shutdown()
        server.server_close()


def test_telemetry_cli_commands(tmp_path: Path) -> None:
    """Test darkos telemetry CLI trace, metrics, and export actions."""
    cmd = TelemetryCommand()
    tracer = SpanTracer()
    set_tracer(tracer)

    with tracer.start_span("cli_span") as span:
        span.set_attribute("env", "test")

    # 1. trace action
    out_capture = io.StringIO()
    old_stdout = io.StringIO()
    args_trace = argparse.Namespace(
        telemetry_action="trace", trace_id=None, limit=10, json=True
    )
    ret_trace = cmd.execute(args_trace)
    assert ret_trace == 0

    # 2. metrics action
    args_metrics = argparse.Namespace(
        telemetry_action="metrics", json=True, serve=False, port=8000
    )
    ret_metrics = cmd.execute(args_metrics)
    assert ret_metrics == 0

    # 3. export to file
    out_file = tmp_path / "exported_traces.json"
    args_export = argparse.Namespace(
        telemetry_action="export",
        endpoint=None,
        output=out_file,
        token=None,
        flush_spool=False,
    )
    ret_export = cmd.execute(args_export)
    assert ret_export == 0
    assert out_file.exists()
    data = json.loads(out_file.read_text(encoding="utf-8"))
    assert "resourceSpans" in data
    reset_tracer()
