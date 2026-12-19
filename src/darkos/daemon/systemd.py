"""Pure-Python systemd sd_notify protocol and watchdog heartbeat engine.

Standard 05 / Standard 31 / Standard 49: Zero external dependencies,
Unix datagram socket communication with abstract or filesystem addresses.
"""

from __future__ import annotations

import os
import socket
import threading
from typing import Callable, Optional


class SystemdNotifier:
    """Zero-dependency systemd notify and watchdog supervisor."""

    def __init__(self, notify_socket: Optional[str] = None) -> None:
        """Initialize notifier with explicit or environment NOTIFY_SOCKET."""
        self._notify_socket = notify_socket or os.environ.get("NOTIFY_SOCKET")
        self._watchdog_stop_event = threading.Event()
        self._watchdog_thread: Optional[threading.Thread] = None

    @property
    def is_enabled(self) -> bool:
        """Check whether systemd notify socket is configured."""
        return bool(self._notify_socket)

    def notify(self, state: str) -> bool:
        """Send state string to systemd NOTIFY_SOCKET.

        Args:
            state: Systemd notification state string (e.g. 'READY=1').

        Returns:
            bool: True if delivered, False if unconfigured or error.
        """
        if not self._notify_socket:
            return False

        addr = self._notify_socket
        # Handle abstract namespace (@ -> \0)
        if addr.startswith("@"):
            addr = "\0" + addr[1:]

        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as sock:
                msg = state.encode("utf-8")
                if not msg.endswith(b"\n"):
                    msg += b"\n"
                sock.sendto(msg, addr)
                return True
        except Exception:
            return False

    def notify_ready(self) -> bool:
        """Inform systemd that daemon initialization is complete."""
        return self.notify("READY=1")

    def notify_reloading(self) -> bool:
        """Inform systemd that daemon is reloading configuration."""
        return self.notify("RELOADING=1")

    def notify_stopping(self) -> bool:
        """Inform systemd that daemon has initiated graceful shutdown."""
        return self.notify("STOPPING=1")

    def notify_watchdog(self) -> bool:
        """Send watchdog heartbeat keep-alive signal to systemd."""
        return self.notify("WATCHDOG=1")

    def notify_status(self, status: str) -> bool:
        """Update systemctl single-line status message."""
        return self.notify(f"STATUS={status}")

    def get_watchdog_interval_sec(self, default: float = 15.0) -> float:
        """Read WATCHDOG_USEC from environment, recommending half-interval."""
        raw_usec = os.environ.get("WATCHDOG_USEC")
        if raw_usec:
            try:
                usec = int(raw_usec)
                # Recommended heartbeat interval is WatchdogSec / 2
                return max(1.0, (usec / 1_000_000.0) / 2.0)
            except ValueError:
                pass
        return default

    def start_watchdog_thread(
        self,
        interval_sec: Optional[float] = None,
        health_check_fn: Optional[Callable[[], bool]] = None,
    ) -> Optional[threading.Thread]:
        """Spawn background daemon thread emitting periodic WATCHDOG=1.

        Args:
            interval_sec: Heartbeat interval in seconds (defaults to half WATCHDOG_USEC).
            health_check_fn: Optional boolean callback; skips heartbeat if False.
        """
        if not self.is_enabled and "WATCHDOG_USEC" not in os.environ:
            return None

        interval = interval_sec or self.get_watchdog_interval_sec()
        self._watchdog_stop_event.clear()

        def _watchdog_loop() -> None:
            while not self._watchdog_stop_event.wait(timeout=interval):
                if health_check_fn is not None:
                    try:
                        if not health_check_fn():
                            continue
                    except Exception:
                        continue
                self.notify_watchdog()

        self._watchdog_thread = threading.Thread(
            target=_watchdog_loop,
            name="darkosd-systemd-watchdog",
            daemon=True,
        )
        self._watchdog_thread.start()
        return self._watchdog_thread

    def stop_watchdog(self) -> None:
        """Signal watchdog thread to terminate and join."""
        self._watchdog_stop_event.set()
        if self._watchdog_thread and self._watchdog_thread.is_alive():
            self._watchdog_thread.join(timeout=2.0)
            self._watchdog_thread = None
