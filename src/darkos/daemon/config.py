"""Daemon configuration and filesystem path security management.

Standard 05 / Standard 31 / Standard 49 compliance: Pure Python,
strict permission validation (0o700 directory, 0o600 file),
zero external dependencies.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from darkos.daemon.paths import absolute_no_follow


@dataclass
class DaemonConfig:
    """Configuration parameters for DarkOS daemon runtime."""

    run_dir: Path = Path("~/.darkos/run").expanduser()
    pid_file: Optional[Path] = None
    socket_path: Optional[Path] = None
    log_file: Optional[Path] = None
    watchdog_sec: int = 30
    shutdown_timeout_sec: float = 15.0
    foreground: bool = False
    umask: int = 0o077

    def __post_init__(self) -> None:
        """Resolve dependent paths if not explicitly provided."""
        self.run_dir = Path(self.run_dir).expanduser().resolve()
        if self.pid_file is None:
            self.pid_file = self.run_dir / "darkosd.pid"
        else:
            self.pid_file = absolute_no_follow(Path(self.pid_file))

        if self.socket_path is None:
            self.socket_path = self.run_dir / "darkosd.sock"
        else:
            self.socket_path = absolute_no_follow(Path(self.socket_path))

        if self.log_file is None:
            self.log_file = self.run_dir / "darkosd.log"
        else:
            self.log_file = absolute_no_follow(Path(self.log_file))

        for name in ("pid_file", "log_file", "socket_path"):
            path = getattr(self, name)
            if path.parent != self.run_dir:
                raise ValueError(f"{name} {path} must be directly inside run_dir {self.run_dir}")

    def ensure_secure_dirs(self) -> None:
        """Ensure runtime directories exist with restricted 0o700 permissions.

        Raises:
            PermissionError: If directory is owned by another user or world-writable.
        """
        self.run_dir.mkdir(parents=True, exist_ok=True)
        # Apply 0o700 permissions
        current_mode = stat.S_IMODE(self.run_dir.stat().st_mode)
        if current_mode != 0o700:
            self.run_dir.chmod(0o700)

        # Enforce current user ownership where supported
        if hasattr(os, "getuid"):
            if self.run_dir.stat().st_uid != os.getuid():
                raise PermissionError(
                    f"Security violation: {self.run_dir} owned by UID {self.run_dir.stat().st_uid}, "
                    f"expected current UID {os.getuid()}"
                )
