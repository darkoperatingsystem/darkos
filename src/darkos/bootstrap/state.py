"""Bootstrap state file (``~/.config/darkos/bootstrap.json``).

Records the last bootstrap run, tool versions and the default agent that
``darkos make`` uses when no ``--agent`` is given. Read it with :func:`load`.
"""

from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

ENV_CONFIG_DIR = "DARKOS_CONFIG_DIR"
SCHEMA = 1
KNOWN_AGENTS = ("claude", "agy", "cursor", "codex")


def state_path() -> Path:
    env = os.environ.get(ENV_CONFIG_DIR)
    if env:
        return Path(env).expanduser() / "bootstrap.json"
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base).expanduser() if base else Path.home() / ".config"
    return root / "darkos" / "bootstrap.json"


def load(path: Optional[Path] = None) -> Dict[str, Any]:
    """Return the saved state, or ``{}`` when missing or unreadable."""
    p = Path(path) if path else state_path()
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save(state: Dict[str, Any], path: Optional[Path] = None) -> Path:
    p = Path(path) if path else state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(state)
    payload["schema"] = SCHEMA
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, p)
    return p


def default_agent(path: Optional[Path] = None) -> Optional[str]:
    value = load(path).get("default_agent")
    return value if isinstance(value, str) and value else None


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
