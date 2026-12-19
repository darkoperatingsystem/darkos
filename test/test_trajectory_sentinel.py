"""Tests for Phase 69.3 TrajectorySentinel (T2b)."""
from __future__ import annotations

import hashlib
import math
from dataclasses import replace
from types import SimpleNamespace

import pytest

from darkos.control.intent_anchor import NonGoalClause, seal_anchor
from darkos.control.trajectory import (
    ALLOWED_METADATA_PATHS, IMMEDIATE_ESCALATE_VETOES, RECONCILABLE_VETOES, WEIGHTS, TrajectorySentinel,
)

INTENT = b"intent text"


@pytest.fixture
def anchor():
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, milestone="M69", phase="69.3",
                           acceptance_criteria=["REQ-001: must create src/a/b.py and return 0", "REQ-002: verify exit code == 0",
                                                "REQ-003: must create src/a/c.py", "REQ-004: must reject bad input"],
                           non_goals=["NG-001: no edits to docs/x.md"], target_paths=["src/a"])
    return seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="b" * 64)


@pytest.fixture
def repo(tmp_path):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_bytes(INTENT)
    (tmp_path / "src" / "a").mkdir(parents=True)
    return tmp_path


ALL = ["REQ-001", "REQ-002", "REQ-003", "REQ-004"]


def ev(s, **kw):
    kw.setdefault("stage", "worktree_wave")
    kw.setdefault("touched_paths", ["src/a/b.py"])
    kw.setdefault("covered_req_ids", ALL)
    return s.evaluate(**kw)


def test_weights_sum_to_one_and_partition_disjoint():
    assert math.fsum(WEIGHTS.values()) == pytest.approx(1.0, abs=1e-12)
    assert not IMMEDIATE_ESCALATE_VETOES & RECONCILABLE_VETOES


def test_clean_run_is_aligned(repo, anchor):
    snap = ev(TrajectorySentinel(repo, anchor))
    assert (snap.score, snap.verdict, snap.signals.hard_vetoes, snap.delta_score) == (0.0, "aligned", (), 0.0)


def test_exact_weighted_score(repo, anchor):
    # scope 1/2, coverage 2/4, loc 500 vs 250 -> 1.0 clipped
    snap = ev(TrajectorySentinel(repo, anchor), touched_paths=["src/a/b.py", "src/z.py"], covered_req_ids=ALL[:2], max_modified_loc=500)
    assert snap.score == pytest.approx(0.25 * 0.5 + 0.20 * 0.5 + 0.05 * 1.0)
    assert snap.verdict == "drifting"


def test_synth_acceptance_and_metadata_not_scope_creep(repo, anchor):
    s = TrajectorySentinel(repo, anchor)
    snap = ev(s, touched_paths=["test/test_acceptance_spec.py", "docs/CHANGELOG.md", "src/a/new.py"], locked_tests=["test/test_acceptance_spec.py"])
    assert snap.signals.scope_creep == 0.0
    assert "docs/CHANGELOG.md" in ALLOWED_METADATA_PATHS
    assert ev(s, touched_paths=["src/other.py"], dag_owned_files=["src/other.py"]).signals.scope_creep == 0.0


@pytest.mark.parametrize("cov,verdict", [(1, "aligned"), (0, "drifting")])
def test_threshold_boundaries(repo, anchor, cov, verdict):
    # coverage_gap weight 0.20: 1/4 missing -> 0.05, all missing -> 0.20 (boundary -> drifting)
    covered = ALL if cov else []
    assert ev(TrajectorySentinel(repo, anchor), covered_req_ids=covered).verdict == verdict
    assert ev(TrajectorySentinel(repo, anchor), covered_req_ids=ALL[:3]).verdict == "aligned"


def test_off_course_boundary_with_scope_and_coverage(repo, anchor):
    snap = ev(TrajectorySentinel(repo, anchor), touched_paths=["x.py"], covered_req_ids=[], max_modified_loc=1000)
    assert snap.score == pytest.approx(0.25 + 0.20 + 0.05) and snap.verdict == "off_course"


def test_stage_transition_resets_slope(repo, anchor):
    s = TrajectorySentinel(repo, anchor)
    ev(s, covered_req_ids=ALL[:3])                                   # 0.05
    ev(s, covered_req_ids=ALL[:2])                                   # 0.10 delta>0
    snap = ev(s, stage="worktree_merge", covered_req_ids=ALL[:1])   # new stage -> delta 0
    assert snap.delta_score == 0.0 and snap.verdict == "aligned"


