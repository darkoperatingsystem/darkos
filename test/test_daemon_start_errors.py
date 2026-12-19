"""Daemon start failures are clean CLI errors; socket path is confined like PID/log (R2-8, R2-10)."""

import argparse
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.commands.daemon import DaemonCommand
from darkos.daemon import cli as darkosd_cli
from darkos.daemon.config import DaemonConfig
from darkos.daemon.server import DarkOSDaemon


def _run_with_symlinked_log(tmp_path: Path) -> Path:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    victim = tmp_path / "victim.txt"
    victim.write_text("precious\n", encoding="utf-8")
    (run / "darkosd.log").symlink_to(victim)
    return run


def test_darkos_daemon_start_reports_error(tmp_path: Path, capsys) -> None:
    run = _run_with_symlinked_log(tmp_path)
    args = argparse.Namespace(daemon_action="start", run_dir=str(run), foreground=False)
    with patch("os.fork") as fork:
        assert DaemonCommand().execute(args) == 1
    fork.assert_not_called()
    assert "Error:" in capsys.readouterr().err


def test_darkosd_start_reports_error(tmp_path: Path, capsys) -> None:
    run = _run_with_symlinked_log(tmp_path)
    with patch("os.fork") as fork:
        assert darkosd_cli.main(["start", "--run-dir", str(run)]) == 1
    fork.assert_not_called()
    assert "Error:" in capsys.readouterr().err


def test_foreground_start_tightens_world_writable_run_dir(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    run.chmod(0o777)
    daemon = DarkOSDaemon(config=DaemonConfig(run_dir=run, foreground=True))
    with patch.object(daemon.ipc_server, "start"), patch.object(daemon, "_main_loop"):
        daemon.start()
    assert stat.S_IMODE(run.stat().st_mode) == 0o700


def test_socket_outside_run_dir_rejected(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="inside run_dir"):
        DaemonConfig(run_dir=tmp_path / "run", socket_path=tmp_path / "shared" / "d.sock")


def test_socket_symlink_not_resolved(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    victim = tmp_path / "authorized_keys"
    victim.write_text("key\n", encoding="utf-8")
    (run / "darkosd.sock").symlink_to(victim)
    cfg = DaemonConfig(run_dir=run)
    assert cfg.socket_path == run.resolve() / "darkosd.sock"
    custom = DaemonConfig(run_dir=run, socket_path=run / "darkosd.sock")
    assert custom.socket_path == run.resolve() / "darkosd.sock"
