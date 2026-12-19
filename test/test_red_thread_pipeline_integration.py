"""Integration: ShipPipeline wired to IntentAnchor, RedThreadLedger, TrajectorySentinel, BoundedPosetReconciler (Phase 69.4 T4a)."""

from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import sys
import types
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from darkos.control import ship_pipeline as sp_mod
from darkos.control.alignment_wiring import ALIGNMENT_GATE_PATHS
from darkos.control.intent_anchor import ANCHOR_REL_PATH, save_anchor, seal_anchor
from darkos.control.llm_mock import MockLLMClient
from darkos.control.red_thread import RedThreadLedger
from darkos.control.ship_pipeline import ShipPipeline
from test_ship_pipeline import CRISP_INTENT, git_repo  # noqa: F401  (fixture re-export)

FORBIDDEN = "src/forbidden/secret.py"


def _install(monkeypatch: pytest.MonkeyPatch, extra_modified: List[str], pkg_calls: List[Dict[str, Any]]) -> None:
    @dataclass
    class _R:
        task_id: str
        modified_files: List[str]
        tests_passed: bool = True
        tokens_used: int = 1
        error: Any = None
        worker_id: str = "w"
        branch_name: str = "b"
        duration_seconds: float = 0.0

    class _Swarm:
        def __init__(self, repo_path, executor, llm_client, per_worker_budget, max_concurrency=4):
            pass

        async def execute_wave(self, wave, spec, lock):
            return [_R(n.task_id, sorted(n.owned_files) + list(extra_modified)) for n in wave]

    @dataclass
    class _Merge:
        success: bool = True
        conflicts: List[str] = field(default_factory=list)

    class _Merger:
        def merge_wave(self, repo_path, target_branch, results, lock):
            return _Merge()

    class _Pkg:
        def package(self, repo_path, milestone, phase, test_results, sign=True, alignment=None):
            pkg_calls.append({"alignment": alignment})
            return SimpleNamespace(branch="factory/x", commit_sha="abc1234", errors=[])

    for name, attr, cls in (("worktree_swarm", "WorktreeSwarmRunner", _Swarm), ("worktree_merge", "WorktreeMerger", _Merger), ("release_packager", "ReleasePackager", _Pkg)):
        mod = types.ModuleType(f"darkos.control.{name}")
        setattr(mod, attr, cls)
        monkeypatch.setitem(sys.modules, f"darkos.control.{name}", mod)


def _seal(repo: Path, spec_hash: str, *, non_goal_path: str = FORBIDDEN) -> Any:
    owned = sorted({f for n in _dag_files(repo) for f in n})
    spec = SimpleNamespace(milestone="M99", phase="Phase 1", domain="foundational", ambiguity_score=0.0, smt_verified=True,
                           acceptance_criteria=["`src/calc.py` must pass all unit tests and return exit code 0."],
                           non_goals=[f"Never touch `{non_goal_path}`"], target_paths=[*owned, "src/calc.py", "test"])
    anchor = seal_anchor(spec, source_intent_sha=hashlib.sha256((repo / "planning/INTENT.md").read_bytes()).hexdigest(), spec_hash=spec_hash)
    save_anchor(repo, anchor)
    return anchor


_FILES: List[List[str]] = []


def _dag_files(_repo: Path) -> List[List[str]]:
    return _FILES


def _baseline(repo: Path, monkeypatch: pytest.MonkeyPatch) -> Dict[str, Any]:
    _install(monkeypatch, [], [])
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(repo, milestone="M99")
    assert state["status"] == "shipped", state
    _FILES[:] = [[f for n in state["task_dag"]["nodes"].values() for f in n["owned_files"]]]
    return state


def _pipeline(**kw: Any) -> ShipPipeline:
    return ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False, **kw)


