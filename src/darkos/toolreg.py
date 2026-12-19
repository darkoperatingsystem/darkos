"""Lookup in the local tool registry (swe-skills-2 ``scripts/tool-registry.py``).

The registry is a JSON file (default ``~/.local/share/swe-skills/tool-registry.json``,
override with ``DARKOS_TOOL_REGISTRY``). darkos reads it to find tools such as ``cvm``
instead of hard-coding paths, and ``darkos bootstrap`` keeps it fresh.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional

ENV_REGISTRY = "DARKOS_TOOL_REGISTRY"


@dataclass(frozen=True)
class ToolInfo:
    name: str
    path: Path
    available: bool = True
    entrypoints: List[str] = field(default_factory=list)
    raw: Dict[str, Any] = field(default_factory=dict)


def registry_path() -> Path:
    env = os.environ.get(ENV_REGISTRY)
    if env:
        return Path(env).expanduser()
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "swe-skills" / "tool-registry.json"


def load_registry(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    p = Path(path) if path else registry_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    tools = data.get("tools") if isinstance(data, dict) else None
    return [t for t in tools if isinstance(t, dict)] if isinstance(tools, list) else []


def find_tool(name: str, path: Optional[Path] = None) -> Optional[ToolInfo]:
    """Return the registry entry for ``name`` (case-insensitive), or None."""
    for t in load_registry(path):
        if str(t.get("name", "")).lower() == name.lower() and t.get("path"):
            return ToolInfo(
                name=str(t["name"]),
                path=Path(str(t["path"])).expanduser(),
                available=bool(t.get("available", True)),
                entrypoints=[str(e) for e in t.get("entrypoints", []) if isinstance(e, str)],
                raw=t,
            )
    return None


def resolve_executable(name: str, env_var: Optional[str] = None, registry: Optional[Path] = None,
                       relative: str = "") -> Optional[Path]:
    """Find an executable: env var, then registry path (+relative), then PATH."""
    if env_var and os.environ.get(env_var):
        p = Path(os.environ[env_var]).expanduser()
        if p.is_file():
            return p
    info = find_tool(name, registry)
    if info is not None:
        cand = info.path / relative if relative else info.path
        if cand.is_file() and os.access(cand, os.X_OK):
            return cand
    found = shutil.which(name)
    return Path(found) if found else None
