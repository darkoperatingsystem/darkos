"""DarkOS Control Layer: bounded, downward-only poset reconciler with integer lexicographic Lyapunov potential."""
from __future__ import annotations
from dataclasses import dataclass
from enum import IntEnum
import math
from pathlib import Path
import time
from typing import Callable, List, Literal, Optional, Tuple

from .budget import BudgetExceededError, BudgetTracker
from .intent_anchor import IntentAnchor
from .red_thread import RedThreadLedger
from .trajectory import IMMEDIATE_ESCALATE_VETOES, RECONCILABLE_VETOES, AlignmentVerdict, TrajectorySentinel, TrajectorySnapshot


class AlignmentStratum(IntEnum):
    INTENT_ANCHOR = 0      # Immutable root; never mutated
    SPEC_DOCUMENT = 1      # Upstream spec; never mutated automatically
    TASK_DAG = 2
    TEST_LOCK = 3          # Immutable once sealed; never weakened
    WORKTREE_WAVES = 4
    RELEASE_ARTIFACTS = 5


ReconcileStatus = Literal["converged", "bounded_halt", "non_convergent_escalate", "upstream_conflict_escalate", "dry_run"]
Phi = Tuple[int, int, int]


@dataclass(frozen=True)
class ReconcileBounds:
    max_steps: int = 3
    max_seconds: float = 60.0
    max_tokens: int = 20_000

    def __post_init__(self) -> None:
        ints = all(isinstance(v, int) and not isinstance(v, bool) for v in (self.max_steps, self.max_tokens))
        if not ints or not 1 <= self.max_steps <= 5 or self.max_tokens < 0:
            raise ValueError("ReconcileBounds requires int 1 <= max_steps <= 5 and int max_tokens >= 0.")
        if isinstance(self.max_seconds, bool) or not isinstance(self.max_seconds, (int, float)) or not math.isfinite(self.max_seconds) or self.max_seconds <= 0:
            raise ValueError("ReconcileBounds requires finite max_seconds > 0.")


@dataclass(frozen=True)
class ReconcileStepRecord:
    step: int
    stratum: AlignmentStratum
    action: str
    potential_before: Phi
    potential_after: Phi
    accepted: bool
    rolled_back: bool
    detail: str


@dataclass(frozen=True)
class ReconcileReport:
    status: ReconcileStatus
    initial_verdict: AlignmentVerdict
    final_verdict: AlignmentVerdict
    steps: Tuple[ReconcileStepRecord, ...]
    elapsed_seconds: float
    tokens_used: int
    escalation_reason: Optional[str] = None


# Repair handler returns (tokens_spent, detail, rollback_fn). rollback_fn MUST be scoped to files snapshotted before the repair.
StratumRepairFn = Callable[[AlignmentStratum, TrajectorySnapshot], Tuple[int, str, Callable[[], None]]]


