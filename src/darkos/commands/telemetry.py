"""DarkOS CLI: Enterprise Telemetry, OpenTelemetry Traces & Prometheus Exporter."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..telemetry.otel_cockpit_stream import CockpitTelemetryAggregator
from ..telemetry.otel_exporter import OTLPExporter, build_otlp_traces_payload
from ..telemetry.otel_prometheus import (
    PrometheusExporterServer,
    format_prometheus_metrics,
    init_factory_metrics,
)
from ..telemetry.otel_tracer import get_tracer


class TelemetryCommand(BaseCommand):
    """Command managing distributed traces, Prometheus metrics, and OTLP export."""

    @property
    def name(self) -> str:
        return "telemetry"

    @property
    def help(self) -> str:
        return "Inspect distributed traces, Prometheus metrics, and export OTLP bundles"

    @property
    def aliases(self) -> List[str]:
        return ["otel", "traces"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        actions = parser.add_subparsers(dest="telemetry_action", help="Telemetry action to execute")

        # 1. trace
        tr_p = actions.add_parser("trace", help="Inspect buffered OpenTelemetry spans")
        tr_p.add_argument("--trace-id", type=str, default=None, help="Filter by trace ID")
        tr_p.add_argument("--limit", type=int, default=20, help="Number of spans to display")
        tr_p.add_argument("--json", action="store_true", help="Output spans as JSON")

        # 2. metrics
        met_p = actions.add_parser("metrics", help="Inspect Prometheus metrics or start exporter server")
        met_p.add_argument("--json", action="store_true", help="Output summary stats as JSON")
        met_p.add_argument("--serve", action="store_true", help="Start background Prometheus HTTP server")
        met_p.add_argument("--port", type=int, default=8000, help="Exporter HTTP port (default 8000)")

        # 3. export
        exp_p = actions.add_parser("export", help="Export trace bundles to file or OTLP collector")
        exp_p.add_argument("--endpoint", type=str, default=None, help="OTLP collector URL")
        exp_p.add_argument("--output", type=Path, default=None, help="Output JSON file path")
        exp_p.add_argument("--token", type=str, default=None, help="Authorization token")
        exp_p.add_argument("--flush-spool", action="store_true", help="Flush offline spooled files")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "telemetry_action", None)
        if action == "trace":
            return self._handle_trace(args)
        if action == "metrics":
            return self._handle_metrics(args)
        if action == "export":
            return self._handle_export(args)

        sys.stdout.write("Error: No telemetry action specified. Choose 'trace', 'metrics', or 'export'.\n")
        return 1

    def _handle_trace(self, args: argparse.Namespace) -> int:
        tracer = get_tracer()
        spans = tracer.get_spans()
        if args.trace_id:
            spans = [s for s in spans if s.context.trace_id == args.trace_id]

        limit = max(1, getattr(args, "limit", 20))
        target_spans = spans[-limit:]

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps([s.to_dict() for s in target_spans], indent=2) + "\n")
            return 0

        sys.stdout.write(f"=== DarkOS Distributed Spans ({len(target_spans)}/{len(spans)}) ===\n")
        for s in target_spans:
            parent = f"parent={s.parent_span_id[:8]}" if s.parent_span_id else "root"
            sys.stdout.write(
                f"[{s.status.name}] {s.name:<30} trace={s.context.trace_id[:8]} "
                f"span={s.context.span_id[:8]} {parent:<15} {s.duration_ms:.2f}ms\n"
            )
        return 0

    def _handle_metrics(self, args: argparse.Namespace) -> int:
        init_factory_metrics()
        if getattr(args, "serve", False):
            port = getattr(args, "port", 8000)
            server = PrometheusExporterServer(host="127.0.0.1", port=port)
            active_port = server.start()
            sys.stdout.write(f"Prometheus exporter running on http://127.0.0.1:{active_port}/metrics\n")
            return 0

        if getattr(args, "json", False):
            agg = CockpitTelemetryAggregator()
            sys.stdout.write(json.dumps(agg.get_snapshot().to_dict(), indent=2) + "\n")
            return 0

        sys.stdout.write(format_prometheus_metrics())
        return 0

    def _handle_export(self, args: argparse.Namespace) -> int:
        tracer = get_tracer()
        spans = tracer.get_spans()

        if getattr(args, "output", None):
            out_path: Path = args.output
            payload = build_otlp_traces_payload(spans)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            with open(out_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2)
            sys.stdout.write(f"Wrote {len(spans)} spans to {out_path}\n")
            return 0

        exporter = OTLPExporter(endpoint=args.endpoint, auth_token=args.token)
        if getattr(args, "flush_spool", False):
            flushed = exporter.flush_spool()
            sys.stdout.write(f"Flushed {flushed} spooled file(s)\n")

        res = exporter.export_spans(spans)
        sys.stdout.write(f"Export status: {res.get('status')} (count={res.get('count')})\n")
        return 0
