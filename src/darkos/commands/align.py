"""DarkOS CLI: `darkos align status | trace | reconcile` (Red-Thread alignment, Phase 69.4)."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
import sys
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseCommand
from ..control.intent_anchor import IntentAnchor, load_anchor, verify_anchor
from ..control.poset_reconciler import AlignmentStratum, BoundedPosetReconciler, ReconcileBounds
from ..control.red_thread import RedThreadLedger
from ..control.trajectory import TrajectorySentinel, TrajectorySnapshot

EXIT_OK, EXIT_ERROR, EXIT_DRIFT = 0, 1, 2


def _emit(payload: Dict[str, Any], as_json: bool, text: str) -> None:
    print(json.dumps(payload, indent=2, sort_keys=True) if as_json else text)


def _touched_paths(repo: Path) -> List[str]:
    """Read-only `git status` listing of changed paths; empty when not a git repo."""
    try:
        out = subprocess.run(["git", "status", "--porcelain", "-z", "--untracked-files=all"], cwd=str(repo),
                             capture_output=True, text=True, timeout=30, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    if out.returncode != 0:
        return []
    paths: List[str] = []
    entries = out.stdout.split("\0")
    skip = False
    for ent in entries:
        if skip:
            skip = False
            continue
        if len(ent) > 3:
            paths.append(ent[3:])
            skip = ent[0] in "RC"
    return paths


def _load(repo: Path) -> Tuple[Optional[IntentAnchor], List[str]]:
    """Load and verify the sealed anchor; returns (anchor, integrity_errors)."""
    try:
        anchor = load_anchor(repo)
    except (ValueError, KeyError, TypeError) as exc:
        return None, [f"anchor_unreadable: {exc}"]
    if anchor is None:
        return None, ["missing_anchor: planning/intent_anchor.json"]
    intent = repo / "planning" / "INTENT.md"
    ok, errs = verify_anchor(anchor, None, intent.read_bytes() if intent.is_file() else None)
    return anchor, ([] if ok else errs)


def _snapshot(repo: Path, anchor: IntentAnchor, ledger: RedThreadLedger) -> TrajectorySnapshot:
    cov = ledger.coverage_summary(anchor)
    covered = [r for r, stages in cov["per_req_stages"].items() if "worktree_wave" in stages]  # only wave-stamped REQs count as covered
    return TrajectorySentinel(repo, anchor).evaluate(stage="worktree_wave", touched_paths=_touched_paths(repo),
                                                     covered_req_ids=covered, record=False)


def _snap_dict(s: TrajectorySnapshot) -> Dict[str, Any]:
    return {"verdict": s.verdict, "score": s.score, "reasons": list(s.reasons),
            "signals": {k: getattr(s.signals, k) for k in ("scope_creep", "non_goal_breach", "coverage_gap", "lock_divergence", "oscillation", "loc_creep")},
            "hard_vetoes": list(s.signals.hard_vetoes)}


def _fail(as_json: bool, errors: List[str]) -> int:
    _emit({"ok": False, "verdict": None, "errors": errors}, as_json, "Error: " + "; ".join(errors))
    return EXIT_ERROR


def _prepare(args: argparse.Namespace) -> Tuple[Path, Optional[IntentAnchor], RedThreadLedger, List[str]]:
    repo = Path(getattr(args, "repo", None) or getattr(args, "target_dir", None) or ".").resolve()
    anchor, errs = _load(repo)
    ledger = RedThreadLedger(repo, "align-cli")
    ok, lerrs = ledger.verify_chain()
    return repo, anchor, ledger, errs + ([] if ok else [f"ledger:{e}" for e in lerrs])


def run_status(args: argparse.Namespace) -> int:
    as_json = bool(getattr(args, "json", False))
    repo, anchor, ledger, errs = _prepare(args)
    if anchor is None or errs:
        return _fail(as_json, errs)
    snap = _snapshot(repo, anchor, ledger)
    cov = ledger.coverage_summary(anchor)
    payload = {"ok": snap.verdict == "aligned", "anchor_id": anchor.anchor_id, "ledger_tip": ledger.tip_sha256(),
               "chain_verified": True, "coverage": cov, "errors": [], **_snap_dict(snap)}
    _emit(payload, as_json, f"[DarkOS Align] {snap.verdict.upper()} score={snap.score:.3f} anchor={anchor.anchor_id} "
          f"events={cov['events']} uncovered={cov['uncovered_req_ids']}")
    return EXIT_OK if snap.verdict == "aligned" else EXIT_DRIFT


def run_trace(args: argparse.Namespace) -> int:
    as_json = bool(getattr(args, "json", False))
    repo, anchor, ledger, errs = _prepare(args)
    if errs:
        return _fail(as_json, errs)
    events = ledger.trace(getattr(args, "req", None))
    payload = {"ok": True, "req_id": getattr(args, "req", None), "chain_verified": True, "ledger_tip": ledger.tip_sha256(),
               "events": [e.to_dict() for e in events], "errors": []}
    lines = [f"[{e.seq}] {e.stage}:{e.status} reqs={','.join(e.req_ids)}" for e in events]
    _emit(payload, as_json, "\n".join(lines) or "(no matching Red-Thread events)")
    return EXIT_OK


def run_reconcile(args: argparse.Namespace) -> int:
    as_json, dry = bool(getattr(args, "json", False)), bool(getattr(args, "dry_run", False))
    repo, anchor, ledger, errs = _prepare(args)
    if anchor is None or errs:
        return _fail(as_json, errs)
    try:
        bounds = ReconcileBounds(max_steps=int(args.max_steps), max_seconds=float(args.max_seconds))
    except ValueError as exc:
        return _fail(as_json, [str(exc)])
    snap = _snapshot(repo, anchor, ledger)
    rec = BoundedPosetReconciler(repo, anchor, TrajectorySentinel(repo, anchor), None if dry else ledger, bounds)

    def repair(_stratum: AlignmentStratum, _snap: TrajectorySnapshot) -> Tuple[int, str, Any]:
        # Report-only: never touches the working tree (T6); human dirty files are preserved.
        return 0, "report_only: no working-tree mutation", (lambda: None)

    rep = rec.reconcile(initial_snapshot=snap, source_stratum=AlignmentStratum.TEST_LOCK, target_stratum=AlignmentStratum.WORKTREE_WAVES,
                        repair_fn=repair, reevaluate_fn=lambda: (_snapshot(repo, anchor, ledger), 1), dry_run=dry)
    payload = {"ok": rep.final_verdict == "aligned", "dry_run": dry,
               "status": rep.status, "initial_verdict": rep.initial_verdict, "final_verdict": rep.final_verdict,
               "escalation_reason": rep.escalation_reason, "tokens_used": rep.tokens_used, "errors": [],
               "steps": [{"step": s.step, "stratum": s.stratum.name, "action": s.action, "accepted": s.accepted,
                          "rolled_back": s.rolled_back, "detail": s.detail} for s in rep.steps]}
    _emit(payload, as_json, f"[DarkOS Align] reconcile {rep.status} {rep.initial_verdict}->{rep.final_verdict}")
    if rep.status == "upstream_conflict_escalate":
        return EXIT_ERROR
    return EXIT_OK if rep.final_verdict == "aligned" else EXIT_DRIFT


class AlignCommand(BaseCommand):
    """Red-Thread alignment status, lineage trace, and bounded reconciliation."""

    @property
    def name(self) -> str:
        return "align"

    @property
    def help(self) -> str:
        return "Verify Red-Thread intent alignment: status, trace, reconcile"

    def register_parser(self, subparsers: Any, parent_parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, help=self.help, parents=[parent_parser])
        subs = parser.add_subparsers(dest="align_action", help="Align action")

        def common(p: argparse.ArgumentParser) -> argparse.ArgumentParser:
            p.add_argument("--repo", type=Path, default=None, help="Target repository root")
            p.add_argument("--json", action="store_true", help="Output structured JSON")
            return p

        common(subs.add_parser("status", help="Verify anchor + ledger chain and report drift verdict"))
        common(subs.add_parser("trace", help="Print Red-Thread lineage")).add_argument("--req", default=None, help="Filter by REQ id")
        rp = common(subs.add_parser("reconcile", help="Bounded downward reconciliation (never resets dirty files)"))
        rp.add_argument("--dry-run", action="store_true", help="Inspect only; mutate nothing")
        rp.add_argument("--max-steps", type=int, default=3)
        rp.add_argument("--max-seconds", type=float, default=60.0)
        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "align_action", None)
        handlers = {"status": run_status, "trace": run_trace, "reconcile": run_reconcile}
        if action not in handlers:
            print("Usage: darkos align {status|trace|reconcile}", file=sys.stderr)
            return EXIT_ERROR
        return handlers[action](args)
