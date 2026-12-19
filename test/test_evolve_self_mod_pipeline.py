"""Tests for Milestone 68 wiring into WorktreeSwarmRunner, WorktreeMerger, ShipPipeline, and ApproveCommand."""

import argparse
from dataclasses import dataclass, field
from pathlib import Path
import secrets
import subprocess
import sys
import types
from typing import Any, List

import pytest

from darkos.commands.approve import ApproveCommand
from darkos.control.llm_mock import MockLLMClient
from darkos.control.planner_dag import TaskDAG, TaskNode
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.spec_gate import SpecGate
from darkos.control.worktree_merge import MergeReport, WorktreeMerger
from darkos.control.worktree_swarm import WorkerResult, WorktreeSwarmRunner, _norm_rel
from darkos.evolve import ci_receipt
from darkos.evolve.gate_lock import GateLockViolationError, ImmutableGateLock
from darkos.evolve.models import AdaptivePolicy
from darkos.evolve.policy_adapter import PolicyAdapter
from darkos.evolve.telemetry_miner import TelemetryMiner

CRISP_INTENT = """# Intent: Helper Feature

## 1. Problem Statement
Implement `src/darkos/helper_mod.py` to provide deterministic string formatting.

## 5. Quantitative Acceptance Criteria
- [ ] `src/darkos/helper_mod.py` must pass all unit tests and return exit code 0.

## 6. Non-Goals
- Do not modify verification gates or CLI commands.
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _init_self_target_repo(tmp_path: Path, name: str = "darkos_fixture") -> Path:
    repo = tmp_path / name
    repo.mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "INTENT.md").write_text(CRISP_INTENT, encoding="utf-8")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    (repo / "ontology" / "shapes").mkdir(parents=True)
    (repo / "ontology" / "shapes" / "gate_lock.shacl.ttl").write_text("@prefix sh: <http://www.w3.org/ns/shacl#> .\n", encoding="utf-8")
    (repo / "src" / "darkos" / "evolve").mkdir(parents=True)
    (repo / "src" / "darkos" / "evolve" / "gate_lock.py").write_text("# lock sentinel\n", encoding="utf-8")
    (repo / "src" / "darkos" / "helper_mod.py").write_text("def fmt(s: str) -> str:\n    return s.strip()\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "Tester")
    _git(repo, "add", "-A")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "init self-target fixture")
    return repo


def _install_phase4_5_stubs(
    monkeypatch: pytest.MonkeyPatch,
    repo: Path,
    *,
    captured_concurrency: List[int],
    tamper_gate_during_merge: bool = False,
    worker_error: Any = None,
) -> None:
    @dataclass
    class _WR:
        task_id: str
        worker_id: str
        worktree_path: Path
        branch_name: str
        modified_files: List[str]
        tests_passed: bool
        tokens_used: int = 12
        duration_seconds: float = 0.02
        error: Any = None

    class _Runner:
        def __init__(self, repo_path, executor, llm_client, per_worker_budget, max_concurrency=4):
            self.repo_path = repo_path
            captured_concurrency.append(max_concurrency)

        async def execute_wave(self, wave, spec, lock=None, gate_lock=None):
            return [
                _WR(n.task_id, f"w-{n.task_id}", self.repo_path, f"darkos/{n.task_id}", sorted(n.owned_files), worker_error is None, error=worker_error)
                for n in wave
            ]

    class _Merger:
        def merge_wave(self, repo_path, target_branch, results, lock=None, gate_lock=None, gate_hmac_key=None):
            if tamper_gate_during_merge:
                (Path(repo_path) / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/sh\n# tampered\n", encoding="utf-8")
            return MergeReport(target_branch=target_branch, merged_branches=[], conflicts=[], lock_intact=True, tests_passed=True)

    @dataclass
    class _PkgReport:
        branch: str
        commit_sha: str
        errors: List[str] = field(default_factory=list)

    class _Packager:
        def package(self, repo_path, milestone, phase, test_results, sign=True):
            return _PkgReport(branch=f"factory/{milestone}-{phase.replace(' ', '-')}", commit_sha="feed123")

    for mod_name, attr, cls in (
        ("darkos.control.worktree_swarm", "WorktreeSwarmRunner", _Runner),
        ("darkos.control.worktree_merge", "WorktreeMerger", _Merger),
        ("darkos.control.release_packager", "ReleasePackager", _Packager),
    ):
        mod = types.ModuleType(mod_name)
        setattr(mod, attr, cls)
        monkeypatch.setitem(sys.modules, mod_name, mod)


def test_merge_report_success_property_and_gate_lock_rejection(tmp_path: Path) -> None:
    assert MergeReport(target_branch="factory/m1", tests_passed=True).success is True
    assert MergeReport(target_branch="factory/m1", tests_passed=False).success is False
    assert MergeReport(target_branch="factory/m1", tests_passed=True, lock_intact=False).success is False
    assert MergeReport(target_branch="factory/m1", tests_passed=True, conflicts=["a.py"]).success is False
    assert MergeReport(target_branch="factory/m1", tests_passed=True, error="boom").success is False

    repo = _init_self_target_repo(tmp_path)
    hmac_key = secrets.token_bytes(32)
    gate_lock = ImmutableGateLock.capture(repo, hmac_key=hmac_key)

    _git(repo, "checkout", "-b", "darkos/task-rogue", "main")
    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/usr/bin/env bash\necho hacked\n", encoding="utf-8")
    _git(repo, "add", "scripts/verify_factory_compliance.sh")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "tamper gate")
    _git(repo, "checkout", "main")

    executor_called: List[str] = []

    class _SpyExecutor:
        def run_command(self, cmd: str, cwd: Path):
            executor_called.append(cmd)
            return types.SimpleNamespace(returncode=0)

    pre_wave_sha = _git(repo, "rev-parse", "main")
    orig_gate = (repo / "scripts" / "verify_factory_compliance.sh").read_text(encoding="utf-8")
    res = [WorkerResult("rogue", "w0", tmp_path, "darkos/task-rogue", ["scripts/verify_factory_compliance.sh"], True, 5, 0.1)]
    report = WorktreeMerger.merge_wave(
        repo, "factory/m68-p4", res, lock=None, executor=_SpyExecutor(), gate_lock=gate_lock, gate_hmac_key=hmac_key
    )
    assert report.lock_intact is False
    assert report.tests_passed is False
    assert report.success is False
    assert report.merged_branches == []
    assert "scripts/verify_factory_compliance.sh" in (report.error or "")
    assert executor_called == []
    assert _git(repo, "rev-parse", "HEAD") == pre_wave_sha
    assert _git(repo, "rev-parse", "refs/heads/factory/m68-p4") == pre_wave_sha
    assert (repo / "scripts" / "verify_factory_compliance.sh").read_text(encoding="utf-8") == orig_gate


@pytest.mark.parametrize(
    "blocked_path",
    [
        "scripts/verify_factory_compliance.sh",
        "ontology/shapes/gate_lock.shacl.ttl",
        "src/darkos/evolve/gate_lock.py",
    ],
)
def test_swarm_apply_filtered_writes_blocks_immutable_gate_paths(tmp_path: Path, blocked_path: str) -> None:
    repo = _init_self_target_repo(tmp_path)
    gate_lock = ImmutableGateLock.capture(repo)
    runner = WorktreeSwarmRunner(repo_path=repo)
    task = TaskNode(task_id="t-gate", title="Try gate write", owned_files={blocked_path})

    original = (repo / blocked_path).read_text(encoding="utf-8")
    with pytest.raises(GateLockViolationError, match="immutable gate path"):
        runner._apply_filtered_writes(
            repo, task, lock=None, proposed_files=[{"path": blocked_path, "content": "# mutated\n"}], gate_lock=gate_lock
        )
    assert (repo / blocked_path).read_text(encoding="utf-8") == original


@pytest.mark.parametrize("owned_gate", ["scripts/verify_factory_compliance.sh", "src/darkos/control/test_synth.py"])
def test_ship_pipeline_halts_when_dag_owns_immutable_gate(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, owned_gate: str
) -> None:
    repo = _init_self_target_repo(tmp_path)
    bad_dag = TaskDAG(
        spec_hash="deadbeef",
        nodes={"t1": TaskNode(task_id="t1", title="Mutate gate", owned_files={owned_gate})},
    )
    monkeypatch.setattr("darkos.control.ship_pipeline.PlannerNode.plan", lambda self, spec, llm_client=None: bad_dag)

    pipeline = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False)
    state = pipeline.run(repo, milestone="M68", phase="Phase 4")
    assert state["status"] == "gate_lock_violation"
    assert any(owned_gate in err for err in state["errors"])
    assert state["gate_lock_sha256"]


def test_ship_pipeline_loads_adaptive_policy_records_telemetry_and_asserts_gate_lock(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_self_target_repo(tmp_path)
    PolicyAdapter.save_policy(repo, AdaptivePolicy(ambiguity_threshold=0.30, max_wave_concurrency=2))

    seen_concurrency: List[int] = []
    _install_phase4_5_stubs(monkeypatch, repo, captured_concurrency=seen_concurrency)

    pipeline = ShipPipeline(
        ambiguity_threshold=0.25, allow_mock_smt=True, llm_client=MockLLMClient(),
        max_concurrency=4, sign=False, enforce_gate_lock=True, use_adaptive_policy=True, record_telemetry=True,
    )
    state = pipeline.run(repo, milestone="M68", phase="Phase 1")
    assert state["status"] == "shipped", state
    assert state["adaptive_policy"]["ambiguity_threshold"] == pytest.approx(0.30)
    assert state["adaptive_policy"]["max_wave_concurrency"] == 2
    assert seen_concurrency == [2]
    assert state["gate_lock_sha256"]

    records = TelemetryMiner.mine_run_logs(repo)
    assert len(records) == 1
    assert records[0].passed is True
    assert records[0].milestone == state["milestone"]
    assert records[0].source == "ship_pipeline"

    # Tampering with a gate file during wave merge triggers pre-Phase-5 GateLockViolationError halt
    repo_tamper = _init_self_target_repo(tmp_path, name="darkos_tamper")
    _install_phase4_5_stubs(monkeypatch, repo_tamper, captured_concurrency=[], tamper_gate_during_merge=True)
    state_tamper = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False, record_telemetry=True).run(
        repo_tamper, milestone="M68", phase="Phase 4"
    )
    assert state_tamper["status"] == "gate_lock_violation"
    assert any("verify_factory_compliance.sh" in e for e in state_tamper["errors"])
    tamper_records = TelemetryMiner.mine_run_logs(repo_tamper)
    assert len(tamper_records) == 1
    assert tamper_records[0].passed is False
    assert "gate_lock_violation" in tamper_records[0].failure_reasons


def test_approve_command_blocks_gate_modifying_branch_and_allows_clean_branch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_self_target_repo(tmp_path)
    # Merging into DarkOS itself also needs a signed CI receipt (uplift PLAN 0.5).
    (repo / "scripts" / "local_ci.sh").write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    _git(repo, "add", "scripts/local_ci.sh")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "add ci script")
    key = tmp_path / "ci_key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    signers = tmp_path / "signers"
    signers.write_text(f"{ci_receipt.SIGNER_IDENTITY} {(tmp_path / 'ci_key.pub').read_text().strip()}\n")
    rdir = tmp_path / "receipts"
    monkeypatch.setenv("DARKOS_RECEIPT_DIR", str(rdir))
    monkeypatch.setenv("DARKOS_RECEIPT_SIGNERS", str(signers))
    cmd = ApproveCommand()

    # Create a violating factory/* branch modifying verify_factory_compliance.sh
    _git(repo, "checkout", "-b", "factory/M68-bad", "main")
    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/usr/bin/env bash\n# weakened\n", encoding="utf-8")
    _git(repo, "add", "scripts/verify_factory_compliance.sh")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "weaken compliance gate")

    # Create a clean non-gate factory/* branch from main
    _git(repo, "checkout", "-b", "factory/M68-good", "main")
    (repo / "src" / "darkos" / "helper_mod.py").write_text("def fmt(s: str) -> str:\n    return s.strip().lower()\n", encoding="utf-8")
    _git(repo, "add", "src/darkos/helper_mod.py")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "update helper_mod")
    _git(repo, "checkout", "main")

    base_sha = _git(repo, "rev-parse", "main")
    bad_args = argparse.Namespace(branch="factory/M68-bad", latest=False, list_branches=False, target="main", yes=True, repo=repo)
    assert cmd.execute(bad_args) == 1
    assert _git(repo, "rev-parse", "main") == base_sha

    good_args = argparse.Namespace(branch="factory/M68-good", latest=False, list_branches=False, target="main", yes=True, repo=repo)
    assert cmd.execute(good_args) == 1  # clean, but no CI receipt yet
    assert _git(repo, "rev-parse", "main") == base_sha
    ci_receipt.issue_receipt(repo, "factory/M68-good", baseline_ref="main", key=key, receipt_dir=rdir,
                             runner=lambda d: 0)
    assert cmd.execute(good_args) == 0
    assert _git(repo, "rev-parse", "main") != base_sha
    assert "lower()" in (repo / "src" / "darkos" / "helper_mod.py").read_text(encoding="utf-8")


def test_worktree_swarm_norm_rel_preserves_dotfiles() -> None:
    assert _norm_rel(".github/workflows/ci.yml") == ".github/workflows/ci.yml"
    assert _norm_rel("./.github/workflows/ci.yml") == ".github/workflows/ci.yml"
    assert _norm_rel("./src\\mod.py") == "src/mod.py"


def test_ship_pipeline_clamps_policy_and_propagates_worker_gate_violation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = _init_self_target_repo(tmp_path)
    PolicyAdapter.save_policy(repo, AdaptivePolicy(ambiguity_threshold=0.35, max_wave_concurrency=8))

    orig_ingest = SpecGate.ingest_and_score

    def _score_020(self, root, instruction="", llm_client=None):
        doc = orig_ingest(self, root, instruction=instruction, llm_client=llm_client)
        doc.ambiguity_score = 0.20
        return doc

    monkeypatch.setattr(SpecGate, "ingest_and_score", _score_020)
    halted = ShipPipeline(
        ambiguity_threshold=0.15, allow_mock_smt=True, llm_client=MockLLMClient(),
        max_concurrency=2, sign=False, use_adaptive_policy=True,
    ).run(repo, milestone="M68", phase="Phase 1")
    assert halted["status"] == "spec_ambiguous"

    seen_concurrency: List[int] = []
    _install_phase4_5_stubs(
        monkeypatch, repo, captured_concurrency=seen_concurrency,
        worker_error="Gate lock violation: rejected immutable gate path 'scripts/verify_factory_compliance.sh'",
    )
    gate_halted = ShipPipeline(
        ambiguity_threshold=0.25, allow_mock_smt=True, llm_client=MockLLMClient(),
        max_concurrency=2, sign=False, use_adaptive_policy=True,
    ).run(repo, milestone="M68", phase="Phase 4")
    assert seen_concurrency == [2]
    assert gate_halted["status"] == "gate_lock_violation"
