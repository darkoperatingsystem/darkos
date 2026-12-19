"""DarkOS Control Layer: Red-Thread provenance ledger (append-only, hash-chained) & observer."""
from __future__ import annotations
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import hashlib, hmac, json, os, re
from pathlib import Path
from typing import Any, Dict, List, Literal, Optional, Sequence, Tuple

from .intent_anchor import IntentAnchor, canonical_json_bytes

LEDGER_REL_PATH = Path("planning") / "red_thread.jsonl"
GENESIS_HASH = "0" * 64
STAGES: Tuple[str, ...] = ("intent_refine", "spec_gate", "planner_dag", "test_synth", "worktree_wave", "worktree_merge", "poset_reconcile", "release_commit",
                         "dependency_discovered", "plan_amend", "task_invalidated")
STATUSES: Tuple[str, ...] = ("aligned", "drifting", "off_course", "reconciled", "escalated", "halted")
RedThreadStage = Literal["intent_refine", "spec_gate", "planner_dag", "test_synth", "worktree_wave", "worktree_merge", "poset_reconcile", "release_commit",
                         "dependency_discovered", "plan_amend", "task_invalidated"]
RedThreadStatus = Literal["aligned", "drifting", "off_course", "reconciled", "escalated", "halted"]
_TRAILER_VAL_RE = re.compile(r"^[A-Za-z0-9._:/, -]+$")
_NODE_STAGE = {"spec_gate": "spec_gate", "planner_dag": "planner_dag", "test_synth": "test_synth", "worktree_swarm": "worktree_wave", "worktree_merge": "worktree_merge", "poset_reconcile": "poset_reconcile", "release_packager": "release_commit", "release_commit": "release_commit", "intent_refine": "intent_refine",
               "dependency_discovered": "dependency_discovered", "plan_amend": "plan_amend", "task_invalidated": "task_invalidated"}
_RUNTIME_NODES = frozenset({"manager", "supervisor", "line_lead", "safety_officer"})
_SEVERITY = {"halted": 5, "off_course": 4, "escalated": 3, "drifting": 2, "reconciled": 1, "aligned": 0}


def _body_sha(body: Dict[str, Any]) -> str:
    return hashlib.sha256(canonical_json_bytes({k: v for k, v in body.items() if k != "event_sha256"})).hexdigest()


def _json_safe(value: Any) -> Any:
    """Round-trip through JSON (rejecting NaN/Inf) so hashes are stable across write/read."""
    return json.loads(json.dumps(value, sort_keys=True, default=str, allow_nan=False))


@dataclass(frozen=True)
class RedThreadEvent:
    seq: int
    timestamp: str
    run_id: str
    anchor_id: str
    spec_hash: str
    stage: RedThreadStage
    status: RedThreadStatus
    req_ids: Tuple[str, ...]
    target_paths: Tuple[str, ...]
    artifact_hashes: Dict[str, str]
    metrics: Dict[str, Any]
    prev_event_sha256: str
    event_sha256: str

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self, dict_factory=lambda pairs: {k: list(v) if isinstance(v, tuple) else v for k, v in pairs})

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RedThreadEvent":
        if not isinstance(data, dict):
            raise ValueError("RedThreadEvent root must be an object.")
        strs = ("timestamp", "run_id", "anchor_id", "spec_hash", "prev_event_sha256", "event_sha256")
        if (not isinstance(data.get("seq"), int) or isinstance(data["seq"], bool) or any(not isinstance(data.get(k), str) for k in strs)
                or data.get("stage") not in STAGES or data.get("status") not in STATUSES
                or not isinstance(data.get("artifact_hashes"), dict) or not isinstance(data.get("metrics"), dict)
                or any(not isinstance(data.get(k), (list, tuple)) or not all(isinstance(x, str) for x in data[k]) for k in ("req_ids", "target_paths"))):
            raise ValueError("Malformed RedThreadEvent schema.")
        return cls(data["seq"], data["timestamp"], data["run_id"], data["anchor_id"], data["spec_hash"], data["stage"], data["status"],
                   tuple(data["req_ids"]), tuple(data["target_paths"]), dict(data["artifact_hashes"]), dict(data["metrics"]), data["prev_event_sha256"], data["event_sha256"])


