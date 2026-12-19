"""OTLP v1.0 HTTP JSON telemetry exporter with offline disk spooling and FIFO pruning."""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Optional

from .otel_models import Span
from darkos.state_paths import darkos_paths


def build_otlp_traces_payload(
    spans: list[Span],
    service_name: str = "darkos",
    service_version: str = "1.52.0",
) -> dict[str, Any]:
    """Format span collection into standard OTLP v1.0 JSON export structure."""
    return {
        "resourceSpans": [
            {
                "resource": {
                    "attributes": [
                        {"key": "service.name", "value": {"stringValue": service_name}},
                        {"key": "service.version", "value": {"stringValue": service_version}},
                    ]
                },
                "scopeSpans": [
                    {
                        "scope": {"name": "darkos.control"},
                        "spans": [s.to_otlp_dict() for s in spans],
                    }
                ],
            }
        ]
    }


class OTLPExporter:
    """Exports traces via OTLP/HTTP with token auth and local disk spool fallback."""

    def __init__(
        self,
        endpoint: Optional[str] = None,
        auth_token: Optional[str] = None,
        spool_dir: Optional[Path] = None,
        max_spool_bytes: int = 50 * 1024 * 1024,
        timeout_seconds: float = 2.0,
    ) -> None:
        self.endpoint = endpoint.rstrip("/") if endpoint else None
        self.auth_token = auth_token
        self.spool_dir = (
            spool_dir
            if spool_dir is not None
            else darkos_paths().telemetry_spool
        )
        self.max_spool_bytes = max_spool_bytes
        self.timeout_seconds = timeout_seconds

    def export_spans(
        self,
        spans: list[Span],
        service_name: str = "darkos",
        service_version: str = "1.52.0",
    ) -> dict[str, Any]:
        """Export spans to remote collector or spool locally on failure."""
        if not spans:
            return {"status": "empty", "count": 0}

        payload = build_otlp_traces_payload(spans, service_name, service_version)

        if self.endpoint:
            url = (
                self.endpoint
                if self.endpoint.endswith("/v1/traces")
                else f"{self.endpoint}/v1/traces"
            )
            data = json.dumps(payload).encode("utf-8")
            headers = {"Content-Type": "application/json"}
            if self.auth_token:
                headers["Authorization"] = f"Bearer {self.auth_token}"

            req = urllib.request.Request(url, data=data, headers=headers, method="POST")
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                    if resp.status in (200, 201, 202):
                        return {
                            "status": "exported",
                            "count": len(spans),
                            "endpoint": url,
                        }
            except (urllib.error.URLError, TimeoutError, OSError):
                pass  # Fall through to offline local spooling

        return self._spool_payload(payload, len(spans))

    def _spool_payload(self, payload: dict[str, Any], count: int) -> dict[str, Any]:
        """Spool JSON payload to disk and apply FIFO cap."""
        self.spool_dir.mkdir(parents=True, exist_ok=True)
        fname = f"traces_{int(time.time()*1000)}_{uuid.uuid4().hex[:8]}.json"
        target_path = self.spool_dir / fname
        with open(target_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)

        self._prune_spool()
        return {"status": "spooled", "count": count, "path": str(target_path)}

    def _prune_spool(self) -> int:
        """Prune oldest spool files if total directory size exceeds limit."""
        if not self.spool_dir.exists():
            return 0

        files = sorted(
            [p for p in self.spool_dir.glob("*.json") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
        )
        total_size = sum(p.stat().st_size for p in files)
        pruned = 0

        while total_size > self.max_spool_bytes and files:
            oldest = files.pop(0)
            sz = oldest.stat().st_size
            try:
                oldest.unlink()
                total_size -= sz
                pruned += 1
            except OSError:
                pass

        return pruned

    def flush_spool(self) -> int:
        """Attempt to flush spooled files to active upstream endpoint."""
        if not self.endpoint or not self.spool_dir.exists():
            return 0

        files = sorted(
            [p for p in self.spool_dir.glob("*.json") if p.is_file()],
            key=lambda p: p.stat().st_mtime,
        )
        flushed = 0

        for fpath in files:
            try:
                with open(fpath, "r", encoding="utf-8") as f:
                    payload = json.load(f)
                url = (
                    self.endpoint
                    if self.endpoint.endswith("/v1/traces")
                    else f"{self.endpoint}/v1/traces"
                )
                data = json.dumps(payload).encode("utf-8")
                headers = {"Content-Type": "application/json"}
                if self.auth_token:
                    headers["Authorization"] = f"Bearer {self.auth_token}"

                req = urllib.request.Request(url, data=data, headers=headers, method="POST")
                with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                    if resp.status in (200, 201, 202):
                        fpath.unlink(missing_ok=True)
                        flushed += 1
                    else:
                        break
            except (urllib.error.URLError, TimeoutError, OSError):
                break

        return flushed
