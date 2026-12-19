"""Tests for Phase 69.3 BoundedPosetReconciler (T3a)."""
from __future__ import annotations

import hashlib
import math
from types import SimpleNamespace

import pytest

import darkos.control.poset_reconciler as pr
from darkos.control.budget import BudgetTracker
from darkos.control.intent_anchor import seal_anchor
from darkos.control.poset_reconciler import AlignmentStratum as S, BoundedPosetReconciler, ReconcileBounds
from darkos.control.red_thread import RedThreadLedger
from darkos.control.trajectory import DriftSignals, TrajectorySentinel, TrajectorySnapshot

INTENT = b"intent"
W = S.WORKTREE_WAVES


@pytest.fixture
def env(tmp_path):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_bytes(INTENT)
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, acceptance_criteria=["REQ-001: must create src/a/b.py"],
                           non_goals=["NG-001: no edits to docs/x.md"], target_paths=["src/a"])
    anchor = seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="b" * 64)
    sentinel = TrajectorySentinel(tmp_path, anchor)
    return tmp_path, anchor, sentinel, RedThreadLedger(tmp_path, "r1")


def snap(score, vetoes=(), verdict=None, stage="worktree_wave"):
    v = verdict or ("off_course" if score >= 0.5 else "drifting" if score >= 0.2 else "aligned")
    return TrajectorySnapshot(0, stage, score, v, DriftSignals(0, 0, 0, 0, 0, 0, tuple(vetoes)), 0.0, ())


def make(env, **kw):
    root, anchor, sentinel, ledger = env
    return BoundedPosetReconciler(root, anchor, sentinel, ledger, **kw)


class Repair:
    def __init__(self, results, tokens=10):
        self.results, self.tokens, self.calls, self.rollbacks = list(results), tokens, 0, 0

    def repair(self, stratum, snapshot):
        self.calls += 1
        def rb():
            self.rollbacks += 1
        return self.tokens, "fix", rb

    def reeval(self):
        return self.results.pop(0)


def run(rec, init, fake, **kw):
    kw.setdefault("source_stratum", S.TASK_DAG)
    kw.setdefault("target_stratum", W)
    return rec.reconcile(initial_snapshot=init, repair_fn=fake.repair, reevaluate_fn=fake.reeval, **kw)


def test_bounds_validation():
    for bad in (dict(max_steps=0), dict(max_steps=6), dict(max_seconds=0), dict(max_seconds=math.inf), dict(max_seconds=math.nan), dict(max_tokens=-1)):
        with pytest.raises(ValueError):
            ReconcileBounds(**bad)
    assert ReconcileBounds(max_tokens=0).max_tokens == 0


def test_potential_is_integer_and_rejects_non_finite():
    phi = BoundedPosetReconciler.potential(snap(0.2001, ["non_goal_breach", "oscillation_limit", "anchor_tampered"]), 9)
    assert phi == (2, 5, 201) and all(type(x) is int for x in phi)
    with pytest.raises(ValueError):
        BoundedPosetReconciler.potential(snap(math.nan), 1)


@pytest.mark.parametrize("veto", ["anchor_tampered", "lock_divergence", "symlink_escape"])
def test_rejects_immediate_escalate_veto(env, veto):
    f = Repair([])
    rep = run(make(env), snap(0.6, [veto]), f)
    assert rep.status == "upstream_conflict_escalate" and f.calls == 0


@pytest.mark.parametrize("src,tgt", [(S.TASK_DAG, S.TASK_DAG), (S.WORKTREE_WAVES, S.TASK_DAG), (S.INTENT_ANCHOR, S.INTENT_ANCHOR),
                                     (S.INTENT_ANCHOR, S.SPEC_DOCUMENT), (S.SPEC_DOCUMENT, S.TEST_LOCK)])
def test_rejects_upward_or_immutable_target(env, src, tgt):
    f = Repair([])
    assert run(make(env), snap(0.3), f, source_stratum=src, target_stratum=tgt).status == "upstream_conflict_escalate" and f.calls == 0


def test_reconcilable_veto_only_repairs_stratum_4(env):
    f = Repair([])
    assert run(make(env), snap(0.6, ["non_goal_breach"]), f, target_stratum=S.RELEASE_ARTIFACTS).status == "upstream_conflict_escalate"
    f = Repair([(snap(0.1), 0)])
    rep = run(make(env), snap(0.6, ["non_goal_breach"]), f)
    assert rep.status == "converged" and rep.final_verdict == "aligned" and rep.steps[0].accepted
    assert rep.steps[0].potential_before > rep.steps[0].potential_after


