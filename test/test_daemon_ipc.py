"""Unit and integration test suite for DarkOS daemon UDS IPC protocol and client/server.

Standard 01 / Standard 05 / Standard 31 / Standard 49 compliance.
"""

import argparse
import socket
import threading
import time
from pathlib import Path
import pytest

from darkos.commands.daemon import DaemonCommand
from darkos.daemon.config import DaemonConfig
from darkos.daemon.ipc_client import (
    DaemonIPCError,
    DaemonNotRunningError,
    IPCDaemonClient,
)
from darkos.daemon.ipc_server import IPCDaemonServer
from darkos.daemon.protocol import (
    IPCRequest,
    IPCResponse,
    IPCStatus,
    encode_frame,
    read_frame,
)


def test_ipc_framing_codec() -> None:
    """Verify 4-byte length prefix encoding and stream decoding."""
    s1, s2 = socket.socketpair()
    try:
        sample = {"msg": "hello", "count": 42, "data": [1, 2, 3]}
        raw = encode_frame(sample)
        assert len(raw) > 4
        s1.sendall(raw)

        decoded = read_frame(s2)
        assert decoded == sample
    finally:
        s1.close()
        s2.close()


def test_ipc_framing_oversized_payload() -> None:
    """Verify payload size ceiling enforcement rejects oversized frames."""
    with pytest.raises(ValueError, match="exceeds ceiling"):
        encode_frame({"large": "x" * 200}, max_bytes=50)

    s1, s2 = socket.socketpair()
    try:
        raw = encode_frame({"msg": "test"})
        s1.sendall(raw)
        with pytest.raises(ValueError, match="exceeds ceiling"):
            read_frame(s2, max_bytes=5)
    finally:
        s1.close()
        s2.close()


def test_ipc_server_client_roundtrip(tmp_path: Path) -> None:
    """Verify streaming UDS client-server roundtrip and ping latency."""
    sock_path = tmp_path / "test.sock"
    server = IPCDaemonServer(socket_path=sock_path)
    server.start()

    try:
        client = IPCDaemonClient(socket_path=sock_path)
        ping_res = client.ping()
        assert ping_res["pong"] is True
        assert ping_res["rtt_ms"] >= 0.0

        health = client.get_health()
        assert health["status"] == "healthy"
        assert "uptime_sec" in health
    finally:
        server.stop()


def test_ipc_custom_command_registration(tmp_path: Path) -> None:
    """Verify custom command registration, execution, and error handling."""
    sock_path = tmp_path / "test.sock"
    server = IPCDaemonServer(socket_path=sock_path)
    server.register_handler("compute", lambda p: p["x"] * p["y"])
    server.register_handler("fail", lambda _p: (_ for _ in ()).throw(ValueError("boom")))
    server.start()

    try:
        client = IPCDaemonClient(socket_path=sock_path)
        ans = client.send_command("compute", {"x": 6, "y": 7})
        assert ans == 42

        with pytest.raises(DaemonIPCError, match="Unknown command"):
            client.send_command("nonexistent")

        with pytest.raises(DaemonIPCError, match="boom"):
            client.send_command("fail")
    finally:
        server.stop()


def test_ipc_daemon_not_running(tmp_path: Path) -> None:
    """Verify clean DaemonNotRunningError when socket is absent."""
    client = IPCDaemonClient(socket_path=tmp_path / "missing.sock")
    with pytest.raises(DaemonNotRunningError):
        client.ping()


def test_ipc_concurrent_clients(tmp_path: Path) -> None:
    """Verify UDS server handles concurrent client streams without dropping frames."""
    sock_path = tmp_path / "test.sock"
    server = IPCDaemonServer(socket_path=sock_path)
    server.register_handler("echo", lambda p: p["val"])
    server.start()

    errors = []

    def _worker(idx: int) -> None:
        try:
            client = IPCDaemonClient(socket_path=sock_path)
            for _ in range(5):
                val = client.send_command("echo", {"val": idx})
                if val != idx:
                    errors.append(f"Expected {idx}, got {val}")
        except Exception as e:
            errors.append(str(e))

    threads = [threading.Thread(target=_worker, args=(i,)) for i in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=3.0)

    server.stop()
    assert errors == []


def test_daemon_command_cli_ping_and_status(tmp_path: Path) -> None:
    """Verify darkos daemon CLI command execution against running server."""
    run_dir = tmp_path / "run"
    sock_path = run_dir / "darkosd.sock"
    config = DaemonConfig(run_dir=run_dir, socket_path=sock_path)
    server = IPCDaemonServer(socket_path=sock_path)
    server.start()

    cmd = DaemonCommand()
    try:
        # Ping action
        args_ping = argparse.Namespace(
            daemon_action="ping",
            socket=str(sock_path),
            run_dir=str(run_dir),
        )
        assert cmd.execute(args_ping) == 0

        # Exec action
        args_exec = argparse.Namespace(
            daemon_action="exec",
            cmd="ping",
            payload="{}",
            socket=str(sock_path),
            run_dir=str(run_dir),
        )
        assert cmd.execute(args_exec) == 0
    finally:
        server.stop()