class RedThreadLedger:
    """Append-only, hash-chained provenance ledger persisted at planning/red_thread.jsonl."""

    def __init__(self, repo_root: Path, run_id: str) -> None:
        self.repo_root, self.run_id = Path(repo_root), str(run_id)
        self.path = self.repo_root / LEDGER_REL_PATH

    def _read(self) -> Tuple[List[RedThreadEvent], List[str]]:
        if not self.path.exists():
            return [], []
        events: List[RedThreadEvent] = []
        errors: List[str] = []
        text = self.path.read_text(encoding="utf-8")
        lines = text.splitlines()
        for n, line in enumerate(lines, start=1):
            if not line.strip():
                errors.append(f"blank_line:{n}")
                continue
            try:
                events.append(RedThreadEvent.from_dict(json.loads(line)))
            except (ValueError, json.JSONDecodeError):
                torn = n == len(lines) and not text.endswith("\n")
                errors.append(f"torn_trailing_line:{n} (partial write; ledger NOT truncated, repair manually)" if torn else f"malformed_line:{n}")
        return events, errors

    def append(self, *, anchor_id: str, spec_hash: str, stage: RedThreadStage, status: RedThreadStatus, req_ids: Sequence[str] = (),
               target_paths: Sequence[str] = (), artifact_hashes: Optional[Dict[str, str]] = None, metrics: Optional[Dict[str, Any]] = None) -> RedThreadEvent:
        if stage not in STAGES or status not in STATUSES:
            raise ValueError(f"Invalid stage/status: {stage!r}/{status!r}")
        events, errors = self._read()
        if errors:
            raise ValueError(f"Refusing to append to corrupt ledger: {errors[0]}")
        prev = events[-1] if events else None
        body: Dict[str, Any] = {
            "seq": len(events), "timestamp": datetime.now(timezone.utc).isoformat(), "run_id": self.run_id, "anchor_id": str(anchor_id), "spec_hash": str(spec_hash),
            "stage": stage, "status": status, "req_ids": list(dict.fromkeys(map(str, req_ids))), "target_paths": list(dict.fromkeys(map(str, target_paths))),
            "artifact_hashes": _json_safe(dict(artifact_hashes or {})), "metrics": _json_safe(dict(metrics or {})),
            "prev_event_sha256": prev.event_sha256 if prev else GENESIS_HASH,
        }
        body["event_sha256"] = _body_sha(body)
        event = RedThreadEvent.from_dict(body)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(event.to_dict(), sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False) + "\n")
            fh.flush()
            os.fsync(fh.fileno())
        return event

    def tip_sha256(self) -> str:
        events, _ = self._read()
        return events[-1].event_sha256 if events else GENESIS_HASH

    def verify_chain(self, expected_tip: Optional[str] = None) -> Tuple[bool, List[str]]:
        events, errors = self._read()
        prev = GENESIS_HASH
        for i, ev in enumerate(events):
            if ev.seq != i:
                errors.append(f"seq_mismatch:{i}")
            if not hmac.compare_digest(ev.prev_event_sha256, prev):
                errors.append(f"prev_hash_mismatch:{i}")
            if not hmac.compare_digest(ev.event_sha256, _body_sha(ev.to_dict())):
                errors.append(f"event_hash_mismatch:{i}")
            prev = ev.event_sha256
        if expected_tip is not None:
            exp = str(expected_tip).strip()
            if not exp or not (hmac.compare_digest(prev, exp) or (len(exp) < len(prev) and hmac.compare_digest(prev[:len(exp)], exp))):
                errors.append("tip_mismatch")
        return (not errors, errors)

    def trace(self, req_id: Optional[str] = None) -> List[RedThreadEvent]:
        events, _ = self._read()
        return [e for e in events if req_id is None or req_id in e.req_ids]

    def coverage_summary(self, anchor: IntentAnchor) -> Dict[str, Any]:
        events = self.trace()
        wanted = [r.req_id for r in anchor.requirements]
        per_req = {rid: sorted({e.stage for e in events if rid in e.req_ids}, key=STAGES.index) for rid in wanted}
        mine = [e for e in events if e.anchor_id == anchor.anchor_id]
        latest = max(mine[-1:], key=lambda e: e.seq).status if mine else None
        worst = max((e.status for e in mine), key=lambda s: _SEVERITY[s]) if mine else None
        return {"anchor_id": anchor.anchor_id, "events": len(events), "per_req_stages": per_req,
                "uncovered_req_ids": [r for r, s in per_req.items() if not s], "latest_status": latest, "worst_status": worst}


