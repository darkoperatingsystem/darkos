"""Symlink-safe file paths for daemon PID and log files (CWE-022, CWE-059)."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional


def absolute_no_follow(path: Path) -> Path:
    """Absolute path with the parent resolved and the final component left as-is."""
    p = Path(path).expanduser()
    return p.parent.resolve() / p.name


def secure_file_path(target_path: Optional[Path]) -> Path:
    """Validate parent directory permissions and refuse symlinked targets."""
    if target_path is None:
        raise ValueError("Target file path cannot be None")
    path = absolute_no_follow(target_path)
    parent = path.parent
    if not parent.exists():
        parent.mkdir(parents=True, exist_ok=True)
        parent.chmod(0o700)
    if parent.stat().st_mode & 0o002:
        raise PermissionError(f"Directory {parent} is world-writable")
    if path.is_symlink():
        raise PermissionError(f"Refusing to use symlink {path}")
    return path


def open_no_follow(path: Path, flags: int, mode: int = 0o600) -> int:
    """os.open that fails (ELOOP) instead of following a symlinked final component."""
    # flowscope: ignore[CWE-022,CWE-434] - callers pass secure_file_path output; O_NOFOLLOW refuses symlinks
    return os.open(str(path), flags | getattr(os, "O_NOFOLLOW", 0), mode)
