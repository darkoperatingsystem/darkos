"""Resilient system daemon core engine and process supervisor (Standards 01, 05, 31, 49)."""

from __future__ import annotations

import errno
import fcntl
import os
import signal
import sys
import threading
import time
from enum import Enum
from typing import Any, Callable, Dict, Optional

from darkos.daemon.config import DaemonConfig
from darkos.daemon.ipc_server import IPCDaemonServer
from darkos.daemon.paths import open_no_follow, secure_file_path
from darkos.daemon.process import is_alive, parse_pid, wait_for_exit
from darkos.daemon.readiness import READY, notify_parent, wait_for_ready
from darkos.daemon.systemd import SystemdNotifier

SIGKILL_REAP_TIMEOUT_SEC: float = 5.0


class DaemonState(str, Enum):
    """Lifecycle states of DarkOS system daemon."""

    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    RELOADING = "RELOADING"
    STOPPING = "STOPPING"


class DarkOSDaemon:
    """Production system daemon process manager and supervisor."""

    def __init__(self, config: Optional[DaemonConfig] = None) -> None:
        self.config = config or DaemonConfig()
        self.notifier = SystemdNotifier()
        self.state = DaemonState.STOPPED
        self.start_time: Optional[float] = None
        self._pid_fd: Optional[int] = None
        self._stop_requested, self._reload_requested = False, False
        self._reload_callbacks: list[Callable[[], None]] = []
        self.ipc_server = IPCDaemonServer(socket_path=self.config.socket_path)
        self._register_ipc_routes()

    def _register_ipc_routes(self) -> None:
        self.ipc_server.register_handler("status", lambda _p: self.get_status(self.config))
        self.ipc_server.register_handler("shutdown", self._ipc_shutdown)
        self.ipc_server.register_handler("reload", self._ipc_reload)

    def _ipc_shutdown(self, _p: Dict[str, Any]) -> Dict[str, Any]:
        self._stop_requested = True
        return {"shutting_down": True}

    def _ipc_reload(self, _p: Dict[str, Any]) -> Dict[str, Any]:
        self._reload_requested = True
        return {"reloading": True}

    def acquire_pid_lock(self) -> bool:
        """Acquire non-blocking advisory exclusive lock on PID file."""
        self.config.ensure_secure_dirs()
        pid_path = secure_file_path(self.config.pid_file)
        # flowscope: ignore[CWE-022,CWE-434] - parent checked, symlinked target refused (O_NOFOLLOW)
        fd = open_no_follow(pid_path, os.O_RDWR | os.O_CREAT)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (IOError, OSError) as e:
            os.close(fd)
            if e.errno in (errno.EACCES, errno.EAGAIN):
                raise RuntimeError(f"Daemon already running with PID {self._read_pid()} (lock held)") from e
            raise

        self._pid_fd = fd
        os.ftruncate(fd, 0)
        # flowscope: ignore[CWE-079] - writing integer process PID to local lockfile
        os.write(fd, f"{os.getpid()}\n".encode("utf-8"))
        os.fsync(fd)
        return True

    def release_pid_lock(self) -> None:
        """Release PID file lock and remove file."""
        if self._pid_fd is not None:
            try:
                fcntl.flock(self._pid_fd, fcntl.LOCK_UN)
                os.close(self._pid_fd)
            except OSError:
                pass
            self._pid_fd = None
        if self.config.pid_file:
            self.config.pid_file.unlink(missing_ok=True)

    def _read_pid(self) -> Optional[int]:
        try:
            if self.config.pid_file and self.config.pid_file.exists():
                text = self.config.pid_file.read_text(encoding="utf-8").strip()
                return int(text) if text else None
        except Exception:
            pass
        return None

    def daemonize(self) -> Optional[int]:
        """UNIX double-fork; the original process exits with the daemon's readiness outcome.

        Returns the readiness pipe's write end in the daemon (None in foreground).
        """
        if self.config.foreground:
            return None
        ready_r, ready_w = os.pipe()
        if os.fork() > 0:
            os.close(ready_w)
            sys.exit(wait_for_ready(ready_r))
        os.close(ready_r)
        os.setsid()
        os.umask(self.config.umask)
        if os.fork() > 0:
            os._exit(0)

        log_path = secure_file_path(self.config.log_file)
        sys.stdout.flush()
        sys.stderr.flush()
        # flowscope: ignore[CWE-022,CWE-434] - parent checked, symlinked target refused (O_NOFOLLOW)
        log_fd = open_no_follow(log_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND)
        devnull = os.open(os.devnull, os.O_RDONLY)
        os.dup2(devnull, sys.stdin.fileno())
        os.dup2(log_fd, sys.stdout.fileno())
        os.dup2(log_fd, sys.stderr.fileno())
        os.close(devnull)
        os.close(log_fd)
        return ready_w

    def _setup_signal_handlers(self) -> None:
        def _handle_term(signum: int, _frame: Any) -> None:
            self._stop_requested = True
            self.state = DaemonState.STOPPING
            self.notifier.notify_stopping()

        if threading.current_thread() is threading.main_thread():
            try:
                signal.signal(signal.SIGTERM, _handle_term)
                signal.signal(signal.SIGINT, _handle_term)
                signal.signal(signal.SIGHUP, lambda *_: setattr(self, "_reload_requested", True))
            except (ValueError, OSError):
                pass

    def on_reload(self, callback: Callable[[], None]) -> None:
        self._reload_callbacks.append(callback)

    def start(self, foreground: Optional[bool] = None) -> None:
        """Start daemon process, acquire lock, start UDS IPC, and begin loop."""
        if foreground is not None:
            self.config.foreground = foreground

        self.state = DaemonState.STARTING
        self.config.ensure_secure_dirs()
        secure_file_path(self.config.pid_file)
        if not self.config.foreground:
            secure_file_path(self.config.log_file)
        ready_fd = self.daemonize()
        try:
            self.acquire_pid_lock()
            self.ipc_server.start()
        except Exception as e:
            notify_parent(ready_fd, f"ERR:{e}")
            raise
        notify_parent(ready_fd, READY)
        self._setup_signal_handlers()

        self.start_time = time.time()
        self.state = DaemonState.RUNNING
        self.notifier.notify_ready()
        self.notifier.start_watchdog_thread(health_check_fn=lambda: self.state == DaemonState.RUNNING)

        try:
            self._main_loop()
        finally:
            self._cleanup()

    def _main_loop(self) -> None:
        while not self._stop_requested:
            if self._reload_requested:
                self._reload_requested = False
                self.state = DaemonState.RELOADING
                self.notifier.notify_reloading()
                for cb in self._reload_callbacks:
                    try:
                        cb()
                    except Exception:
                        pass
                self.state = DaemonState.RUNNING
                self.notifier.notify_ready()
            time.sleep(0.05)

    def _cleanup(self) -> None:
        self.state = DaemonState.STOPPING
        self.ipc_server.stop()
        self.notifier.notify_stopping()
        self.notifier.stop_watchdog()
        self.release_pid_lock()
        self.state = DaemonState.STOPPED

    @classmethod
    def stop_running_instance(cls, config: Optional[DaemonConfig] = None) -> bool:
        """Send SIGTERM to running daemon instance and wait for exit."""
        cfg = config or DaemonConfig()
        pid_path = cfg.pid_file
        if not pid_path or not pid_path.exists():
            return False

        try:
            pid = parse_pid(pid_path.read_text(encoding="utf-8"))
            if pid is None:
                raise ValueError("invalid PID file")
            os.kill(pid, signal.SIGTERM)
        except (ValueError, OSError):
            pid_path.unlink(missing_ok=True)
            return False

        if wait_for_exit(pid, cfg.shutdown_timeout_sec):
            return True
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            return True
        return wait_for_exit(pid, SIGKILL_REAP_TIMEOUT_SEC)

    @classmethod
    def get_status(cls, config: Optional[DaemonConfig] = None) -> Dict[str, Any]:
        """Query running daemon status via PID and process table."""
        cfg = config or DaemonConfig()
        pid = None
        if cfg.pid_file and cfg.pid_file.exists():
            try:
                val = parse_pid(cfg.pid_file.read_text(encoding="utf-8"))
                pid = val if val is not None and is_alive(val) else None
            except OSError:
                pass
        return {
            "running": pid is not None,
            "pid": pid,
            "pid_file": str(cfg.pid_file),
            "socket_path": str(cfg.socket_path),
            "log_file": str(cfg.log_file),
        }
