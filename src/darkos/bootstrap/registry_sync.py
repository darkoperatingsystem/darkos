"""Keep an optional local tool registry in step with darkos.

The registry is maintained by an external script, found via ``DARKOS_TOOL_REGISTRY_SCRIPT``
or as a ``tool-registry`` executable on PATH. It is called as ``SCRIPT --json update --root DIR...``
and told which file to write through the environment: ``TOOL_REGISTRY_PATH`` always, plus any
names listed (comma-separated) in ``DARKOS_TOOL_REGISTRY_ENV_NAMES`` for scripts that read
another variable. Without a script the sync is skipped: darkos then finds tools on PATH or via their ``*_BIN`` variables. darkos lives outside
the default ``~/src`` scan root, so it is passed as an extra ``--root``; after the update the
``darkos`` entry is verified (``cvm`` is optional and only reported).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Sequence

from .. import toolreg

ENV_SCRIPT = "DARKOS_TOOL_REGISTRY_SCRIPT"
ENV_TARGET_NAMES = "DARKOS_TOOL_REGISTRY_ENV_NAMES"
TARGET_ENV = "TOOL_REGISTRY_PATH"
SCRIPT_ON_PATH = "tool-registry"
REQUIRED = ("darkos",)


@dataclass
class SyncResult:
    ok: bool
    detail: str
    script: Optional[Path] = None
    missing: List[str] = field(default_factory=list)
    skipped: bool = False


def find_script() -> Optional[Path]:
    env = os.environ.get(ENV_SCRIPT)
    if env:
        p = Path(env).expanduser()
        return p if p.is_file() else None
    found = shutil.which(SCRIPT_ON_PATH)
    return Path(found) if found else None


def target_env_names() -> List[str]:
    """Environment variables that tell the script which registry file to write."""
    extra = [n.strip() for n in os.environ.get(ENV_TARGET_NAMES, "").split(",") if n.strip()]
    return [TARGET_ENV] + [n for n in extra if n != TARGET_ENV]


def default_roots() -> List[Path]:
    return [Path.home() / "src", Path.home() / "darkos"]


def verify(registry: Optional[Path] = None) -> List[str]:
    """Names from :data:`REQUIRED` that are absent or unavailable in the registry."""
    missing: List[str] = []
    for name in REQUIRED:
        info = toolreg.find_tool(name, registry)
        if info is None or not info.available:
            missing.append(name)
    return missing


def sync(roots: Optional[Sequence[Path]] = None, timeout: float = 120.0) -> SyncResult:
    script = find_script()
    if script is None:
        return SyncResult(True, f"no tool-registry script (optional; set {ENV_SCRIPT} to use one)", skipped=True)
    use_roots = list(roots) if roots is not None else default_roots()
    cmd = [sys.executable, str(script), "--json", "update"]
    for r in use_roots:
        cmd += ["--root", str(r)]
    env = dict(os.environ)
    target = toolreg.registry_path()
    for name in target_env_names():  # script and darkos must agree on the file
        env[name] = str(target)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return SyncResult(False, f"registry update failed: {exc}", script)
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or [""]
        return SyncResult(False, f"registry update exited {proc.returncode}: {tail[0]}", script)
    count = ""
    try:
        count = f" ({json.loads(proc.stdout).get('tool_count')} tools)"
    except (ValueError, AttributeError):
        pass
    missing = verify(target)
    if missing:
        return SyncResult(False, f"registry updated{count} but missing/unavailable: {', '.join(missing)}", script, missing)
    return SyncResult(True, f"registry updated{count}; darkos present", script)
