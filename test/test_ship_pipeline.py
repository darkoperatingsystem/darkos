"""End-to-end & unit tests for ShipPipeline, test lock verification, and `darkos boot --spec-to-ship`."""

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import subprocess
import sys
import types
from typing import Any, Dict, List

import pytest

from darkos.commands.boot import BootCommand
from darkos.control.llm_mock import MockLLMClient
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.synthesizer import CodeSynthesizer, TestLockViolationError, verify_lock_hashes

CRISP_INTENT = """# Intent: Calculator Feature

## 1. Problem Statement
Implement `src/calc.py` to provide deterministic arithmetic helpers.

## 5. Quantitative Acceptance Criteria
- [ ] `src/calc.py` must pass all unit tests and return exit code 0.

## 6. Non-Goals
- Do not modify unrelated CLI commands.
"""

AMBIGUOUS_INTENT = """# Intent: Vague

## Problem Statement
TBD ???

## Acceptance Criteria
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def git_repo(tmp_path: Path) -> Path:
    r = tmp_path / "repo"
    r.mkdir()
    (r / "planning").mkdir()
    (r / "planning" / "INTENT.md").write_text(CRISP_INTENT, encoding="utf-8")
    (r / "src").mkdir()
    (r / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    _git(r, "init", "-q", "-b", "main")
    _git(r, "config", "user.email", "t@example.com")
    _git(r, "config", "user.name", "t")
    _git(r, "add", "-A")
    _git(r, "-c", "commit.gpgsign=false", "commit", "-qm", "init")
    return r


def _install_phase4_5_stubs(monkeypatch: pytest.MonkeyPatch, repo: Path) -> None:
    @dataclass
    class _WorkerResult:
        task_id: str
        worker_id: str
        worktree_path: Path
        branch_name: str
        modified_files: List[str]
        tests_passed: bool
        tokens_used: int = 10
        duration_seconds: float = 0.05
        error: Any = None

    class _SwarmRunner:
        def __init__(self, repo_path, executor, llm_client, per_worker_budget, max_concurrency=4):
            self.repo_path = repo_path

        async def execute_wave(self, wave, spec, lock):
            return [
                _WorkerResult(
                    task_id=node.task_id,
                    worker_id=f"w-{node.task_id}",
                    worktree_path=self.repo_path,
                    branch_name=f"darkos/{node.task_id}",
                    modified_files=sorted(node.owned_files),
                    tests_passed=True,
                )
                for node in wave
            ]

    @dataclass
    class _MergeReport:
        success: bool = True
        conflicts: List[str] = field(default_factory=list)

    class _Merger:
        def merge_wave(self, repo_path, target_branch, results, lock):
            return _MergeReport(success=True, conflicts=[])

    @dataclass
    class _PackagingReport:
        branch: str
        commit_sha: str
        errors: List[str] = field(default_factory=list)

    class _Packager:
        def package(self, repo_path, milestone, phase, test_results, sign=True):
            return _PackagingReport(branch=f"factory/{milestone}-{phase.replace(' ', '-')}", commit_sha="abc1234")

    swarm_mod = types.ModuleType("darkos.control.worktree_swarm")
    swarm_mod.WorktreeSwarmRunner = _SwarmRunner
    merge_mod = types.ModuleType("darkos.control.worktree_merge")
    merge_mod.WorktreeMerger = _Merger
    pkg_mod = types.ModuleType("darkos.control.release_packager")
    pkg_mod.ReleasePackager = _Packager

    monkeypatch.setitem(sys.modules, "darkos.control.worktree_swarm", swarm_mod)
    monkeypatch.setitem(sys.modules, "darkos.control.worktree_merge", merge_mod)
    monkeypatch.setitem(sys.modules, "darkos.control.release_packager", pkg_mod)


def test_ship_pipeline_end_to_end_with_mock_llm(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install_phase4_5_stubs(monkeypatch, git_repo)
    events: List[str] = []
    pipeline = ShipPipeline(
        ambiguity_threshold=0.25,
        allow_mock_smt=True,
        llm_client=MockLLMClient(),
        sign=False,
        on_event=lambda node, _payload: events.append(node),
    )
    state = pipeline.run(git_repo, milestone="M99", phase="Phase 1", instruction="")
    assert state["status"] == "shipped", state
    assert state["spec_hash"]
    assert state["task_dag"]["nodes"]
    assert "test/test_acceptance_spec.py" in state["test_lock_hashes"]
    assert len(state["worktree_results"]) >= 1
    assert state["commit_sha"] == "abc1234"
    assert events == ["spec_gate", "planner_dag", "plan_graph", "test_synth", "worktree_swarm", "release_packager"]


def test_ship_pipeline_halts_on_ambiguous_spec(git_repo: Path) -> None:
    (git_repo / "planning" / "INTENT.md").write_text(AMBIGUOUS_INTENT, encoding="utf-8")
    pipeline = ShipPipeline(ambiguity_threshold=0.25, allow_mock_smt=True, llm_client=MockLLMClient())
    state = pipeline.run(git_repo, milestone="M99", phase="Phase 1")
    assert state["status"] == "spec_ambiguous"
    assert state["errors"]


def test_ship_pipeline_allows_resynth_of_prior_locked_tests(
    git_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Re-runs must rewrite existing acceptance tests without pre-P3 gate_lock sha256_mismatch."""
    _install_phase4_5_stubs(monkeypatch, git_repo)
    prior = git_repo / "test" / "test_acceptance_spec.py"
    prior.parent.mkdir(parents=True, exist_ok=True)
    prior.write_text("# prior locked body — must be replaced by Phase 3\n", encoding="utf-8")
    _git(git_repo, "add", "-A")
    _git(git_repo, "-c", "commit.gpgsign=false", "commit", "-qm", "prior acceptance lock")

    pipeline = ShipPipeline(
        ambiguity_threshold=0.25,
        allow_mock_smt=True,
        llm_client=MockLLMClient(),
        enforce_gate_lock=True,
        sign=False,
    )
    state = pipeline.run(git_repo, milestone="M99", phase="Phase 1", instruction="")
    assert state["status"] == "shipped", state
    assert "test/test_acceptance_spec.py" in state["test_lock_hashes"]
    assert "gate_lock_violation" not in state.get("errors", [])
    assert "# prior locked body" not in prior.read_text(encoding="utf-8")


