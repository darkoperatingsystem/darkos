"""High-performance streaming Unix Domain Socket client for DarkOS daemon.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python, streaming AF_UNIX client, sub-10ms response latency,
timeout bounded with automatic reconnection.
"""

from __future__ import annotations

import socket
import time
from pathlib import Path
from typing import Any, Dict, Optional

from darkos.daemon.protocol import (
    IPCRequest,
    IPCResponse,
    IPCStatus,
    encode_frame,
    read_frame,
)


class DaemonNotRunningError(RuntimeError):
    """Raised when the daemon Unix socket is missing or refused."""


class DaemonIPCError(RuntimeError):
    """Raised when the daemon returns an error response."""


class IPCDaemonClient:
    """Client for synchronous IPC communication with running darkosd."""

    def __init__(
        self,
        socket_path: Optional[Path] = None,
        timeout: float = 5.0,
    ) -> None:
        if socket_path is None:
            self.socket_path = Path("~/.darkos/run/darkosd.sock").expanduser().resolve()
        else:
            self.socket_path = Path(socket_path).expanduser().resolve()
        self.timeout = timeout

    def connect(self) -> socket.socket:
        """Establish stream connection to daemon UDS socket.

        Raises:
            DaemonNotRunningError: If socket file is missing or connection refused.
        """
        if not self.socket_path.exists():
            raise DaemonNotRunningError(
                f"Daemon socket not found at {self.socket_path}. Is darkosd running?"
            )

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(str(self.socket_path))
            return sock
        except (ConnectionRefusedError, FileNotFoundError) as e:
            sock.close()
            raise DaemonNotRunningError(
                f"Cannot connect to daemon at {self.socket_path}: {e}"
            ) from e

    def send_request(
        self,
        command: str,
        payload: Optional[Dict[str, Any]] = None,
        timeout: Optional[float] = None,
    ) -> IPCResponse:
        """Send command request and await response frame.

        Args:
            command: Command name to dispatch.
            payload: Optional dictionary of arguments.
            timeout: Optional call-specific timeout in seconds.

        Returns:
            IPCResponse: Parsed response object.
        """
        req = IPCRequest(command=command, payload=payload or {})
        frame = encode_frame(req.to_dict())

        sock = self.connect()
        if timeout is not None:
            sock.settimeout(timeout)

        try:
            sock.sendall(frame)
            resp_dict = read_frame(sock)
            if resp_dict is None:
                raise ConnectionResetError("Empty response from daemon")
            return IPCResponse.from_dict(resp_dict)
        finally:
            try:
                sock.close()
            except OSError:
                pass

    def ping(self) -> Dict[str, Any]:
        """Send ping probe and measure client-to-server roundtrip latency."""
        t0 = time.time()
        resp = self.send_request("ping")
        rtt_ms = (time.time() - t0) * 1000.0
        if resp.status != IPCStatus.OK:
            raise DaemonIPCError(resp.error or "Ping failed")
        data = resp.data if isinstance(resp.data, dict) else {}
        data["rtt_ms"] = round(rtt_ms, 3)
        return data

    def get_health(self) -> Dict[str, Any]:
        """Query daemon health and runtime diagnostics."""
        resp = self.send_request("health")
        if resp.status != IPCStatus.OK:
            raise DaemonIPCError(resp.error or "Health check failed")
        return resp.data if isinstance(resp.data, dict) else {}

    def send_command(
        self,
        command: str,
        payload: Optional[Dict[str, Any]] = None,
    ) -> Any:
        """Execute arbitrary command on daemon, raising DaemonIPCError on failure."""
        resp = self.send_request(command, payload=payload)
        if resp.status != IPCStatus.OK:
            raise DaemonIPCError(resp.error or f"Command '{command}' failed")
        return resp.data
