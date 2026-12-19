"""DarkOS Control Layer: deterministic Trajectory Drift Sentinel (6 weighted signals, partitioned hard vetoes)."""
from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import math
import re
from typing import Dict, FrozenSet, List, Literal, Optional, Sequence, Set, Tuple

from .intent_anchor import IntentAnchor, _norm_posix_rel, verify_anchor
from .red_thread import RedThreadStage

AlignmentVerdict = Literal["aligned", "drifting", "off_course"]

WEIGHTS: Dict[str, float] = {
    "scope_creep": 0.25, "non_goal_breach": 0.25, "coverage_gap": 0.20,
    "lock_divergence": 0.15, "oscillation": 0.10, "loc_creep": 0.05,
}  # Sum == 1.00
ALLOWED_METADATA_PATHS: FrozenSet[str] = frozenset({
    "planning/intent_anchor.json", "planning/red_thread.jsonl", "docs/CHANGELOG.md", "docs/capabilities.json", "docs/CAPABILITIES.md",
})
IMMEDIATE_ESCALATE_VETOES: FrozenSet[str] = frozenset({"anchor_tampered", "lock_divergence", "symlink_escape"})
RECONCILABLE_VETOES: FrozenSet[str] = frozenset({"non_goal_breach", "oscillation_limit"})
OSCILLATION_LIMIT = 3


@dataclass(frozen=True)
class DriftSignals:
    scope_creep: float
    non_goal_breach: float
    coverage_gap: float
    lock_divergence: float
    oscillation: float
    loc_creep: float
    hard_vetoes: Tuple[str, ...] = ()


@dataclass(frozen=True)
class TrajectorySnapshot:
    step_index: int
    stage: RedThreadStage
    score: float
    verdict: AlignmentVerdict
    signals: DriftSignals
    delta_score: float
    reasons: Tuple[str, ...]


def _clip(x: float) -> float:
    return 0.0 if not math.isfinite(x) or x < 0.0 else min(1.0, float(x))


def _under(path: str, entries: Set[str]) -> bool:
    """True iff ``path`` equals an entry or lies beneath an entry directory."""
    return any(path == e or path.startswith(e + "/") for e in entries)


