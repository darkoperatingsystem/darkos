"""Run directory: append-only event and steering logs for one pipeline run."""

from __future__ import annotations

import fcntl
import json
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..control.llm_support import strip_secrets

MAX_MESSAGE_CHARS = 4000
FINAL_STATES = ("shipped", "halted", "failed", "aborted")
ACTIONS = ("guide", "constrain", "pause", "resume", "halt")
REQ_ID_RE = re.compile(r"REQ-\d+", re.IGNORECASE)
_CTRL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f]")


class SteeringHalt(RuntimeError):
    """Raised when a halt message is pending (or a pause times out)."""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


def clean_text(text: Any, limit: int = MAX_MESSAGE_CHARS) -> str:
    """Strip control characters (keeping newline/tab) and cap length."""
    return _CTRL.sub("", str(text))[:limit]


def _scrub(value: Any) -> Any:
    if isinstance(value, str):
        return strip_secrets(value)
    if isinstance(value, dict):
        return {k: _scrub(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_scrub(v) for v in value]
    return value


def read_jsonl(path: Path) -> List[Dict[str, Any]]:
    """Read a JSONL file, skipping torn or invalid lines."""
    rows: List[Dict[str, Any]] = []
    try:
        data = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return rows
    for line in data.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


class RunDir:
    """<project>/.darkos/runs/<run_id>/ with events.jsonl, steer.jsonl, status.json."""

    def __init__(self, path: Path, run_id: str) -> None:
        self.path = Path(path)
        self.run_id = run_id

    # -- construction ------------------------------------------------------
    @classmethod
    def create(cls, project: Path, run_id: Optional[str] = None) -> "RunDir":
        base = Path(project) / ".darkos"
        base.mkdir(parents=True, exist_ok=True)
        gi = base / ".gitignore"
        existing = gi.read_text(encoding="utf-8") if gi.exists() else ""
        if "*" not in [ln.strip() for ln in existing.splitlines()]:
            gi.write_text(existing + ("" if not existing or existing.endswith("\n") else "\n") + "*\n",
                          encoding="utf-8")
        if not run_id:
            run_id = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()) + "-" + secrets.token_hex(2)
        if not re.fullmatch(r"[A-Za-z0-9._-]+", run_id) or run_id in (".", ".."):
            raise ValueError(f"invalid run id: {run_id!r}")
        path = base / "runs" / run_id
        path.mkdir(parents=True, exist_ok=True)
        run = cls(path, run_id)
        run._write_status({"state": "running", "run_id": run_id, "started_at": _now(),
                           "project": str(Path(project).resolve())})
        return run

    @classmethod
    def open(cls, project: Path, run_id: str = "latest") -> "RunDir":
        runs = Path(project) / ".darkos" / "runs"
        if run_id == "latest":
            latest = latest_run(Path(project))
            if latest is None:
                raise FileNotFoundError(f"no runs under {runs}")
            return latest
        if not re.fullmatch(r"[A-Za-z0-9._-]+", run_id) or not (runs / run_id).is_dir():
            raise FileNotFoundError(f"run {run_id!r} not found under {runs}")
        return cls(runs / run_id, run_id)

    # -- files -------------------------------------------------------------
    @property
    def events_path(self) -> Path:
        return self.path / "events.jsonl"

    @property
    def steer_path(self) -> Path:
        return self.path / "steer.jsonl"

    @property
    def status_path(self) -> Path:
        return self.path / "status.json"

    def _append(self, path: Path, record: Dict[str, Any], seq_key: str = "seq") -> Dict[str, Any]:
        """Assign the next seq under flock and append one line with a single write."""
        lock_fd = os.open(self.path / ".lock", os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX)
            last = 0
            for row in read_jsonl(path):
                if isinstance(row.get("seq"), int):
                    last = max(last, row["seq"])
            rec = {"seq": last + 1, **record}
            line = (json.dumps(rec, ensure_ascii=False, default=str) + "\n").encode("utf-8")
            try:
                with open(path, "rb") as fh:
                    fh.seek(0, os.SEEK_END)
                    if fh.tell() > 0:
                        fh.seek(-1, os.SEEK_END)
                        if fh.read(1) != b"\n":
                            line = b"\n" + line  # isolate a torn previous line
            except FileNotFoundError:
                pass
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)
            try:
                os.write(fd, line)
                os.fsync(fd)
            finally:
                os.close(fd)
            return rec
        finally:
            try:
                fcntl.flock(lock_fd, fcntl.LOCK_UN)
            finally:
                os.close(lock_fd)

    def _write_status(self, data: Dict[str, Any]) -> None:
        tmp = self.path / f".status.{os.getpid()}.tmp"
        tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
        os.replace(tmp, self.status_path)

    # -- API ---------------------------------------------------------------
    def emit(self, kind: str, payload: Optional[Dict[str, Any]] = None, *,
             actor: str = "factory") -> Dict[str, Any]:
        return self._append(self.events_path, {
            "ts": _now(), "kind": str(kind), "actor": str(actor),
            "payload": _scrub(payload or {}),
        })

    def steer(self, message: str = "", action: str = "guide", *,
              author: str = "operator", req: Optional[str] = None) -> Dict[str, Any]:
        if action not in ACTIONS:
            raise ValueError(f"unknown steer action: {action!r}")
        msg = clean_text(message)
        if action in ("guide", "constrain") and not msg.strip():
            raise ValueError(f"{action} requires a non-empty message")
        extra: Dict[str, Any] = {}
        if action == "constrain":
            if not req or not REQ_ID_RE.fullmatch(req.strip()):
                raise ValueError(f"constrain requires a requirement id like REQ-001, got {req!r}")
            extra["req"] = req.strip().upper()
        rec = self._append(self.steer_path, {
            "ts": _now(), "action": action, "message": _scrub(msg), **extra,
            "author": clean_text(author, 80) or "operator", "id": "s-" + secrets.token_hex(4),
        })
        self.emit("steer", {"action": action, "message": rec["message"], "id": rec["id"], **extra},
                  actor=rec["author"])
        return rec

    def pending_guidance(self) -> List[Dict[str, Any]]:
        return [r for r in read_jsonl(self.steer_path) if r.get("action") == "guide" and r.get("message")]

    def pending_constraints(self) -> List[Dict[str, Any]]:
        """REQ-traced constraints, oldest first; the pipeline folds each one into the plan once."""
        return [r for r in read_jsonl(self.steer_path)
                if r.get("action") == "constrain" and r.get("message") and r.get("req")]

    def _control_state(self) -> str:
        """Return 'halt', 'pause' or 'run' from the latest control action."""
        state = "run"
        for r in read_jsonl(self.steer_path):
            a = r.get("action")
            if a == "halt":
                return "halt"
            if a == "pause":
                state = "pause"
            elif a == "resume":
                state = "run"
        return state

    def check(self, *, poll: float = 0.5, max_pause: Optional[float] = None) -> None:
        state = self._control_state()
        if state == "halt":
            raise SteeringHalt("halted by operator")
        if state == "run":
            return
        start = time.monotonic()
        announced = False
        while True:
            if not announced:
                self.emit("paused", {})
                announced = True
            time.sleep(poll)
            state = self._control_state()
            if state == "halt":
                raise SteeringHalt("halted by operator")
            if state == "run":
                self.emit("resumed", {})
                return
            if max_pause is not None and time.monotonic() - start >= max_pause:
                raise SteeringHalt("pause timeout")

    def finish(self, state: str, summary: Optional[Dict[str, Any]] = None) -> None:
        if state not in FINAL_STATES:
            raise ValueError(f"invalid final state: {state!r}")
        st = self.status()
        st.update({"state": state, "finished_at": _now(), "summary": _scrub(summary or {})})
        self._write_status(st)
        payload: Dict[str, Any] = {"state": state}
        for key in ("status", "errors", "phase", "error"):
            if summary and summary.get(key):
                payload[key] = summary[key]
        self.emit("run_finished", payload)

    def events(self, since_seq: int = 0) -> List[Dict[str, Any]]:
        return [e for e in read_jsonl(self.events_path)
                if isinstance(e.get("seq"), int) and e["seq"] > since_seq]

    def status(self) -> Dict[str, Any]:
        try:
            data = json.loads(self.status_path.read_text(encoding="utf-8"))
            return data if isinstance(data, dict) else {}
        except (FileNotFoundError, ValueError):
            return {}


def latest_run(project: Path) -> Optional[RunDir]:
    runs = Path(project) / ".darkos" / "runs"
    if not runs.is_dir():
        return None
    dirs = [d for d in runs.iterdir() if d.is_dir() and (d / "status.json").exists()]
    if not dirs:
        return None

    def _key(d: Path) -> tuple:
        try:
            started = json.loads((d / "status.json").read_text(encoding="utf-8")).get("started_at", "")
        except (OSError, ValueError):
            started = ""
        return (str(started), d.name)

    best = max(dirs, key=_key)
    return RunDir(best, best.name)
