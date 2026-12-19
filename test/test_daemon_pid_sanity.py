"""Daemon PID-file sanity: never signal 0, negative or out-of-range PIDs (round-2 R2-2, R2-4, R2-14)."""

import os
from pathlib import Path

import pytest

from darkos.daemon.config import DaemonConfig
from darkos.daemon.process import parse_pid, wait_for_exit
from darkos.daemon.server import DarkOSDaemon

BAD_PIDS = ["0", "-1", "-42", "99999999999999999999", "abc", ""]


def _cfg(tmp_path: Path, text: str) -> DaemonConfig:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    cfg = DaemonConfig(run_dir=run, shutdown_timeout_sec=0.1)
    cfg.pid_file.write_text(text + "\n", encoding="utf-8")
    return cfg


@pytest.mark.parametrize("text", BAD_PIDS)
def test_parse_pid_rejects_bad_values(text: str) -> None:
    assert parse_pid(text) is None


def test_parse_pid_accepts_real_pid() -> None:
    assert parse_pid(f" {os.getpid()}\n") == os.getpid()


@pytest.mark.parametrize("text", BAD_PIDS)
def test_status_with_bad_pid_is_not_running(tmp_path: Path, monkeypatch, text: str) -> None:
    monkeypatch.setattr(os, "kill", lambda *a: pytest.fail("os.kill must not be called"))
    st = DarkOSDaemon.get_status(_cfg(tmp_path, text))
    assert st["running"] is False and st["pid"] is None


@pytest.mark.parametrize("text", BAD_PIDS)
def test_stop_with_bad_pid_signals_nothing(tmp_path: Path, monkeypatch, text: str) -> None:
    monkeypatch.setattr(os, "kill", lambda *a: pytest.fail("os.kill must not be called"))
    assert DarkOSDaemon.stop_running_instance(_cfg(tmp_path, text)) is False


def test_wait_for_exit_uses_monotonic_clock(monkeypatch) -> None:
    import darkos.daemon.process as proc

    monkeypatch.setattr(proc.time, "time", lambda: pytest.fail("wall clock used for deadline"))
    monkeypatch.setattr(proc, "is_alive", lambda pid: False)
    assert wait_for_exit(424242, 0.1) is True
