"""Integration verification suite for Fleet Drift Wave Reconciliation (Phase 56.1)."""

import argparse
from pathlib import Path
import pytest
import shutil
import tempfile

from darkos.commands.dispatch_drift import execute_drift_action, register_drift_subparsers
from darkos.control.drift_waves import CRMAIsolationError, FleetDriftReconciler
from darkos.control.scheduler import PosetWave, PosetWaveScheduler, WaveSchedulePlan
from darkos.control.workspace import WorkspaceTopologyMapper


@pytest.fixture
def mock_ecosystem(tmp_path: Path):
    """Sets up a temporary multi-domain ecosystem fixture with mock repositories."""
    eco_root = tmp_path / "ecosystem"
    # Domain 1: autonomous-ai (Tier 10 & 50)
    ai_dir = eco_root / "autonomous-ai"
    ai_dir.mkdir(parents=True)
    repo1 = ai_dir / "central_skills"
    repo1.mkdir()
    (repo1 / ".git").mkdir()
    (repo1 / "scripts").mkdir()

    repo2 = ai_dir / "agent-manager-fe"
    repo2.mkdir()
    (repo2 / ".git").mkdir()

    # Domain 2: software-engineering (Tier 20)
    se_dir = eco_root / "software-engineering"
    se_dir.mkdir(parents=True)
    repo3 = se_dir / "feed-brain-gh"
    repo3.mkdir()
    (repo3 / ".git").mkdir()

    # Domain 3: ontologies-semantics (Tier 30)
    onto_dir = eco_root / "ontologies-semantics"
    onto_dir.mkdir(parents=True)
    repo4 = onto_dir / "OntoLogic"
    repo4.mkdir()
    (repo4 / ".git").mkdir()

    # Source factory directory with canonical scripts
    factory_dir = tmp_path / "factory"
    factory_scripts = factory_dir / "scripts"
    factory_scripts.mkdir(parents=True)
    for s in ["verify_factory_compliance.sh", "factory_status.sh", "hookback.sh"]:
        (factory_scripts / s).write_text(f"#!/usr/bin/env bash\necho {s}\n")

    return eco_root, factory_dir


def test_crma_boundary_enforcement(tmp_path: Path):
    """Asserts that CRMA boundary check rejects paths outside the repository root."""
    repo_root = tmp_path / "repo_a"
    repo_root.mkdir()
    safe_file = repo_root / "scripts" / "test.sh"
    safe_file.parent.mkdir(parents=True)
    safe_file.write_text("safe")

    assert FleetDriftReconciler.assert_crma_boundary(safe_file, repo_root) == safe_file.resolve()

    escape_file = tmp_path / "escape.sh"
    escape_file.write_text("evil")
    with pytest.raises(CRMAIsolationError) as exc_info:
        FleetDriftReconciler.assert_crma_boundary(escape_file, repo_root)
    assert "CRMA Boundary Violation" in str(exc_info.value)


def test_drift_audit_and_wave_planning(mock_ecosystem):
    """Verifies drift auditing and topological wave scheduling across multi-domain nodes."""
    eco_root, factory_dir = mock_ecosystem
    reconciler = FleetDriftReconciler(
        ecosystem_root=eco_root,
        source_factory_dir=factory_dir,
    )

    drift_map, drifted = reconciler.audit_fleet_drift(provisioned_only=True)
    assert len(drift_map) == 4
    assert "feed-brain-gh" in drifted
    assert "agent-manager-fe" in drifted

    plan = reconciler.plan_drift_waves(drifted)
    assert plan.total_waves >= 2
    # Verify topological order: feed-brain-gh is upstream of OntoLogic / agent-manager-fe
    w0_repos = plan.waves[0].repo_names
    w1_repos = plan.waves[1].repo_names
    assert "feed-brain-gh" in w0_repos


def test_barrier_synchronization_and_fail_fast(mock_ecosystem):
    """Verifies that an upstream wave failure trips the circuit breaker and aborts subsequent waves."""
    eco_root, factory_dir = mock_ecosystem
    reconciler = FleetDriftReconciler(
        ecosystem_root=eco_root,
        source_factory_dir=factory_dir,
    )

    plan = WaveSchedulePlan(
        total_repos=2,
        total_waves=2,
        waves=[
            PosetWave(wave_index=0, tier_range=(10, 20), repo_names=["nonexistent-repo"]),
            PosetWave(wave_index=1, tier_range=(30, 50), repo_names=["OntoLogic"]),
        ],
    )

    report = reconciler.reconcile_all_waves(plan=plan, fail_fast=True)
    assert report.aborted_early is True
    assert "Wave 0 barrier violation" in report.abort_reason
    assert report.waves_executed == 1
    assert report.failed_count == 1
    assert len(report.results) == 1


def test_dry_run_and_live_reconciliation(mock_ecosystem):
    """Verifies dry-run simulation and live script reconciliation under CRMA boundaries."""
    eco_root, factory_dir = mock_ecosystem
    reconciler = FleetDriftReconciler(
        ecosystem_root=eco_root,
        source_factory_dir=factory_dir,
    )

    target_repo = eco_root / "software-engineering" / "feed-brain-gh"
    script_file = target_repo / "scripts" / "verify_factory_compliance.sh"
    assert not script_file.exists()

    # Dry Run
    res_dry = reconciler.reconcile_repo("feed-brain-gh", "software-engineering", 0, dry_run=True)
    assert res_dry.success is True
    assert "Would reconcile" in res_dry.stdout
    assert not script_file.exists()

    # Live Run
    res_live = reconciler.reconcile_repo("feed-brain-gh", "software-engineering", 0, dry_run=False)
    assert res_live.success is True
    assert "Reconciled" in res_live.stdout
    assert script_file.exists()
    assert (script_file.stat().st_mode & 0o111) != 0  # Executable


def test_dispatch_drift_cli(mock_ecosystem, capsys):
    """Verifies CLI registration and execution for drift-plan and drift-reconcile."""
    eco_root, factory_dir = mock_ecosystem
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="dispatch_action")
    register_drift_subparsers(sub)

    # Test drift-plan --format json
    args = parser.parse_args(["drift-plan", "--format", "json", "--ecosystem-root", str(eco_root)])
    mapper = WorkspaceTopologyMapper()
    scheduler = PosetWaveScheduler(mapper=mapper)
    code = execute_drift_action(args, mapper, scheduler, eco_root)
    assert code == 0
    captured = capsys.readouterr()
    assert '"total_waves"' in captured.out

    # Test drift-reconcile --dry-run --json
    args2 = parser.parse_args(["drift-reconcile", "--dry-run", "--json", "--ecosystem-root", str(eco_root)])
    code2 = execute_drift_action(args2, mapper, scheduler, eco_root)
    assert code2 == 0
    captured2 = capsys.readouterr()
    assert '"task_name": "drift_wave_reconciliation"' in captured2.out


def test_complexity_budget_phase_56_1():
    """Verifies that all Phase 56.1 source and test files strictly respect <= 250 LOC budget."""
    files_to_check = [
        Path("src/darkos/control/drift_waves.py"),
        Path("src/darkos/commands/dispatch_drift.py"),
        Path("test/test_fleet_drift_waves.py"),
    ]
    for f in files_to_check:
        assert f.exists(), f"File {f} not found"
        line_count = len(f.read_text().splitlines())
        assert line_count <= 250, f"File {f} has {line_count} LOC, exceeding 250 budget"
