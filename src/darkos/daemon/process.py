"""Process liveness helpers for the daemon supervisor."""

from __future__ import annotations

import os
import time
from typing import Optional

PID_MAX = 2**31 - 1


def parse_pid(text: str) -> Optional[int]:
    """PID from a PID file, or None unless it is a plain integer in 1..PID_MAX.

    0 and negatives would make kill() signal a process group or every process.
    """
    text = text.strip()
    if not text.isdigit():
        return None
    pid = int(text)
    return pid if 1 <= pid <= PID_MAX else None


def is_alive(pid: int) -> bool:
    """kill(pid, 0) probe for a daemon owned by the caller.

    run_dir is 0o700 and owned by the caller, so the daemon always runs as the
    caller; EPERM means the PID now belongs to another user's process (stale).
    """
    try:
        os.kill(pid, 0)
    except (ProcessLookupError, PermissionError):
        return False
    return True


def wait_for_exit(pid: int, timeout: float) -> bool:
    """Poll until pid is gone; False if it is still alive at the deadline."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not is_alive(pid):
            return True
        time.sleep(0.05)
    return False