def test_converged_appends_ledger_and_commits_sentinel(env):
    rep = run(make(env), snap(0.4), Repair([(snap(0.1), 0)]))
    ev = env[3].trace()[-1]
    assert rep.status == "converged" and (ev.stage, ev.status) == ("poset_reconcile", "reconciled") and env[3].verify_chain()[0]
    assert env[2]._step == 1


def test_rolls_back_non_decreasing_integer_lyapunov_step(env):
    f = Repair([(snap(0.4), 1)])
    rep = run(make(env), snap(0.4), f)
    assert rep.status == "non_convergent_escalate" and f.rollbacks == 1 and rep.steps[0].rolled_back and not rep.steps[0].accepted
    assert env[2]._step == 0  # probe never mutated sentinel
    f = Repair([(snap(math.nan), 1)])
    assert run(make(env), snap(0.4), f).status == "non_convergent_escalate" and f.rollbacks == 1


def test_new_immediate_veto_after_repair_rolls_back(env):
    f = Repair([(snap(0.1, ["symlink_escape"]), 0)])
    rep = run(make(env), snap(0.4), f)
    assert rep.status == "upstream_conflict_escalate" and f.rollbacks == 1


def test_enforces_step_time_and_token_bounds(env, monkeypatch):
    seq = [(snap(0.45 - 0.01 * i), 1) for i in range(5)]
    f = Repair(seq)
    rep = run(make(env, bounds=ReconcileBounds(max_steps=2)), snap(0.5), f)
    assert rep.status == "bounded_halt" and f.calls == 2 and rep.escalation_reason == "max_steps_exhausted"
    f = Repair([(snap(0.1), 0)])
    assert run(make(env, bounds=ReconcileBounds(max_tokens=0)), snap(0.5), f).status == "bounded_halt" and f.calls == 0
    f = Repair([(snap(0.1), 0)], tokens=50)  # overspend -> rolled back
    rep = run(make(env, bounds=ReconcileBounds(max_tokens=10)), snap(0.5), f)
    assert rep.status == "bounded_halt" and f.rollbacks == 1
    ticks = iter([0.0])
    monkeypatch.setattr(pr.time, "monotonic", lambda: next(ticks, 100.0))
    f = Repair([(snap(0.1), 0)])
    assert run(make(env, bounds=ReconcileBounds(max_seconds=5)), snap(0.5), f).status == "bounded_halt" and f.calls == 0


def test_budget_tracker_integration(env):
    b = BudgetTracker(max_calls=1)
    f = Repair([(snap(0.45), 1), (snap(0.4), 1)])
    rep = run(make(env, budget=b), snap(0.5), f)
    assert rep.status == "bounded_halt" and f.calls == 1 and b.tokens_used == 10 and "budget_exceeded" in rep.escalation_reason


def test_dry_run_zero_mutation(env):
    f = Repair([])
    rep = run(make(env), snap(0.4), f, dry_run=True)
    assert rep.status == "dry_run" and f.calls == 0 and env[3].trace() == [] and not (env[0] / "planning" / "red_thread.jsonl").exists()


def test_rollback_preserves_unrelated_human_dirty_files(env):
    root = env[0]
    owned, human = root / "src_owned.txt", root / "human.txt"
    owned.write_text("orig"); human.write_text("wip")

    def repair(stratum, s):
        before = owned.read_text()
        owned.write_text("changed")
        return 1, "edit", lambda: owned.write_text(before)

    rep = make(env).reconcile(initial_snapshot=snap(0.4), source_stratum=S.TASK_DAG, target_stratum=W, repair_fn=repair,
                                        reevaluate_fn=lambda: (snap(0.4), 1))
    assert rep.status == "non_convergent_escalate" and owned.read_text() == "orig" and human.read_text() == "wip"


def test_rollback_failure_is_reported(env):
    def repair(stratum, s):
        def boom():
            raise OSError("disk")
        return 1, "x", boom
    rep = make(env).reconcile(initial_snapshot=snap(0.4), source_stratum=S.TASK_DAG, target_stratum=W, repair_fn=repair, reevaluate_fn=lambda: (snap(0.4), 1))
    assert "rollback_failed: OSError" in rep.escalation_reason


def test_already_aligned_converges_without_repair(env):
    f = Repair([])
    assert run(make(env), snap(0.0), f).status == "converged" and f.calls == 0