def format_red_thread_trailers(anchor_id: str, spec_hash: str, req_ids: Sequence[str], verdict: str, ledger_tip: str) -> str:
    """Emit git/journal trailers; every value is validated single-line ASCII (no newline/trailer injection)."""
    def clean(name: str, val: Any) -> str:
        s = str(val)
        if not _TRAILER_VAL_RE.match(s) or s != s.strip():
            raise ValueError(f"Unsafe trailer value for {name}: {s!r}")
        return s
    if any("," in str(r) for r in req_ids):
        raise ValueError("Unsafe trailer value for DarkOS-Reqs: comma in req_id")
    reqs = ",".join(clean("DarkOS-Reqs", r) for r in req_ids)
    lines = [("DarkOS-Anchor-ID", clean("DarkOS-Anchor-ID", anchor_id)), ("DarkOS-Spec-Hash", clean("DarkOS-Spec-Hash", spec_hash)),
             ("DarkOS-Reqs", reqs or "none"), ("DarkOS-Alignment", clean("DarkOS-Alignment", verdict)),
             ("DarkOS-Ledger-Tip", clean("DarkOS-Ledger-Tip", str(ledger_tip)[:16]))]
    return "\n".join(f"{k}: {v}" for k, v in lines)


class RedThreadObserver:
    """on_event(node, payload) adapter bridging ShipPipeline & FactoryRuntime into RedThreadLedger."""

    def __init__(self, ledger: RedThreadLedger, anchor: IntentAnchor, downstream: Optional[Any] = None) -> None:
        self.ledger, self.anchor, self.downstream = ledger, anchor, downstream
        self.wave_req_ids: Optional[Sequence[str]] = None  # REQs owned by the wave currently executing (None => all)

    def _req_ids(self, node: str, payload: Dict[str, Any]) -> List[str]:
        """Stamp only REQs relevant to the node: explicit payload req_ids, else the current wave's; planning-level stages carry all."""
        wanted = [r.req_id for r in self.anchor.requirements]
        rel = payload.get("req_ids")
        if rel is None and node in ("worktree_swarm", "worktree_merge"):
            rel = self.wave_req_ids
        return wanted if not isinstance(rel, (list, tuple, set, frozenset)) else [r for r in wanted if r in set(map(str, rel))]

    def _status(self, payload: Dict[str, Any]) -> str:
        explicit = payload.get("status")
        if explicit in STATUSES:
            return str(explicit)
        verdict = payload.get("verdict")
        if verdict in STATUSES:
            return str(verdict)
        bad = payload.get("errors") or payload.get("error") or payload.get("halted")
        return "halted" if bad else "aligned"

    def __call__(self, node: str, payload: Dict[str, Any]) -> None:
        payload = payload if isinstance(payload, dict) else {}
        metrics = {k: v for k, v in payload.items() if isinstance(v, (str, int, float, bool, list, dict, type(None)))}
        if node in _RUNTIME_NODES:
            stage, metrics = "worktree_wave", {**metrics, "mode": "runtime_loop", "node": node}
        else:
            stage = _NODE_STAGE.get(node)
        if stage is not None:
            self.ledger.append(
                anchor_id=self.anchor.anchor_id, spec_hash=self.anchor.spec_hash, stage=stage, status=self._status(payload),  # type: ignore[arg-type]
                req_ids=self._req_ids(node, payload), target_paths=self.anchor.target_paths,
                artifact_hashes={"planning/intent_anchor.json": self.anchor.anchor_sha256}, metrics=metrics)
        if self.downstream is not None:
            self.downstream(node, payload)
