"""Background start reports the daemon's real outcome to the invoking process (round-2 R2-9)."""

import os
from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.daemon.config import DaemonConfig
from darkos.daemon.readiness import notify_parent, wait_for_ready
from darkos.daemon.server import DarkOSDaemon


def _pipe_with(data: bytes) -> int:
    r, w = os.pipe()
    os.write(w, data)
    os.close(w)
    return r


def test_ready_message_exits_0() -> None:
    assert wait_for_ready(_pipe_with(b"READY\n"), timeout=1.0) == 0


def test_error_message_exits_1(capsys) -> None:
    assert wait_for_ready(_pipe_with(b"ERR:Daemon already running with PID 7\n"), timeout=1.0) == 1
    assert "Daemon already running with PID 7" in capsys.readouterr().err


def test_eof_without_message_exits_1(capsys) -> None:
    assert wait_for_ready(_pipe_with(b""), timeout=1.0) == 1
    assert "log" in capsys.readouterr().err


def test_timeout_exits_1(capsys) -> None:
    r, w = os.pipe()
    try:
        assert wait_for_ready(r, timeout=0.1) == 1
        assert "did not report" in capsys.readouterr().err
    finally:
        os.close(w)


def test_notify_parent_none_is_noop() -> None:
    notify_parent(None, "READY")


def _daemon(tmp_path: Path) -> DarkOSDaemon:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    return DarkOSDaemon(config=DaemonConfig(run_dir=run, foreground=False))


def test_start_reports_ready_after_lock_and_ipc(tmp_path: Path) -> None:
    daemon = _daemon(tmp_path)
    r, w = os.pipe()
    with patch.object(daemon, "daemonize", return_value=w), patch.object(daemon.ipc_server, "start"), \
            patch.object(daemon, "_main_loop"):
        daemon.start()
    assert os.read(r, 100) == b"READY\n"


def test_start_reports_lock_failure(tmp_path: Path) -> None:
    daemon = _daemon(tmp_path)
    r, w = os.pipe()
    boom = RuntimeError("Daemon already running with PID 7 (lock held)")
    with patch.object(daemon, "daemonize", return_value=w), patch.object(daemon, "acquire_pid_lock", side_effect=boom):
        with pytest.raises(RuntimeError):
            daemon.start()
    assert os.read(r, 100) == b"ERR:Daemon already running with PID 7 (lock held)\n"


def test_daemonize_parent_exits_with_child_outcome(tmp_path: Path, capsys) -> None:
    daemon = _daemon(tmp_path)
    r, w = os.pipe()
    os.write(w, b"ERR:bind failed\n")
    with patch("os.pipe", return_value=(r, w)), patch("os.fork", return_value=4242):
        with pytest.raises(SystemExit) as info:
            daemon.daemonize()
    assert info.value.code == 1
    assert "bind failed" in capsys.readouterr().err


def _darkosd(*argv: str):
    import subprocess
    import sys

    code = "import sys; from darkos.daemon.cli import main; sys.exit(main(sys.argv[1:]))"
    return subprocess.run([sys.executable, "-c", code, *argv], capture_output=True, text=True, timeout=60)


def test_background_start_end_to_end(tmp_path: Path) -> None:
    """Real double-fork: start exits 0 only when up; a second start reports the held lock."""
    run = str(tmp_path / "run")
    first = _darkosd("start", "--run-dir", run)
    try:
        assert first.returncode == 0, first.stderr
        assert (tmp_path / "run" / "darkosd.sock").exists()
        second = _darkosd("start", "--run-dir", run)
        assert second.returncode == 1
        assert "already running" in second.stderr
    finally:
        _darkosd("stop", "--run-dir", run)
    assert not (tmp_path / "run" / "darkosd.pid").exists()
