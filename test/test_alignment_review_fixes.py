"""Review fixes for red-thread alignment: per-node REQ stamping, test-derived coverage, sentinel inputs, ledger fail-closed."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any, List

import pytest

from darkos.control.alignment_wiring import PipelineAlignment
from darkos.control.intent_anchor import NonGoalClause, save_anchor, seal_anchor
from darkos.control.red_thread import RedThreadLedger, RedThreadObserver
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.llm_mock import MockLLMClient
from test_red_thread_pipeline_integration import _baseline, _install, _seal
from test_ship_pipeline import git_repo  # noqa: F401

INTENT = b"intent"


def _git(repo: Path, *a: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def _anchor(repo: Path, non_goals: Any = ()) -> Any:
    spec = SimpleNamespace(domain="foundational", ambiguity_score=0.0, acceptance_criteria=["REQ-001: src/a.py must work", "REQ-002: src/b.py must work"],
                           non_goals=list(non_goals), target_paths=["src", "test"])
    (repo / "planning").mkdir(exist_ok=True)
    (repo / "planning" / "INTENT.md").write_bytes(INTENT)
    anchor = seal_anchor(spec, source_intent_sha=hashlib.sha256(INTENT).hexdigest(), spec_hash="a" * 64)
    save_anchor(repo, anchor)
    return anchor


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    (tmp_path / "README").write_text("x\n")
    return tmp_path


def _align(repo: Path, non_goals: Any = (), repair: Any = None) -> PipelineAlignment:
    _anchor(repo, non_goals)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-qm", "init")
    al, errs = PipelineAlignment.load(repo, lambda *_: None, repair)
    assert al and not errs, errs
    return al


def _run_wave(al: PipelineAlignment, repo: Path, cov: Any = None, files: Any = None) -> Any:
    snaps: List[Any] = []
    orig = al.sentinel.evaluate
    al.sentinel.evaluate = lambda **kw: snaps.append(kw) or (snaps.__setitem__(-1, (kw, orig(**kw))) or snaps[-1][1])  # type: ignore[method-assign]
    for name, text in (files or {}).items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text)
    node = SimpleNamespace(owned_files=["src/a.py"], req_ids=("REQ-001", "REQ-002"))
    res = SimpleNamespace(modified_files=["src/a.py"], worktree_path=repo, tests_passed=True)
    lock = SimpleNamespace(hashes={}, req_coverage=cov if cov is not None else {"REQ-001": ("t::a",), "REQ-002": ("t::b",)})
    errs = al.evaluate_wave(SimpleNamespace(nodes={"n": node}), [node], [res], lock, None, None)
    return errs, snaps


def test_observer_stamps_only_wave_reqs(repo: Path) -> None:
    anchor = _anchor(repo)
    ledger = RedThreadLedger(repo, "r")
    obs = RedThreadObserver(ledger, anchor)
    obs("spec_gate", {})
    obs.wave_req_ids = ["REQ-002"]
    obs("worktree_swarm", {"wave": 0})
    assert [e.req_ids for e in ledger.trace()] == [("REQ-001", "REQ-002"), ("REQ-002",)]
    assert [e.stage for e in ledger.trace("REQ-001")] == ["spec_gate"]
    cov = ledger.coverage_summary(anchor)
    assert cov["per_req_stages"] == {"REQ-001": ["spec_gate"], "REQ-002": ["spec_gate", "worktree_wave"]}


def test_coverage_gap_from_lock_req_coverage(repo: Path) -> None:
    al = _align(repo)
    _, snaps = _run_wave(al, repo, cov={"REQ-001": ("t::a",), "REQ-002": ()})
    assert snaps[0][0]["covered_req_ids"] == ["REQ-001"] and snaps[0][1].signals.coverage_gap == 0.5
    al2 = _align(repo)
    _, snaps2 = _run_wave(al2, repo)
    assert snaps2[0][1].signals.coverage_gap == 0.0


def test_forbidden_pattern_fires_through_pipeline_path(repo: Path) -> None:
    ng = NonGoalClause("NG-001", "no eval", (), (r"eval\(",))
    al = _align(repo, [ng], repair=lambda *_: (0, "noop", lambda: None))
    errs, snaps = _run_wave(al, repo, files={"src/a.py": "x = eval(y)\n"})
    assert "non_goal_breach" in snaps[0][1].signals.hard_vetoes and errs


def test_loc_creep_fires_through_pipeline_path(repo: Path) -> None:
    al = _align(repo)
    _, snaps = _run_wave(al, repo, files={"src/a.py": "x = 1\n" * 600})
    assert snaps[0][0]["max_modified_loc"] >= 600 and snaps[0][1].signals.loc_creep > 0.0


def test_oscillation_limit_veto_from_sentinel_history(repo: Path) -> None:
    al = _align(repo, repair=lambda *_: (0, "noop", lambda: None))
    al.sentinel._scores = [0.0, 0.3, 0.0, 0.3, 0.0]
    assert al.sentinel.oscillation_streak() == 3
    errs, snaps = _run_wave(al, repo)
    assert snaps[0][0]["oscillation_streak"] == 3 and "oscillation_limit" in snaps[0][1].signals.hard_vetoes and errs


def test_converged_reconcile_commits_sentinel_once(repo: Path) -> None:
    ng = NonGoalClause("NG-001", "no secret", ("src/secret.py",), ())
    box: List[Any] = []

    def repair(_s: Any, _snap: Any) -> Any:
        box[0].modified_files[:] = ["src/a.py"]
        return 0, "fixed", lambda: None

    al = _align(repo, [ng], repair=repair)
    node = SimpleNamespace(owned_files=["src/a.py"], req_ids=("REQ-001", "REQ-002"))
    res = SimpleNamespace(modified_files=["src/a.py", "src/secret.py"], worktree_path=None, tests_passed=True)
    box.append(res)
    lock = SimpleNamespace(hashes={}, req_coverage={"REQ-001": ("t::a",), "REQ-002": ("t::b",)})
    assert al.evaluate_wave(SimpleNamespace(nodes={"n": node}), [node], [res], lock, None, None) == []
    rec = [e for e in al.ledger.trace() if e.stage == "poset_reconcile"]
    assert al.sentinel._step == 2 and len(rec) == 1  # initial probe + one accepted repair step; no duplicate commit


def test_torn_ledger_halts_ship_without_truncating(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    path = git_repo / "planning" / "red_thread.jsonl"
    path.write_text('{"seq":0,"stage":"spec_g', encoding="utf-8")
    _install(monkeypatch, [], [])
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(git_repo, milestone="M99")
    assert state["status"] == "halted" and "red_thread_ledger_invalid" in state["errors"][0] and "torn_trailing_line" in state["errors"][0]
    assert path.read_text(encoding="utf-8") == '{"seq":0,"stage":"spec_g'


def test_synth_unmatched_req_is_uncovered(tmp_path: Path) -> None:
    from darkos.control.test_synth import _build_req_coverage
    (tmp_path / "test").mkdir()
    (tmp_path / "test" / "test_x.py").write_text("def test_other():\n    pass\n")
    spec = {"acceptance_criteria": ["REQ-009: something unmatched"]}
    assert _build_req_coverage(tmp_path, [Path("test/test_x.py")], spec) == {"REQ-009": ()}