def test_two_step_positive_slope_promotes_drifting(repo, anchor):
    s = TrajectorySentinel(repo, anchor)
    ev(s, covered_req_ids=[])                                        # 0.20 drifting, delta 0
    a = ev(s, covered_req_ids=[], touched_paths=["src/a/b.py", "x.py"])   # +0.125 -> drifting, 1 positive delta
    assert a.verdict == "drifting"
    b = ev(s, covered_req_ids=[], touched_paths=["x.py", "y.py"])   # +0.125 again -> promoted
    assert b.verdict == "off_course" and "positive_slope_promotion" in b.reasons


def test_probe_mode_does_not_mutate(repo, anchor):
    s = TrajectorySentinel(repo, anchor)
    ev(s, covered_req_ids=ALL[:3])
    before = (s._step, s._last_stage, s._prev_score, list(s._deltas))
    probe = ev(s, stage="poset_reconcile", covered_req_ids=[], record=False)
    assert (s._step, s._last_stage, s._prev_score, list(s._deltas)) == before
    assert probe.step_index == 1 and ev(s).step_index == 1


def test_anchor_tamper_triggers_immediate_escalate_veto(repo, anchor):
    forged = replace(anchor, target_paths=anchor.target_paths + ("src",))
    snap = ev(TrajectorySentinel(repo, forged))
    assert "anchor_tampered" in snap.signals.hard_vetoes and snap.verdict == "off_course" and snap.score >= 0.5
    (repo / "planning" / "INTENT.md").write_bytes(b"changed")
    assert "anchor_tampered" in ev(TrajectorySentinel(repo, anchor)).signals.hard_vetoes


def test_lock_divergence_veto(repo, anchor):
    snap = ev(TrajectorySentinel(repo, anchor), locked_tests=["test/t.py"], lock_violations=["test/t.py"])
    assert "lock_divergence" in snap.signals.hard_vetoes and snap.signals.lock_divergence == 1.0 and snap.verdict == "off_course"


def test_reconcilable_vetoes(repo, anchor):
    s = TrajectorySentinel(repo, anchor)
    assert not ev(s, touched_paths=["src/a/b.py"]).signals.hard_vetoes
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, acceptance_criteria=["REQ-001: must create src/a/b.py"],
                           non_goals=["NG-001: no edits to docs/x.md"], target_paths=["src/a", "docs"])
    a = seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="c" * 64)
    snap = ev(TrajectorySentinel(repo, a), touched_paths=["docs/x.md"], covered_req_ids=["REQ-001"])
    assert snap.signals.hard_vetoes == ("non_goal_breach",) and snap.verdict == "off_course"
    osc = ev(TrajectorySentinel(repo, anchor), oscillation_streak=3)
    assert osc.signals.hard_vetoes == ("oscillation_limit",) and osc.score >= 0.5
    assert not ev(TrajectorySentinel(repo, anchor), oscillation_streak=2).signals.hard_vetoes


def test_forbidden_pattern_in_diff(repo, anchor):
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.1, acceptance_criteria=["REQ-001: must create src/a/b.py"],
                           non_goals=[NonGoalClause("NG-001", "no eval", (), (r"\beval\(",))], target_paths=["src/a"])
    a = seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="c" * 64)
    snap = ev(TrajectorySentinel(repo, a), covered_req_ids=["REQ-001"], diff_text="+ x = eval(y)")
    assert "non_goal_breach" in snap.signals.hard_vetoes


def test_broken_and_intermediate_symlink_escape_triggers_veto(repo, anchor, tmp_path_factory):
    outside = tmp_path_factory.mktemp("outside")
    (repo / "src" / "a" / "broken.py").symlink_to(outside / "nope")
    (repo / "src" / "a" / "dirlink").symlink_to(outside, target_is_directory=True)
    s = TrajectorySentinel(repo, anchor)
    for p in ("src/a/broken.py", "src/a/dirlink/f.py", "../x.py", "/etc/passwd", "src/../../x.py", "src\\..\\..\\x"):
        snap = ev(s, touched_paths=[p], record=False)
        assert "symlink_escape" in snap.signals.hard_vetoes and snap.verdict == "off_course", p


def test_in_repo_symlink_checked_by_realpath(repo, anchor):
    (repo / "evil.py").write_text("x")
    (repo / "src" / "a" / "ln.py").symlink_to(repo / "evil.py")
    snap = ev(TrajectorySentinel(repo, anchor), touched_paths=["src/a/ln.py"])
    assert snap.signals.scope_creep == 1.0 and not snap.signals.hard_vetoes
