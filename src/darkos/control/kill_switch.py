"""Cross-process emergency stop: durable sentinel files under the DarkOS state dir.

``engage`` atomically writes ``<state>/control/kill/<token>.json``; any process
(boot loop, swarm race) polls ``is_engaged``. Sentinels persist until ``clear``.
A run passes ``since`` (its start time) so a stale sentinel from before the run
does not halt it; an unreadable sentinel counts as engaged (fail closed).
Token ``*`` stops everything.
"""

import hashlib
import json
import os
import re
import time
from pathlib import Path
from typing import Any, Dict, Optional

from ..state_paths import darkos_paths

BROADCAST = "*"


def kill_dir() -> Path:
    return darkos_paths().state / "control" / "kill"


def _path(token: str) -> Path:
    if token == BROADCAST:
        name = "ALL"
    else:
        safe = re.sub(r"[^A-Za-z0-9_.-]", "_", token)[:64]
        name = f"{safe}-{hashlib.sha256(token.encode()).hexdigest()[:12]}"
    return kill_dir() / f"{name}.json"


def engage(token: str = BROADCAST, reason: str = "operator emergency stop") -> Path:
    """Atomically publish a stop signal for ``token`` (or ``*``)."""
    path = _path(token)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    rec = {"token": token, "reason": reason, "engaged_at": time.time(), "pid": os.getpid()}
    with open(tmp, "w") as f:
        json.dump(rec, f)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)
    return path


def _read(path: Path) -> Dict[str, Any]:
    try:
        rec = json.loads(path.read_text())
        if isinstance(rec, dict) and isinstance(rec.get("engaged_at"), (int, float)):
            return rec
    except FileNotFoundError:
        raise
    except (OSError, ValueError):
        pass
    return {"token": "?", "reason": "unreadable kill sentinel (fail closed)", "engaged_at": time.time()}


def is_engaged(token: Optional[str] = None, since: Optional[float] = None) -> Optional[Dict[str, Any]]:
    """Return the matching stop record, or None. Matches broadcast and ``token``."""
    paths = [_path(BROADCAST)]
    if token and token != BROADCAST:
        paths.append(_path(token))
    for p in paths:
        try:
            rec = _read(p)
        except FileNotFoundError:
            continue
        if since is None or rec["engaged_at"] >= since:
            return rec
    return None


def clear(token: str = BROADCAST) -> bool:
    """Explicitly remove a sentinel. Returns True if one existed."""
    try:
        _path(token).unlink()
        return True
    except FileNotFoundError:
        return False
