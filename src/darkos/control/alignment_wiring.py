"""DarkOS Control Layer: Red-Thread alignment wiring for ShipPipeline (opt-in; inert without planning/intent_anchor.json)."""

from pathlib import Path
import secrets
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .alignment_diff import worker_diff
from .alignment_repair import ScopedNonGoalRepair
from .intent_anchor import IntentAnchor, load_anchor, verify_anchor
from .poset_reconciler import AlignmentStratum, BoundedPosetReconciler, ReconcileBounds, RECONCILABLE_VETOES
from .red_thread import RedThreadLedger, RedThreadObserver
from .trajectory import TrajectorySentinel, TrajectorySnapshot
from ..evolve.gate_lock import ImmutableGateLock

ALIGNMENT_GATE_PATHS: List[str] = ["planning/intent_anchor.json"] + [
    f"src/darkos/control/{m}.py" for m in ("intent_anchor", "intent_refiner", "red_thread", "trajectory", "poset_reconciler")
]
RepairFn = Callable[[AlignmentStratum, TrajectorySnapshot], Tuple[int, str, Callable[[], None]]]


class PipelineAlignment:
    """Owns anchor, ledger, observer, sentinel and reconciler for one ShipPipeline run."""

    def __init__(self, root: Path, anchor: IntentAnchor, emit: Callable[[str, Dict[str, Any]], None], repair_fn: Optional[RepairFn] = None) -> None:
        self.root, self.anchor, self.repair_fn = root, anchor, repair_fn  # None => scoped default repair per wave
        self.ledger = RedThreadLedger(root, run_id="ship-" + secrets.token_hex(6))
        self.observer = RedThreadObserver(self.ledger, anchor, downstream=emit)
        self.sentinel = TrajectorySentinel(root, anchor)
        self.verdict = "aligned"

    @classmethod
    def load(cls, root: Path, emit: Callable[[str, Dict[str, Any]], None], repair_fn: Optional[RepairFn] = None) -> Tuple[Optional["PipelineAlignment"], List[str]]:
        """Return ``(None, [])`` when no anchor exists; ``(None, errors)`` when it is malformed or fails verification."""
        try:
            anchor = load_anchor(root)
        except ValueError as exc:
            return None, [f"intent_anchor_invalid: {exc}"]
        if anchor is None:
            return None, []
        intent = root / "planning" / "INTENT.md"
        ok, errs = verify_anchor(anchor, None, intent.read_bytes() if intent.is_file() else None)
        if not ok:
            return None, [f"intent_anchor_invalid: {e}" for e in errs]
        self = cls(root, anchor, emit, repair_fn)
        chain_ok, chain_errs = self.ledger.verify_chain()  # fail closed (never truncate) before the first emit
        return (self, []) if chain_ok else (None, [f"red_thread_ledger_invalid: {e}" for e in chain_errs])

    def begin_wave(self, wave: Sequence[Any]) -> None:
        """Scope subsequent worktree_swarm/worktree_merge ledger events to the REQs owned by this wave's DAG nodes."""
        self.observer.wave_req_ids = sorted({r for n in wave for r in getattr(n, "req_ids", ())})

    def check_spec_hash(self, spec_hash: str) -> List[str]:
        return [] if spec_hash == self.anchor.spec_hash else [f"anchor_spec_hash_mismatch: {spec_hash} != {self.anchor.spec_hash}"]

    def evaluate_wave(self, dag: Any, wave: Sequence[Any], results: Sequence[Any], lock: Any, gate_lock: Any, hmac_key: Optional[bytes]) -> List[str]:
        """Probe one wave; reconcile reconcilable vetoes; return halt errors (empty means continue)."""
        # Covered = REQs with a locked test (TestLockManifest.req_coverage); the wave only reaches here when every worker's tests passed.
        green = all(getattr(r, "tests_passed", False) for r in results)
        covered = sorted(rid for rid, syms in (getattr(lock, "req_coverage", None) or {}).items() if syms) if green else []
        max_loc, diff_text = worker_diff(self.root, results)
        owned = [f for n in wave for f in n.owned_files]
        viol = [f"{v.path}: {v.reason}" for v in ImmutableGateLock.verify(self.root, gate_lock, hmac_key=hmac_key)
                if v.reason != "unexpected_gate_file"] if gate_lock is not None else []

        def probe(record: bool) -> TrajectorySnapshot:
            touched = [p for r in results for p in (getattr(r, "modified_files", None) or [])]
            return self.sentinel.evaluate(stage="worktree_wave", touched_paths=touched, covered_req_ids=covered, dag_owned_files=owned,
                                          locked_tests=list(lock.hashes), lock_violations=viol, record=record,
                                          oscillation_streak=self.sentinel.oscillation_streak(), max_modified_loc=max_loc, diff_text=diff_text)

        snap = probe(True)
        self.verdict = snap.verdict
        vetoes = set(snap.signals.hard_vetoes)
        if snap.verdict == "off_course" and vetoes and vetoes <= RECONCILABLE_VETOES:
            report = BoundedPosetReconciler(self.root, self.anchor, self.sentinel, self.ledger, ReconcileBounds()).reconcile(
                initial_snapshot=snap, source_stratum=AlignmentStratum.TASK_DAG, target_stratum=AlignmentStratum.WORKTREE_WAVES,
                repair_fn=self.repair_fn or ScopedNonGoalRepair(self.root, self.anchor, results), reevaluate_fn=lambda: (probe(False), 1))
            self.verdict = report.final_verdict
            if report.status == "converged":
                return []
            return [f"alignment reconcile {report.status}: {report.escalation_reason}"]
        return [f"alignment off_course: {'; '.join(snap.reasons)}"] if snap.verdict == "off_course" else []

    def package_alignment(self) -> Dict[str, Any]:
        return {"anchor_id": self.anchor.anchor_id, "spec_hash": self.anchor.spec_hash, "req_ids": [r.req_id for r in self.anchor.requirements],
                "verdict": self.verdict, "ledger_tip": self.ledger.tip_sha256()}
