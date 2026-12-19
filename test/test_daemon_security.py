"""Security and path validation test suite for DarkOS system daemon (CWE-022, CWE-434)."""

import os
import signal
import stat
from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.daemon.config import DaemonConfig
from darkos.daemon.paths import secure_file_path
from darkos.daemon.server import DarkOSDaemon


def test_validate_file_path_none_raises() -> None:
    """Verifies that validating a None path raises ValueError."""
    with pytest.raises(ValueError, match="Target file path cannot be None"):
        secure_file_path(None)


def test_validate_file_path_creates_secure_parent(tmp_path: Path) -> None:
    """Verifies non-existent parent directory is created with 0o700 permissions."""
    deep_dir = tmp_path / "deep" / "secure" / "dir"
    target_file = deep_dir / "test.pid"
    resolved = secure_file_path(target_file)

    assert resolved == target_file.resolve()
    assert deep_dir.exists()
    mode = stat.S_IMODE(deep_dir.stat().st_mode)
    assert mode == 0o700


def test_validate_file_path_world_writable_rejected(tmp_path: Path) -> None:
    """Verifies world-writable parent directories are rejected with PermissionError."""
    insecure_dir = tmp_path / "insecure"
    insecure_dir.mkdir(mode=0o777)
    # Ensure umask did not strip world-writable bit
    insecure_dir.chmod(0o777)

    target_file = insecure_dir / "test.pid"
    with pytest.raises(PermissionError, match="world-writable"):
        secure_file_path(target_file)


@pytest.mark.parametrize("name", ["pid_file", "log_file"])
def test_file_outside_run_dir_rejected(tmp_path: Path, name: str) -> None:
    """Finding 5: PID and log files must live directly inside run_dir."""
    with pytest.raises(ValueError, match="inside run_dir"):
        DaemonConfig(run_dir=tmp_path / "run", **{name: tmp_path / "elsewhere" / "x"})


