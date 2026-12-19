"""Daemon lifecycle operations behind `darkos daemon` (no argparse/printing)."""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from .config import DaemonConfig
from .ipc_client import IPCDaemonClient
from .server import DarkOSDaemon


def build_config(run_dir: Optional[str]) -> Tuple[Optional[Path], DaemonConfig]:
    path = Path(run_dir).expanduser() if run_dir else None
    return path, (DaemonConfig(run_dir=path) if path else DaemonConfig())


def stop_daemon(config: DaemonConfig) -> bool:
    """Request IPC shutdown (best effort), then stop any running instance."""
    try:
        IPCDaemonClient(socket_path=config.socket_path, timeout=2.0).send_request("shutdown")
        time.sleep(0.2)
    except Exception:
        pass
    return DarkOSDaemon.stop_running_instance(config)


def daemon_status(config: DaemonConfig) -> Dict[str, Any]:
    """PID-based status enriched with IPC health when responsive."""
    st = DarkOSDaemon.get_status(config)
    try:
        health = IPCDaemonClient(socket_path=config.socket_path, timeout=1.0).get_health()
        st["ipc_healthy"] = True
        st["uptime_sec"] = health.get("uptime_sec")
    except Exception:
        st["ipc_healthy"] = False
    return st


def reload_daemon(config: DaemonConfig) -> Tuple[int, str, bool]:
    """Reload via IPC, falling back to SIGHUP. Returns (exit_code, message, is_error)."""
    try:
        IPCDaemonClient(socket_path=config.socket_path).send_request("reload")
        return 0, "✅ [DarkOSD] Configuration reload signaled via UDS.", False
    except Exception:
        st = DarkOSDaemon.get_status(config)
        if st["running"] and st["pid"]:
            try:
                os.kill(st["pid"], signal.SIGHUP)
            except OSError as e:
                return 1, f"Error: Cannot signal PID {st['pid']}: {e}", True
            return 0, f"✅ [DarkOSD] Sent SIGHUP to PID {st['pid']}.", False
        return 1, "❌ [DarkOSD] Cannot reload, daemon is not running.", True
