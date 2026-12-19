"""Readiness pipe between `darkos daemon start` and the detached daemon (Standard 05).

The invoking process blocks until the daemon has taken the PID lock and bound
its IPC socket, so `start` exits 0 only for a daemon that is actually up.
"""

from __future__ import annotations

import os
import select
import sys
import time
from typing import Optional

READY = "READY"
READY_TIMEOUT_SEC: float = 30.0


def notify_parent(fd: Optional[int], message: str) -> None:
    """Send READY or ERR:<reason> to the waiting parent, once; no-op in foreground mode."""
    if fd is None:
        return
    try:
        os.write(fd, (message.replace("\n", " ") + "\n").encode("utf-8"))
    except OSError:
        pass
    finally:
        os.close(fd)


def wait_for_ready(fd: int, timeout: float = READY_TIMEOUT_SEC) -> int:
    """Exit code for the invoking process: 0 on READY, 1 (with a message) otherwise."""
    data = b""
    deadline = time.monotonic() + timeout
    try:
        while b"\n" not in data:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not select.select([fd], [], [], remaining)[0]:
                print(f"Error: daemon did not report readiness within {timeout:g}s", file=sys.stderr)
                return 1
            chunk = os.read(fd, 4096)
            if not chunk:
                break
            data += chunk
    finally:
        os.close(fd)
    line = data.decode("utf-8", "replace").strip()
    if line == READY:
        return 0
    if line.startswith("ERR:"):
        print(f"Error: daemon failed to start: {line[4:]}", file=sys.stderr)
    else:
        print("Error: daemon exited before reporting readiness; see its log file", file=sys.stderr)
    return 1
