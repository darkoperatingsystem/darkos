"""keep_worktrees opt-in: worktrees survive for the alignment check, repairs reach the task branch, cleanup never leaks."""

from pathlib import Path
import subprocess
import sys
import types
from types import SimpleNamespace
from typing import Any, List

import pytest

from darkos.control import alignment_wiring as aw
from darkos.control.alignment_repair import ScopedNonGoalRepair
from darkos.control.planner_dag import TaskNode
from darkos.control.poset_reconciler import AlignmentStratum
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.llm_mock import MockLLMClient
from darkos.control.worktree_merge import WorktreeMerger
from darkos.control.worktree_swarm import WorktreeSwarmRunner
from test_alignment_repair import BREACH, STRAT, _anchor
from test_red_thread_pipeline_integration import FORBIDDEN, _baseline, _install, _seal
from test_ship_pipeline import git_repo  # noqa: F401


class _Pass:
    def run_command(self, cmd: str, cwd: Path, **_kw: Any) -> SimpleNamespace:
        return SimpleNamespace(returncode=0, stdout="", stderr="")


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *a],
                          check=True, capture_output=True, text=True).stdout.strip()


def _llm(_task: Any, _wt: Path, _spec: Any) -> Any:
    return {"files": [{"path": "src/ok.py", "content": "OK = 1\n"}, {"path": FORBIDDEN, "content": "BREACH = 1\n"}]}


def _task() -> TaskNode:
    return TaskNode(task_id="t1", title="t", owned_files={"src/ok.py", FORBIDDEN})


def _run(repo: Path, **kw: Any) -> tuple[WorktreeSwarmRunner, List[Any]]:
    import asyncio
    runner = WorktreeSwarmRunner(repo, executor=_Pass(), llm_client=_llm, **kw)
    return runner, asyncio.run(runner.execute_wave([_task()], SimpleNamespace(problem_statement="x"), None))


def _wt_registered(repo: Path, wt: Path) -> bool:
    return str(wt) in _git(repo, "worktree", "list", "--porcelain")


def test_default_removes_worktrees(git_repo: Path) -> None:
    runner, (r,) = _run(git_repo)
    assert runner.keep_worktrees is False and not r.worktree_path.exists() and not _wt_registered(git_repo, r.worktree_path)
    assert r.committed_files == r.modified_files


def test_keep_retains_then_cleanup_is_idempotent(git_repo: Path) -> None:
    runner, (r,) = _run(git_repo, keep_worktrees=True)
    assert r.worktree_path.is_dir() and _wt_registered(git_repo, r.worktree_path)
    runner.cleanup_worktrees([r])
    runner.cleanup_worktrees([r])
    assert not r.worktree_path.exists() and not _wt_registered(git_repo, r.worktree_path) and git_repo.is_dir()
    runner.cleanup_worktrees([SimpleNamespace(worktree_path=git_repo)])  # never removes non-darkos dirs
    assert (git_repo / "src/calc.py").is_file()


def test_repair_reaches_task_branch_and_merge_excludes_breach(git_repo: Path) -> None:
    anchor = _anchor(git_repo)
    runner, (r,) = _run(git_repo, keep_worktrees=True)
    assert FORBIDDEN in _git(git_repo, "ls-tree", "-r", "--name-only", r.branch_name)
    _, detail, _ = ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, BREACH)
    assert detail.startswith("restored_non_goal_files") and r.modified_files == ["src/ok.py"]
    assert runner.commit_repairs([r]) == [FORBIDDEN]
    assert runner.commit_repairs([r]) == []  # nothing left to commit
    runner.cleanup_worktrees([r])
    assert FORBIDDEN not in _git(git_repo, "ls-tree", "-r", "--name-only", r.branch_name)
    rep = WorktreeMerger.merge_wave(git_repo, "factory/x", [r], None, executor=_Pass())
    assert rep.success and not (git_repo / FORBIDDEN).exists() and (git_repo / "src/ok.py").read_text() == "OK = 1\n"
    assert "src/forbidden" not in _git(git_repo, "status", "--porcelain")


def test_restores_head_content_of_existing_file(git_repo: Path) -> None:
    (git_repo / "src/forbidden").mkdir()
    (git_repo / FORBIDDEN).write_text("orig\n")
    _git(git_repo, "add", "-A")
    _git(git_repo, "commit", "-qm", "f")
    anchor = _anchor(git_repo)
    runner, (r,) = _run(git_repo, keep_worktrees=True)
    ScopedNonGoalRepair(git_repo, anchor, [r])(STRAT, BREACH)
    assert runner.commit_repairs([r]) == [FORBIDDEN]
    assert _git(git_repo, "show", f"{r.branch_name}:{FORBIDDEN}") == "orig"
    runner.cleanup_worktrees([r])