def test_file_in_symlinked_alias_of_run_dir_accepted(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    alias = tmp_path / "alias"
    alias.symlink_to(run)
    cfg = DaemonConfig(run_dir=run, pid_file=alias / "d.pid", log_file=alias / "d.log")
    assert cfg.pid_file == run.resolve() / "d.pid"


def test_pid_file_content_is_strictly_integer(tmp_path: Path) -> None:
    """Verifies that the lockfile content is strictly integer PID."""
    secure_dir = tmp_path / "secure_run"
    config = DaemonConfig(
        run_dir=secure_dir,
        pid_file=secure_dir / "daemon.pid",
    )
    daemon = DarkOSDaemon(config=config)

    try:
        assert daemon.acquire_pid_lock() is True
        content = config.pid_file.read_text(encoding="utf-8")
        assert content.strip().isdigit()
        assert int(content.strip()) == os.getpid()
    finally:
        daemon.release_pid_lock()


def _victim(tmp_path: Path) -> Path:
    victim = tmp_path / "victim.txt"
    victim.write_text("precious\n", encoding="utf-8")
    return victim


def test_symlinked_pid_file_in_world_writable_dir_rejected(tmp_path: Path) -> None:
    """A symlink planted in a world-writable dir must not redirect the PID write."""
    victim = _victim(tmp_path)
    ww = tmp_path / "ww"
    ww.mkdir()
    ww.chmod(0o777)
    link = ww / "darkosd.pid"
    link.symlink_to(victim)

    with pytest.raises(ValueError, match="inside run_dir"):
        DaemonConfig(run_dir=tmp_path / "safe_run", pid_file=link)
    assert victim.read_text(encoding="utf-8") == "precious\n"
    assert link.is_symlink()


def test_symlinked_pid_file_in_secure_dir_rejected(tmp_path: Path) -> None:
    """Even in a secure parent, an existing symlink target is refused."""
    victim = _victim(tmp_path)
    secure = tmp_path / "run"
    secure.mkdir(mode=0o700)
    link = secure / "darkosd.pid"
    link.symlink_to(victim)

    daemon = DarkOSDaemon(config=DaemonConfig(run_dir=secure, pid_file=link))
    with pytest.raises(PermissionError, match="symlink"):
        daemon.acquire_pid_lock()
    assert victim.read_text(encoding="utf-8") == "precious\n"


def test_symlinked_log_file_rejected(tmp_path: Path) -> None:
    """daemonize() validates log_file with the same helper."""
    victim = _victim(tmp_path)
    secure = tmp_path / "run"
    secure.mkdir(mode=0o700)
    link = secure / "darkosd.log"
    link.symlink_to(victim)
    with pytest.raises(PermissionError, match="symlink"):
        secure_file_path(link)


def test_config_does_not_resolve_pid_symlink(tmp_path: Path) -> None:
    """DaemonConfig must keep the symlink path itself, not its target."""
    victim = _victim(tmp_path)
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    link = run / "darkosd.pid"
    link.symlink_to(victim)
    cfg = DaemonConfig(run_dir=run, pid_file=link, log_file=link)
    assert cfg.pid_file == run.resolve() / "darkosd.pid"
    assert cfg.log_file == run.resolve() / "darkosd.pid"


def test_open_no_follow_refuses_symlink(tmp_path: Path) -> None:
    """The open itself refuses a symlink that races in after validation."""
    from darkos.daemon.paths import open_no_follow

    victim = _victim(tmp_path)
    link = tmp_path / "late.pid"
    link.symlink_to(victim)
    with pytest.raises(OSError):
        open_no_follow(link, os.O_RDWR | os.O_CREAT)
    assert victim.read_text(encoding="utf-8") == "precious\n"


def test_start_validates_log_path_before_forking(tmp_path: Path) -> None:
    """A bad log path must fail in the invoking process, not silently in the grandchild."""
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    (run / "darkosd.log").symlink_to(_victim(tmp_path))
    daemon = DarkOSDaemon(config=DaemonConfig(run_dir=run, foreground=False))
    with patch("os.fork") as fork, pytest.raises(PermissionError, match="symlink"):
        daemon.start()
    fork.assert_not_called()


def _secure_cfg(tmp_path: Path, **kw) -> DaemonConfig:
    run = tmp_path / "run"
    run.mkdir(mode=0o700)
    cfg = DaemonConfig(run_dir=run, **kw)
    cfg.pid_file.write_text("424242\n", encoding="utf-8")
    return cfg


def test_stop_waits_for_exit_after_sigkill(tmp_path: Path, monkeypatch) -> None:
    cfg = _secure_cfg(tmp_path, shutdown_timeout_sec=0.1)
    state = {"killed": False, "probes": 0}

    def fake_kill(pid: int, sig: int) -> None:
        assert pid == 424242
        if sig == signal.SIGKILL:
            state["killed"] = True
        elif sig == 0 and state["killed"]:
            state["probes"] += 1
            if state["probes"] >= 3:
                raise ProcessLookupError

    monkeypatch.setattr(os, "kill", fake_kill)
    assert DarkOSDaemon.stop_running_instance(cfg) is True
    assert state["probes"] == 3


def test_stop_reports_failure_if_process_survives_sigkill(tmp_path: Path, monkeypatch) -> None:
    import darkos.daemon.server as server_mod

    cfg = _secure_cfg(tmp_path, shutdown_timeout_sec=0.1)
    monkeypatch.setattr(server_mod, "SIGKILL_REAP_TIMEOUT_SEC", 0.1, raising=False)
    monkeypatch.setattr(os, "kill", lambda pid, sig: None)
    assert DarkOSDaemon.stop_running_instance(cfg) is False


def _eperm(pid: int, sig: int) -> None:
    raise PermissionError(1, "Operation not permitted")


def test_status_treats_eperm_as_stale(tmp_path: Path, monkeypatch) -> None:
    """R2-3: the daemon runs as the run_dir owner, so EPERM means the PID was reused."""
    cfg = _secure_cfg(tmp_path)
    monkeypatch.setattr(os, "kill", _eperm)
    st = DarkOSDaemon.get_status(cfg)
    assert st["running"] is False
    assert st["pid"] is None


def test_darkosd_reload_sighup_failure_is_clean(tmp_path: Path, monkeypatch, capsys) -> None:
    from darkos.daemon import cli as darkosd_cli

    monkeypatch.setattr(DarkOSDaemon, "get_status", classmethod(lambda cls, cfg=None: {"running": True, "pid": 424242}))
    monkeypatch.setattr(os, "kill", _eperm)
    assert darkosd_cli.main(["reload"]) == 1
    assert "Error:" in capsys.readouterr().err


def test_status_with_unreadable_pid_file_is_not_running(tmp_path: Path, monkeypatch) -> None:
    """A PermissionError reading the PID file must not crash status (no unbound pid)."""
    cfg = _secure_cfg(tmp_path)

    def denied(self, *a, **k):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_text", denied)
    st = DarkOSDaemon.get_status(cfg)
    assert st["running"] is False
    assert st["pid"] is None
