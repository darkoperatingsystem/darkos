"""Lazy bridge to darkos.steer so make works (without live steering) if that package is absent."""

from __future__ import annotations

import json
import secrets
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple, Type

Sink = Callable[[str, Dict[str, Any]], None]


class _NullHalt(RuntimeError):
    """Stand-in for SteeringHalt when darkos.steer is unavailable."""


class _FallbackRun:
    """Minimal RunDir look-alike: writes events.jsonl, no steering."""

    def __init__(self, project: Path) -> None:
        rid = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(2)
        self.run_id = rid
        self.path = Path(project) / ".darkos" / "runs" / rid
        self.path.mkdir(parents=True, exist_ok=True)
        self.events_path = self.path / "events.jsonl"
        self.steer_path = self.path / "steer.jsonl"

    def emit(self, kind: str, payload: Any = None, **_: Any) -> Dict[str, Any]:
        rec = {"ts": time.time(), "kind": kind, "payload": payload or {}}
        with self.events_path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec, default=str) + "\n")
        return rec

    def check(self, **_: Any) -> None:
        return None

    def pending_guidance(self) -> List[Dict[str, Any]]:
        return []

    def pending_constraints(self) -> List[Dict[str, Any]]:
        return []

    def finish(self, state: str, summary: Any = None) -> None:
        (self.path / "status.json").write_text(
            json.dumps({"state": state, "summary": summary or {}}, default=str), encoding="utf-8")


def halt_type() -> Type[BaseException]:
    try:
        from ..steer import SteeringHalt
        return SteeringHalt
    except ImportError:
        return _NullHalt


def create_run(project: Path) -> Any:
    try:
        from ..steer import RunDir
        return RunDir.create(project)
    except ImportError:
        return _FallbackRun(project)


def make_sink(run: Any) -> Sink:
    try:
        from ..steer import event_sink
        return event_sink(run)
    except ImportError:
        def _sink(node: str, payload: Dict[str, Any]) -> None:
            run.emit(node, payload if isinstance(payload, dict) else {"value": payload})
        return _sink


def wrap_client(client: Any, run: Any, on_progress: Optional[Callable[[int], None]] = None) -> Any:
    if client is None:
        return None
    try:
        from ..steer import SteeredClient
    except ImportError:
        return client
    return SteeredClient(client, run, on_progress=on_progress)


def steering_messages(run: Any) -> List[Tuple[str, str]]:
    """(author, message) for every steering record received during the run."""
    try:
        from ..steer.run import read_jsonl
        rows = read_jsonl(run.steer_path)
    except (ImportError, AttributeError, OSError):
        return []
    return [(str(r.get("author", "operator")), f"{r.get('action', 'guide')}: {r.get('message', '')}".rstrip(": "))
            for r in rows]