def test_commit_repairs_skips_non_swarm_paths(git_repo: Path, tmp_path: Path) -> None:
    runner = WorktreeSwarmRunner(git_repo)
    other = tmp_path / "plain"
    other.mkdir()
    r = SimpleNamespace(task_id="t", worktree_path=other, modified_files=[], committed_files=["a.py"])
    assert runner.commit_repairs([r]) == []
    assert runner.commit_repairs([SimpleNamespace(task_id="t", worktree_path=git_repo, modified_files=[], committed_files=["a.py"])]) == []


class _Breaching(WorktreeSwarmRunner):
    created: List[Path] = []

    def _apply_filtered_writes(self, wt_path, task, lock, proposed_files, gate_lock=None):  # type: ignore[no-untyped-def]
        out = super()._apply_filtered_writes(wt_path, task, lock, [{"path": p, "content": "x = 1\n"} for p in sorted(task.owned_files)], gate_lock=gate_lock)
        (wt_path / "src/forbidden").mkdir(parents=True, exist_ok=True)
        (wt_path / FORBIDDEN).write_text("BREACH\n")
        type(self).created.append(wt_path)
        return out + [FORBIDDEN]

    def _run_verification(self, wt_path, test_slice=None, **_kw):  # type: ignore[no-untyped-def]
        return True, None


class _PassMerger(WorktreeMerger):
    @staticmethod
    def merge_wave(repo_path, target_branch, results, lock=None, **kw):  # type: ignore[no-untyped-def]
        kw["executor"] = _Pass()
        return WorktreeMerger.merge_wave(repo_path, target_branch, results, lock, **kw)


def _pipe(monkeypatch: pytest.MonkeyPatch, repo: Path) -> Any:
    base = _baseline(repo, monkeypatch)
    _seal(repo, base["spec_hash"])
    _install(monkeypatch, [], [])
    from darkos.control import worktree_merge, worktree_swarm
    for name, attr, cls in (("worktree_swarm", "WorktreeSwarmRunner", _Breaching), ("worktree_merge", "WorktreeMerger", _PassMerger)):
        mod = types.ModuleType(f"darkos.control.{name}")
        mod.__dict__.update({k: v for k, v in vars(sys.modules[f"darkos.control.{name}"]).items() if k != attr})
        setattr(mod, attr, cls)
        monkeypatch.setitem(sys.modules, f"darkos.control.{name}", mod)
    _Breaching.created = []
    return ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False)


def test_pipeline_repairs_breach_ships_and_cleans(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pipe = _pipe(monkeypatch, git_repo)
    state = pipe.run(git_repo, milestone="M99")
    assert state["status"] == "shipped", state
    assert _Breaching.created and all(not p.exists() for p in _Breaching.created)
    assert not (git_repo / FORBIDDEN).exists()
    (fb,) = _git(git_repo, "branch", "--list", "factory/*", "--format=%(refname:short)").split()
    assert FORBIDDEN not in _git(git_repo, "ls-tree", "-r", "--name-only", fb)


def test_pipeline_halt_and_exception_paths_clean_up(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    pipe = _pipe(monkeypatch, git_repo)
    monkeypatch.setattr(aw.PipelineAlignment, "evaluate_wave", lambda self, *a: ["forced halt"])
    state = pipe.run(git_repo, milestone="M99")
    assert state["status"] == "halted" and _Breaching.created and all(not p.exists() for p in _Breaching.created)
    _Breaching.created.clear()

    def boom(self: Any, *a: Any) -> List[str]:
        raise RuntimeError("boom")

    monkeypatch.setattr(aw.PipelineAlignment, "evaluate_wave", boom)
    with pytest.raises(RuntimeError, match="boom"):
        pipe.run(git_repo, milestone="M99")
    assert _Breaching.created and all(not p.exists() for p in _Breaching.created)


def test_pipeline_without_anchor_keeps_default(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    seen: List[Any] = []

    class _Spy(_Breaching):
        def __init__(self, *a: Any, **k: Any) -> None:
            seen.append(k.get("keep_worktrees"))
            super().__init__(*a, **k)

    pipe = _pipe(monkeypatch, git_repo)
    (git_repo / "planning/intent_anchor.json").unlink()
    sys.modules["darkos.control.worktree_swarm"].WorktreeSwarmRunner = _Spy
    pipe.run(git_repo, milestone="M99")
    assert seen and seen[0] is False
