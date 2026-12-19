"""Scoped non_goal_breach repair (Phase 69.4 T4/T6): restore only breach files, refuse unsafe paths, rollback, escalate otherwise."""

from dataclasses import dataclass, field
import subprocess
import sys
import types
from pathlib import Path
from types import SimpleNamespace
from typing import Any, Dict, List

import pytest

from darkos.control.alignment_repair import ScopedNonGoalRepair
from darkos.control.red_thread import RedThreadLedger
from darkos.control.poset_reconciler import AlignmentStratum
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.llm_mock import MockLLMClient
from test_red_thread_pipeline_integration import FORBIDDEN, _FILES, _baseline, _install, _seal
from test_ship_pipeline import git_repo  # noqa: F401

STRAT = AlignmentStratum.WORKTREE_WAVES
BREACH = SimpleNamespace(signals=SimpleNamespace(hard_vetoes=("non_goal_breach",)))


@dataclass
class _R:
    task_id: str
    modified_files: List[str]
    worktree_path: Path
    tests_passed: bool = True
    tokens_used: int = 1
    error: Any = None
    worker_id: str = "w"
    branch_name: str = "b"
    duration_seconds: float = 0.0


def _git(repo: Path, *a: str) -> None:
    subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a], check=True, capture_output=True)


def _anchor(repo: Path) -> Any:
    _FILES[:] = [["src/calc.py"]]
    return _seal(repo, "a" * 64)


def _wt(tmp: Path) -> Path:
    (tmp / "wt").mkdir()
    return tmp / "wt"


def test_restores_only_breach_file_and_rolls_back(git_repo: Path, tmp_path: Path) -> None:
    anchor = _anchor(git_repo)
    (git_repo / "src/forbidden").mkdir(parents=True)
    (git_repo / FORBIDDEN).write_text("orig\n")
    _git(git_repo, "add", "-A")
    _git(git_repo, "commit", "-m", "x")
    wt = _wt(tmp_path)
    (wt / "src/forbidden").mkdir(parents=True)
    (wt / FORBIDDEN).write_text("wave edit\n")
    (wt / "src/calc.py").write_text("wave calc\n")
    (wt / "human.txt").write_text("dirty human\n")
    r = _R("t", [FORBIDDEN, "src/calc.py"], wt)
    _, detail, rollback = ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, BREACH)
    assert (wt / FORBIDDEN).read_text() == "orig\n" and r.modified_files == ["src/calc.py"]
    assert (wt / "src/calc.py").read_text() == "wave calc\n" and (wt / "human.txt").read_text() == "dirty human\n"
    rollback()
    assert (wt / FORBIDDEN).read_text() == "wave edit\n" and r.modified_files == [FORBIDDEN, "src/calc.py"]


def test_new_file_deleted_and_rollback_recreates(git_repo: Path, tmp_path: Path) -> None:
    anchor = _anchor(git_repo)
    wt = _wt(tmp_path)
    (wt / "src/forbidden").mkdir(parents=True)
    (wt / FORBIDDEN).write_text("new\n")
    r = _R("t", [FORBIDDEN], wt)
    _, _, rollback = ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, BREACH)
    assert not (wt / FORBIDDEN).exists() and r.modified_files == []
    rollback()
    assert (wt / FORBIDDEN).read_text() == "new\n"


def test_symlink_and_out_of_repo_refused(git_repo: Path, tmp_path: Path) -> None:
    anchor = _anchor(git_repo)
    wt = _wt(tmp_path)
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.py").write_text("keep\n")
    (wt / "src").mkdir()
    (wt / "src/forbidden").symlink_to(outside)
    for mods in ([FORBIDDEN], [FORBIDDEN, "../outside/secret.py"], ["/etc/passwd", FORBIDDEN]):
        r = _R("t", list(mods), wt)
        res = ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, BREACH)
        assert res[0] == 0 and res[1] == "no_safe_scoped_repair" and r.modified_files == mods
    assert (outside / "secret.py").read_text() == "keep\n"


def test_oscillation_and_missing_worktree_escalate(git_repo: Path, tmp_path: Path) -> None:
    anchor = _anchor(git_repo)
    wt = _wt(tmp_path)
    (wt / "src/forbidden").mkdir(parents=True)
    (wt / FORBIDDEN).write_text("x\n")
    r = _R("t", [FORBIDDEN], wt)
    osc = SimpleNamespace(signals=SimpleNamespace(hard_vetoes=("oscillation_limit",)))
    assert ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, osc)[1] == "no_auto_repair_configured"
    assert (wt / FORBIDDEN).exists()
    gone = _R("t", [FORBIDDEN], tmp_path / "removed")
    assert ScopedNonGoalRepair(git_repo, anchor, [gone])(STRAT, BREACH)[1] == "no_safe_scoped_repair"


def _install_wt(monkeypatch: pytest.MonkeyPatch, wt: Path, calls: List[Dict[str, Any]]) -> None:
    _install(monkeypatch, [], calls)

    class _Swarm:
        def __init__(self, repo_path, executor, llm_client, per_worker_budget, max_concurrency=4):
            pass

        async def execute_wave(self, wave, spec, lock):
            (wt / "src/forbidden").mkdir(parents=True, exist_ok=True)
            (wt / FORBIDDEN).write_text("wave\n")
            (wt / "human.txt").write_text("dirty\n")
            return [_R(n.task_id, sorted(n.owned_files) + [FORBIDDEN], wt) for n in wave]

    mod = types.ModuleType("darkos.control.worktree_swarm")
    mod.WorktreeSwarmRunner = _Swarm
    monkeypatch.setitem(sys.modules, "darkos.control.worktree_swarm", mod)


def test_pipeline_converges_and_ships_with_default_repair(git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    wt = _wt(tmp_path)
    calls: List[Dict[str, Any]] = []
    _install_wt(monkeypatch, wt, calls)
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(git_repo, milestone="M99")
    assert state["status"] == "shipped", state
    assert not (wt / FORBIDDEN).exists() and (wt / "human.txt").read_text() == "dirty\n"
    assert any(e.stage == "poset_reconcile" for e in RedThreadLedger(git_repo, "c").trace())


def test_caller_override_wins(git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    wt = _wt(tmp_path)
    _install_wt(monkeypatch, wt, [])
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False,
                         alignment_repair_fn=lambda s, n: (0, "noop", lambda: None)).run(git_repo, milestone="M99")
    assert state["status"] == "halted" and (wt / FORBIDDEN).exists()


def test_non_improving_repair_rolled_back(git_repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A repair that does not lower the potential (breach still reported) is rolled back by the reconciler and escalates."""
    base = _baseline(git_repo, monkeypatch)
    _seal(git_repo, base["spec_hash"])
    wt = _wt(tmp_path)
    _install_wt(monkeypatch, wt, [])
    orig = ScopedNonGoalRepair.__call__

    def keep_listed(self, stratum, snap):
        tokens, detail, rb = orig(self, stratum, snap)
        for r in self.results:  # sabotage: wave still reports the breach file as modified
            r.modified_files.append(FORBIDDEN)
        return tokens, detail, rb

    monkeypatch.setattr(ScopedNonGoalRepair, "__call__", keep_listed)
    state = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False).run(git_repo, milestone="M99")
    assert state["status"] == "halted"
    assert (wt / FORBIDDEN).read_text() == "wave\n" and (wt / "human.txt").read_text() == "dirty\n"