class TrajectorySentinel:
    """Deterministic multi-signal drift evaluator with partitioned hard vetoes, probe mode, and stage-aware slope promotion."""

    ALIGNED_MAX: float = 0.20
    DRIFTING_MAX: float = 0.50

    def __init__(self, repo_root: Path, anchor: IntentAnchor, hmac_key: Optional[bytes] = None) -> None:
        self.repo_root, self.anchor, self.hmac_key = Path(repo_root), anchor, hmac_key
        self._step, self._last_stage, self._prev_score = 0, None, 0.0
        self._deltas: List[float] = []
        self._scores: List[float] = []  # recorded (committed) scores, newest last

    def canonicalize_rel_path(self, raw_path: str) -> Tuple[Optional[str], Optional[str]]:
        """Return ``(lexical_rel, realpath_rel)``; ``(None, None)`` on '..', absolute, out-of-repo or symlink-escaping paths.

        Mirrors evolve/gate_lock.py: resolve(strict=False) follows broken and intermediate-directory symlinks;
        the realpath must stay inside the repo root. Both lexical and real paths are scope-checked by the caller.
        """
        try:
            norm = _norm_posix_rel(raw_path)
            root = self.repo_root.resolve()
            resolved = (root / norm).resolve(strict=False)
            if not resolved.is_relative_to(root):
                return None, None
            real = resolved.relative_to(root).as_posix()
            if real == ".":
                return None, None
            return norm, real
        except (ValueError, OSError, RuntimeError, TypeError):
            return None, None

    def _non_goal_hits(self, paths: Sequence[str], diff_text: str) -> int:
        hits = 0
        for ng in self.anchor.non_goals:
            forbidden = set(ng.forbidden_paths)
            hits += sum(1 for p in paths if _under(p, forbidden))
            for pat in ng.forbidden_patterns:
                try:
                    hits += 1 if diff_text and re.search(pat, diff_text) else 0
                except re.error:
                    hits += 1  # fail closed on an uncompilable pattern
        return hits

    def evaluate(
        self,
        *,
        stage: RedThreadStage,
        touched_paths: Sequence[str],
        covered_req_ids: Sequence[str],
        dag_owned_files: Sequence[str] = (),
        locked_tests: Sequence[str] = (),
        lock_violations: Sequence[str] = (),
        oscillation_streak: int = 0,
        max_modified_loc: int = 0,
        loc_budget: int = 250,
        diff_text: str = "",
        record: bool = True,
    ) -> TrajectorySnapshot:
        vetoes: Set[str] = set()
        reasons: List[str] = []
        intent = self.repo_root / "planning" / "INTENT.md"
        ok, errs = verify_anchor(self.anchor, self.hmac_key, intent.read_bytes() if intent.is_file() else None)
        if not ok:
            vetoes.add("anchor_tampered")
            reasons.append("anchor_tampered: " + ",".join(errs))

        allowed: Set[str] = set(self.anchor.target_paths) | set(ALLOWED_METADATA_PATHS)
        for raw in (*dag_owned_files, *locked_tests):
            try:
                allowed.add(_norm_posix_rel(raw))
            except ValueError:
                reasons.append(f"ignored_unsafe_allowed_path: {raw!r}")
        in_scope, checked = 0, []
        for raw in touched_paths:
            norm, real = self.canonicalize_rel_path(raw)
            if norm is None or real is None:
                vetoes.add("symlink_escape")
                reasons.append(f"symlink_escape: {raw!r}")
                continue
            checked.extend({norm, real})
            in_scope += _under(norm, allowed) and _under(real, allowed)
        total = len(touched_paths)
        scope = _clip((total - in_scope) / total) if total else 0.0
        if scope > 0.0:
            reasons.append(f"scope_creep={scope:.3f}")

        hits = self._non_goal_hits(checked, diff_text)
        ng = _clip(hits / max(1, total)) if hits else 0.0
        if hits:
            vetoes.add("non_goal_breach")
            reasons.append(f"non_goal_breach: {hits} hit(s)")
        wanted = [r.req_id for r in self.anchor.requirements]
        cov = _clip(sum(1 for r in wanted if r not in set(covered_req_ids)) / len(wanted)) if wanted else 0.0
        lock = _clip(len(lock_violations) / max(1, len(locked_tests))) if lock_violations else 0.0
        if lock_violations:
            vetoes.add("lock_divergence")
            reasons.append(f"lock_divergence: {len(lock_violations)} violation(s)")
        osc = _clip(oscillation_streak / OSCILLATION_LIMIT)
        if oscillation_streak >= OSCILLATION_LIMIT:
            vetoes.add("oscillation_limit")
            reasons.append(f"oscillation_limit: streak={oscillation_streak}")
        loc = _clip((max_modified_loc - loc_budget) / loc_budget) if loc_budget > 0 and max_modified_loc > loc_budget else 0.0

        sig = DriftSignals(scope, ng, cov, lock, osc, loc, tuple(sorted(vetoes)))
        score = round(math.fsum(w * getattr(sig, k) for k, w in WEIGHTS.items()), 9)
        if vetoes:
            score = max(score, self.DRIFTING_MAX)
        verdict: AlignmentVerdict = "off_course" if score >= self.DRIFTING_MAX else "drifting" if score >= self.ALIGNED_MAX else "aligned"

        same_stage = stage == self._last_stage
        delta = round(score - self._prev_score, 9) if same_stage else 0.0
        history = ([*self._deltas, delta] if same_stage else [delta])[-2:]
        if verdict == "drifting" and len(history) == 2 and all(d > 0.0 for d in history):
            verdict = "off_course"
            reasons.append("positive_slope_promotion")
        snap = TrajectorySnapshot(self._step, stage, score, verdict, sig, delta, tuple(reasons))
        if record:
            self._commit(snap, history)
        return snap

    def _commit(self, snap: TrajectorySnapshot, history: List[float]) -> None:
        self._step, self._last_stage, self._prev_score, self._deltas = self._step + 1, snap.stage, snap.score, history
        self._scores = [*self._scores, snap.score][-32:]

    def oscillation_streak(self) -> int:
        """Trailing count of consecutive direction reversals (up/down/up...) in the recorded score history."""
        deltas = [round(b - a, 9) for a, b in zip(self._scores, self._scores[1:]) if b != a]
        streak = 0
        for newer, older in zip(reversed(deltas), reversed(deltas[:-1])):
            if (newer > 0) == (older > 0):
                break
            streak += 1
        return streak

    def commit(self, snap: TrajectorySnapshot) -> None:
        """Record a previously probed snapshot (``record=False``) into the sentinel history."""
        same = snap.stage == self._last_stage
        self._commit(snap, ([*self._deltas, snap.delta_score] if same else [0.0])[-2:])
