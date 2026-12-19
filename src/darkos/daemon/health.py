"""Cloud-native container health probe and diagnostics HTTP server.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python standard library http.server, Kubernetes liveness/readiness
probes (/healthz, /readyz, /statusz), non-blocking daemon thread.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, HTTPServer
import threading
from typing import Any, Callable, Dict, Optional


class _HealthHandler(BaseHTTPRequestHandler):
    """HTTP request handler for Kubernetes health and readiness probes."""

    server: DaemonHealthServer  # Type annotation for parent server reference

    def do_GET(self) -> None:
        """Route incoming health probe requests."""
        if self.path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.end_headers()
            self.wfile.write(b"OK\n")

        elif self.path == "/readyz":
            is_ready = self.server.ready_fn() if self.server.ready_fn else True
            if is_ready:
                self.send_response(200)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"READY\n")
            else:
                self.send_response(503)
                self.send_header("Content-Type", "text/plain")
                self.end_headers()
                self.wfile.write(b"NOT READY\n")

        elif self.path == "/statusz":
            status_data = self.server.status_fn() if self.server.status_fn else {"status": "ok"}
            body = json.dumps(status_data, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)

        else:
            self.send_response(404)
            self.end_headers()

    def log_message(self, format: str, *args: Any) -> None:
        """Silence standard request logging."""
        pass


class DaemonHealthServer:
    """Threaded in-process HTTP server for container health probes."""

    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 8080,
        ready_fn: Optional[Callable[[], bool]] = None,
        status_fn: Optional[Callable[[], Dict[str, Any]]] = None,
    ) -> None:
        self.host = host
        self.port = port
        self.ready_fn = ready_fn
        self.status_fn = status_fn
        self._httpd: Optional[HTTPServer] = None
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        """Start health probe server on a background daemon thread."""
        server = HTTPServer((self.host, self.port), _HealthHandler)
        server.ready_fn = self.ready_fn  # type: ignore[attr-defined]
        server.status_fn = self.status_fn  # type: ignore[attr-defined]
        self._httpd = server

        self._thread = threading.Thread(
            target=server.serve_forever,
            name="darkosd-health-server",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        """Shut down HTTP server and terminate background thread."""
        if self._httpd:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
            self._thread = None