def test_no_anchor_is_inert(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: List[Dict[str, Any]] = []
    _install(monkeypatch, [], calls)
    state = _pipeline().run(git_repo, milestone="M99")
    assert state["status"] == "shipped"
    assert calls == [{"alignment": None}]
    assert not (git_repo / "planning/red_thread.jsonl").exists()


def test_aligned_run_ledger_gatelock_and_alignment_kwarg(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    anchor = _seal(git_repo, base["spec_hash"])
    (git_repo / "src/darkos/control").mkdir(parents=True)
    for p in ALIGNMENT_GATE_PATHS[1:]:
        (git_repo / p).write_text("# stub\n", encoding="utf-8")
    captured: List[Any] = []
    real = sp_mod.ImmutableGateLock.capture
    monkeypatch.setattr(sp_mod.ImmutableGateLock, "capture", classmethod(lambda cls, root, extra_paths=None, hmac_key=None: captured.append(real(root, extra_paths=extra_paths, hmac_key=hmac_key)) or captured[-1]))
    calls: List[Dict[str, Any]] = []
    _install(monkeypatch, [], calls)
    events: List[str] = []
    state = _pipeline(on_event=lambda n, _p: events.append(n)).run(git_repo, milestone="M99")
    assert state["status"] == "shipped", state
    assert events == ["spec_gate", "planner_dag", "plan_graph", "test_synth", "worktree_swarm", "release_packager"]  # downstream still sees every event
    assert set(ALIGNMENT_GATE_PATHS) <= set(captured[-1].hashes)
    ledger = RedThreadLedger(git_repo, "check")
    ok, errs = ledger.verify_chain()
    assert ok, errs
    assert {e.stage for e in ledger.trace()} >= {"spec_gate", "planner_dag", "test_synth", "worktree_wave", "release_commit"}
    al = calls[0]["alignment"]
    assert al["anchor_id"] == anchor.anchor_id and al["verdict"] == "aligned"
    # tip is captured at package time, i.e. just before the release_commit event is appended
    assert al["ledger_tip"] == ledger.trace()[-2].event_sha256 and al["req_ids"]


def test_tampered_anchor_halts(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    path = git_repo / ANCHOR_REL_PATH
    path.write_text(path.read_text(encoding="utf-8").replace('"ambiguity_score": 0.0', '"ambiguity_score": 0.01'), encoding="utf-8")
    calls: List[Dict[str, Any]] = []
    _install(monkeypatch, [], calls)
    state = _pipeline().run(git_repo, milestone="M99")
    assert state["status"] == "halted" and "intent_anchor_invalid" in state["errors"][0]
    assert calls == []


def test_spec_hash_mismatch_halts(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _baseline(git_repo, monkeypatch)
    _seal(git_repo, "f" * 64)
    state = _pipeline().run(git_repo, milestone="M99")
    assert state["status"] == "halted" and "anchor_spec_hash_mismatch" in state["errors"][0]


def test_off_course_non_convergent_halts_before_merge_and_ship(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    calls: List[Dict[str, Any]] = []
    _install(monkeypatch, [FORBIDDEN], calls)
    state = _pipeline().run(git_repo, milestone="M99")
    assert state["status"] == "halted" and state["alignment_verdict"] == "off_course"
    assert calls == []
    ledger = RedThreadLedger(git_repo, "check")
    assert ledger.verify_chain()[0]
    assert any(e.stage == "poset_reconcile" for e in ledger.trace())


def test_reconcilable_veto_converges_with_repair(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    calls: List[Dict[str, Any]] = []
    _install(monkeypatch, [FORBIDDEN], calls)
    repaired: List[int] = []
    box: Dict[str, Any] = {}

    def repair(_stratum: Any, _snap: Any):
        for r in box["results"]:
            r.modified_files[:] = [f for f in r.modified_files if f != FORBIDDEN]
        repaired.append(1)
        return 0, "removed forbidden edit", lambda: None

    from darkos.control import alignment_wiring as aw
    orig = aw.PipelineAlignment.evaluate_wave
    monkeypatch.setattr(aw.PipelineAlignment, "evaluate_wave", lambda self, dag, wave, results, *a: box.update(results=results) or orig(self, dag, wave, results, *a))
    state = _pipeline(alignment_repair_fn=repair).run(git_repo, milestone="M99")
    assert repaired and state["status"] == "shipped", state
    assert calls[0]["alignment"]["verdict"] in {"aligned", "drifting", "off_course"}
    assert RedThreadLedger(git_repo, "check").verify_chain()[0]