class BoundedPosetReconciler:
    """Strictly downward reconciliation governed by Phi(k) = (h_rec, u, q) in N^3, decreasing lexicographically each accepted step.

    Never runs git or touches files itself: all mutation and rollback live in the caller's ``repair_fn``.
    """

    IMMUTABLE_STRATA: Tuple[AlignmentStratum, ...] = (AlignmentStratum.INTENT_ANCHOR, AlignmentStratum.SPEC_DOCUMENT, AlignmentStratum.TEST_LOCK)

    def __init__(self, repo_root: Path, anchor: IntentAnchor, sentinel: TrajectorySentinel, ledger: Optional[RedThreadLedger] = None,
                 bounds: Optional[ReconcileBounds] = None, budget: Optional[BudgetTracker] = None) -> None:
        self.repo_root, self.anchor, self.sentinel, self.ledger = Path(repo_root), anchor, sentinel, ledger
        self.bounds, self.budget = bounds or ReconcileBounds(), budget

    @staticmethod
    def potential(snapshot: TrajectorySnapshot, discrepant_strata: int) -> Phi:
        if not math.isfinite(snapshot.score):
            raise ValueError(f"Non-finite drift score: {snapshot.score!r}")
        h_rec = sum(1 for v in snapshot.signals.hard_vetoes if v in RECONCILABLE_VETOES)
        return (h_rec, max(0, min(5, int(discrepant_strata))), int(math.ceil(max(0.0, min(1.0, snapshot.score)) * 1000)))

    def _log(self, status: str, report: ReconcileReport) -> ReconcileReport:
        if self.ledger is not None and report.status != "dry_run":
            self.ledger.append(anchor_id=self.anchor.anchor_id, spec_hash=self.anchor.spec_hash, stage="poset_reconcile", status=status,  # type: ignore[arg-type]
                               req_ids=[r.req_id for r in self.anchor.requirements], target_paths=self.anchor.target_paths,
                               artifact_hashes={"planning/intent_anchor.json": self.anchor.anchor_sha256},
                               metrics={"reconcile_status": report.status, "steps": len(report.steps), "tokens_used": report.tokens_used,
                                        "final_verdict": report.final_verdict, "escalation_reason": report.escalation_reason})
        return report

    def reconcile(self, *, initial_snapshot: TrajectorySnapshot, source_stratum: AlignmentStratum, target_stratum: AlignmentStratum,
                  repair_fn: StratumRepairFn, reevaluate_fn: Callable[[], Tuple[TrajectorySnapshot, int]], discrepant_strata: int = 1,
                  dry_run: bool = False) -> ReconcileReport:
        t0, tokens, cur = time.monotonic(), 0, initial_snapshot
        steps: List[ReconcileStepRecord] = []
        init_v = initial_snapshot.verdict

        def done(status: ReconcileStatus, reason: Optional[str] = None, ledger_status: str = "escalated") -> ReconcileReport:
            rep = ReconcileReport(status, init_v, cur.verdict, tuple(steps), time.monotonic() - t0, tokens, reason)
            return self._log("reconciled" if status == "converged" else "halted" if status == "bounded_halt" else ledger_status, rep)

        vetoes = set(initial_snapshot.signals.hard_vetoes)
        if vetoes & IMMEDIATE_ESCALATE_VETOES:
            return done("upstream_conflict_escalate", f"immediate_escalate_veto: {sorted(vetoes & IMMEDIATE_ESCALATE_VETOES)}")
        if target_stratum <= source_stratum or target_stratum in self.IMMUTABLE_STRATA:
            return done("upstream_conflict_escalate", f"invalid_target_stratum: {source_stratum.name}->{target_stratum.name}")
        if vetoes & RECONCILABLE_VETOES and target_stratum != AlignmentStratum.WORKTREE_WAVES:
            return done("upstream_conflict_escalate", "reconcilable_veto_requires_WORKTREE_WAVES")
        phi = self.potential(initial_snapshot, discrepant_strata)
        if dry_run:
            steps.append(ReconcileStepRecord(0, target_stratum, f"planned_repair:{target_stratum.name}", phi, phi, False, False, "dry_run: no mutation"))
            return done("dry_run")
        if cur.verdict == "aligned":
            return done("converged")

        for k in range(self.bounds.max_steps):
            if time.monotonic() - t0 >= self.bounds.max_seconds or tokens >= self.bounds.max_tokens:
                return done("bounded_halt", "bounds_exhausted:seconds_or_tokens")
            try:
                if self.budget is not None:
                    self.budget.before_call()
            except BudgetExceededError as exc:
                return done("bounded_halt", f"budget_exceeded: {exc.budget}")
            spent, detail, rollback = repair_fn(target_stratum, cur)
            spent = max(0, int(spent))
            tokens += spent
            if self.budget is not None:
                self.budget.record_tokens(spent)
            note: List[str] = []

            def undo() -> None:
                try:
                    rollback()
                except Exception as exc:  # rollback failure must surface, never mask the escalation
                    note.append(f"rollback_failed: {type(exc).__name__}: {exc}")

            try:
                cand, disc = reevaluate_fn()
                nxt = self.potential(cand, disc)
            except Exception as exc:
                undo()
                steps.append(ReconcileStepRecord(k, target_stratum, "repair", phi, phi, False, True, f"{detail}; reevaluate_failed: {exc}"))
                return done("non_convergent_escalate", "; ".join(["reevaluate_failed", *note]))
            new_imm = set(cand.signals.hard_vetoes) & IMMEDIATE_ESCALATE_VETOES
            over = tokens > self.bounds.max_tokens
            if new_imm or over or nxt >= phi:
                undo()
                steps.append(ReconcileStepRecord(k, target_stratum, "repair", phi, nxt, False, True, detail))
                if new_imm:
                    return done("upstream_conflict_escalate", "; ".join([f"immediate_escalate_veto: {sorted(new_imm)}", *note]))
                if over:
                    return done("bounded_halt", "; ".join(["max_tokens_exceeded", *note]))
                return done("non_convergent_escalate", "; ".join([f"non_decreasing_potential: {phi}->{nxt}", *note]))
            steps.append(ReconcileStepRecord(k, target_stratum, "repair", phi, nxt, True, False, detail))
            self.sentinel.commit(cand)
            cur, phi = cand, nxt
            if cur.verdict == "aligned":
                return done("converged")
        return done("bounded_halt", "max_steps_exhausted")