def test_synthesizer_commit_active_enforces_test_lock_hashes(git_repo: Path) -> None:
    test_file = git_repo / "test" / "test_locked.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("def test_ok():\n    assert True\n", encoding="utf-8")

    import hashlib
    expected = {"test/test_locked.py": hashlib.sha256(test_file.read_bytes()).hexdigest()}
    assert verify_lock_hashes(git_repo, expected) == []

    tx = CodeSynthesizer.begin_transaction(git_repo)
    tx.snapshot_file("src/calc.py")
    (git_repo / "src" / "calc.py").write_text("def add(a, b): return a + b + 0\n", encoding="utf-8")

    # Tamper with locked test file -> commit_active must raise TestLockViolationError
    test_file.write_text("def test_ok():\n    assert False\n", encoding="utf-8")
    with pytest.raises(TestLockViolationError):
        CodeSynthesizer.commit_active(git_repo, test_lock_hashes=expected)
    CodeSynthesizer.rollback_active(git_repo)


def test_boot_cli_parses_spec_to_ship_and_dispatches(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    cmd = BootCommand()
    parent = argparse.ArgumentParser(add_help=False)
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command")
    cmd.register_parser(sub, parent)

    args = root.parse_args(["boot", str(git_repo), "--spec-to-ship", "--mock", "--ambiguity-threshold", "0.3"])
    assert args.spec_to_ship is True
    assert args.mock is True
    assert args.ambiguity_threshold == pytest.approx(0.3)

    _install_phase4_5_stubs(monkeypatch, git_repo)
    monkeypatch.setattr(
        "darkos.control.ship_pipeline.ShipPipeline.run",
        lambda self, repo_path, milestone="M1", phase="Phase 1", instruction="": {
            "status": "shipped",
            "branch": "factory/M1-P1",
            "commit_sha": "deadbeef",
            "errors": [],
        },
    )
    exit_code = cmd.execute(args)
    assert exit_code == 0
