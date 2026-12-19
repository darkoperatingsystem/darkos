"""Unit and integration test suite for DarkOS system daemon core and systemd integration.

Standard 01 / Standard 05 / Standard 31 / Standard 49 compliance.
"""

import os
import socket
import stat
import threading
import time
from pathlib import Path
import pytest

from darkos.daemon.config import DaemonConfig
from darkos.daemon.server import DaemonState, DarkOSDaemon
from darkos.daemon.systemd import SystemdNotifier


def test_daemon_config_paths_and_permissions(tmp_path: Path) -> None:
    """Verify DaemonConfig path resolution and directory security permissions."""
    run_dir = tmp_path / "run"
    config = DaemonConfig(run_dir=run_dir)
    assert config.pid_file == run_dir / "darkosd.pid"
    assert config.socket_path == run_dir / "darkosd.sock"
    assert config.log_file == run_dir / "darkosd.log"

    config.ensure_secure_dirs()
    assert run_dir.exists()
    mode = stat.S_IMODE(run_dir.stat().st_mode)
    assert mode == 0o700


def test_systemd_notifier_disabled() -> None:
    """Verify SystemdNotifier returns false and noops when unconfigured."""
    notifier = SystemdNotifier(notify_socket=None)
    assert notifier.is_enabled is False
    assert notifier.notify_ready() is False
    assert notifier.start_watchdog_thread() is None


def test_systemd_notifier_with_mock_socket(tmp_path: Path) -> None:
    """Verify systemd sd_notify datagram transmission over AF_UNIX socket."""
    sock_path = str(tmp_path / "notify.sock")
    server_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server_sock.bind(sock_path)
    server_sock.settimeout(2.0)

    try:
        notifier = SystemdNotifier(notify_socket=sock_path)
        assert notifier.is_enabled is True
        assert notifier.notify_ready() is True
        data, _ = server_sock.recvfrom(1024)
        assert data == b"READY=1\n"

        assert notifier.notify_reloading() is True
        data, _ = server_sock.recvfrom(1024)
        assert data == b"RELOADING=1\n"

        assert notifier.notify_watchdog() is True
        data, _ = server_sock.recvfrom(1024)
        assert data == b"WATCHDOG=1\n"

        assert notifier.notify_stopping() is True
        data, _ = server_sock.recvfrom(1024)
        assert data == b"STOPPING=1\n"
    finally:
        server_sock.close()


def test_systemd_watchdog_thread(tmp_path: Path) -> None:
    """Verify automated watchdog background thread emits periodic heartbeats."""
    sock_path = str(tmp_path / "watchdog.sock")
    server_sock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
    server_sock.bind(sock_path)
    server_sock.settimeout(2.0)

    try:
        notifier = SystemdNotifier(notify_socket=sock_path)
        t = notifier.start_watchdog_thread(interval_sec=0.05)
        assert t is not None
        assert t.is_alive()

        # Receive at least 2 watchdog heartbeats
        data1, _ = server_sock.recvfrom(1024)
        assert data1 == b"WATCHDOG=1\n"
        data2, _ = server_sock.recvfrom(1024)
        assert data2 == b"WATCHDOG=1\n"

        notifier.stop_watchdog()
        assert not t.is_alive()
    finally:
        server_sock.close()


def test_daemon_pid_lock_acquisition_and_collision(tmp_path: Path) -> None:
    """Verify PID locking prevents duplicate daemon instances."""
    run_dir = tmp_path / "run"
    config = DaemonConfig(run_dir=run_dir)
    daemon1 = DarkOSDaemon(config=config)

    assert daemon1.acquire_pid_lock() is True
    assert config.pid_file.exists()
    pid_content = config.pid_file.read_text().strip()
    assert pid_content == str(os.getpid())

    # Second instance must fail to acquire lock
    daemon2 = DarkOSDaemon(config=config)
    with pytest.raises(RuntimeError, match="Daemon already running"):
        daemon2.acquire_pid_lock()

    daemon1.release_pid_lock()
    assert not config.pid_file.exists()

    # Now second instance should succeed
    assert daemon2.acquire_pid_lock() is True
    daemon2.release_pid_lock()


def test_daemon_lifecycle_and_status(tmp_path: Path) -> None:
    """Verify in-process daemon start, status query, and clean termination."""
    run_dir = tmp_path / "run"
    config = DaemonConfig(run_dir=run_dir, foreground=True)
    daemon = DarkOSDaemon(config=config)

    reload_called = False

    def on_reload() -> None:
        nonlocal reload_called
        reload_called = True

    daemon.on_reload(on_reload)

    # Run daemon loop in background thread
    t = threading.Thread(target=daemon.start, kwargs={"foreground": True}, daemon=True)
    t.start()

    # Wait for running state
    for _ in range(50):
        if daemon.state == DaemonState.RUNNING:
            break
        time.sleep(0.05)

    assert daemon.state == DaemonState.RUNNING
    status = DarkOSDaemon.get_status(config)
    assert status["running"] is True
    assert status["pid"] == os.getpid()

    # Trigger reload
    daemon._reload_requested = True
    for _ in range(50):
        if reload_called:
            break
        time.sleep(0.05)
    assert reload_called is True
    assert daemon.state == DaemonState.RUNNING

    # Trigger shutdown
    daemon._stop_requested = True
    t.join(timeout=3.0)
    assert daemon.state == DaemonState.STOPPED
    assert not config.pid_file.exists()


def test_daemon_stop_missing_instance(tmp_path: Path) -> None:
    """Verify stop_running_instance gracefully returns False when not running."""
    config = DaemonConfig(run_dir=tmp_path / "run")
    assert DarkOSDaemon.stop_running_instance(config) is False
