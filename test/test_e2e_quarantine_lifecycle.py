"""End-to-end integration tests for Quarantine Retention Lifecycle & Automated Maintenance (Phase 62.4)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import pytest

from darkos.commands.quarantine import QuarantineCommand
from darkos.quarantine import (
    LifecyclePolicy,
    LifecycleReport,
    PrunePolicy,
    QuarantineBudgetConfig,
    QuarantineLifecycleManager,
)


@pytest.fixture
def mock_quarantine_staging(tmp_path: Path):
    """Sets up a realistic quarantine staging environment with admitted, rejected, and scratch data."""
    q_dir = tmp_path / "quarantine"
    raw_dir = q_dir / "external_org"
    admitted_dir = q_dir / "admitted" / "fast_python"
    scratch_dir = q_dir / "scratch" / "task_123"
    archives_dir = q_dir / "archives"

    raw_dir.mkdir(parents=True)
    admitted_dir.mkdir(parents=True)
    scratch_dir.mkdir(parents=True)
    archives_dir.mkdir(parents=True)

    # 1. Admitted repository (Grade A)
    admitted_repo = admitted_dir / "perf_tool"
    admitted_repo.mkdir(parents=True)
    (admitted_repo / "main.py").write_text("def run(): pass\n" * 100)
    (admitted_repo / "scorecard.json").write_text(json.dumps({
        "scorecard": {"final_score": 95.0, "letter_grade": "A"},
        "recommended_taxonomy": "fast_python",
    }))

    # 2. Rejected repository (Grade F)
    rejected_repo = raw_dir / "broken_repo"
    rejected_repo.mkdir(parents=True)
    (rejected_repo / "broken.py").write_text("syntax error !!!\n" * 50)
    (rejected_repo / "scorecard.json").write_text(json.dumps({
        "scorecard": {"final_score": 32.0, "letter_grade": "F"},
    }))

    # 3. Scratch file
    (scratch_dir / "remediation.log").write_text("log data\n" * 80)

    return q_dir, admitted_repo, rejected_repo, scratch_dir


def test_lifecycle_models_and_policy_file(tmp_path: Path):
    """Verifies LifecyclePolicy serialization, file loading, and LifecycleReport summaries."""
    pol = LifecyclePolicy(
        budget=QuarantineBudgetConfig(max_bytes=5 * 1024**3, max_entries=200),
        prune=PrunePolicy(older_than_days=14, evict_grades=["D", "F"]),
        archive_admitted=True,
        dry_run=True,
    )

    d = pol.to_dict()
    assert d["archive_admitted"] is True
    assert d["dry_run"] is True
    assert d["prune"]["evict_grades"] == ["D", "F"]

    pol_file = tmp_path / "policy.json"
    pol_file.write_text(json.dumps(d))

    loaded_pol = LifecyclePolicy.from_file(pol_file)
    assert loaded_pol.archive_admitted is True
    assert loaded_pol.budget.max_bytes == 5 * 1024**3
    assert loaded_pol.prune.evict_grades == ["D", "F"]


def test_lifecycle_manager_dry_run(mock_quarantine_staging):
    """Verifies lifecycle run in dry-run mode leaves all files intact (Inv-Prune-Safety-62)."""
    q_dir, admitted_repo, rejected_repo, scratch_dir = mock_quarantine_staging
    manager = QuarantineLifecycleManager(quarantine_dir=q_dir)

    policy = LifecyclePolicy(archive_admitted=True, dry_run=True)
    report = manager.run(policy)

    assert report.dry_run is True
    assert admitted_repo.exists()
    assert rejected_repo.exists()
    assert scratch_dir.exists()
    assert report.prune_summary is not None
    assert report.archive_summary is not None
    assert report.archive_summary.total_archives == 1
    assert "SIMULATION / DRY RUN" in report.human_summary()


def test_lifecycle_manager_apply(mock_quarantine_staging):
    """Verifies lifecycle run with apply=True removes rejected repos, archives admitted, and updates metrics."""
    q_dir, admitted_repo, rejected_repo, scratch_dir = mock_quarantine_staging
    manager = QuarantineLifecycleManager(quarantine_dir=q_dir)

    policy = LifecyclePolicy(archive_admitted=True, dry_run=False)
    report = manager.run(policy)

    assert report.dry_run is False
    assert not rejected_repo.exists()  # Grade F evicted
    assert not scratch_dir.exists()    # Scratch cleaned
    assert not admitted_repo.exists()  # Uncompressed admitted source removed post-archive

    archive_target = q_dir / "archives" / "fast_python" / "perf_tool.tar.gz"
    assert archive_target.exists()     # Cold archive created

    assert report.prune_summary.total_pruned >= 1
    assert report.archive_summary.total_archives == 1
    assert report.total_bytes_reclaimed > 0
    assert report.post_metrics.total_bytes < report.pre_metrics.total_bytes


def test_lifecycle_manager_policy_file(mock_quarantine_staging, tmp_path: Path):
    """Verifies execution of LifecycleManager from a JSON policy file."""
    q_dir, _, _, _ = mock_quarantine_staging
    manager = QuarantineLifecycleManager(quarantine_dir=q_dir)

    pol_data = {
        "budget": {"max_bytes": 1073741824, "max_entries": 100},
        "prune": {"older_than_days": None, "evict_grades": ["F"], "prune_scratch": True},
        "archive_admitted": False,
        "dry_run": True,
    }
    policy_file = tmp_path / "quarantine_policy.json"
    policy_file.write_text(json.dumps(pol_data))

    report = manager.run_from_policy_file(policy_file, dry_run_override=True)
    assert report.dry_run is True
    assert report.archive_summary is None
    assert report.prune_summary.total_pruned >= 1


def test_cli_quarantine_clean_dispatch(mock_quarantine_staging, monkeypatch, tmp_path: Path):
    """Verifies CLI dispatch for 'darkos quarantine clean' with flags and policy manifest."""
    q_dir, _, _, _ = mock_quarantine_staging
    cmd = QuarantineCommand()

    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

    # 1. Clean via CLI flags (dry-run)
    args = parser.parse_args([
        "quarantine", "clean",
        "--quarantine-dir", str(q_dir),
        "--evict-grades", "D,F",
        "--scratch",
        "--archive-admitted",
        "--json",
    ])
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured)
    rc = cmd.execute(args)
    assert rc == 0
    data = json.loads(captured.getvalue())
    assert data["dry_run"] is True
    assert data["prune_summary"] is not None
    assert data["archive_summary"] is not None

    # 2. Clean via policy file
    pol_file = tmp_path / "test_pol.json"
    pol_file.write_text(json.dumps({"dry_run": True, "archive_admitted": False}))

    args_file = parser.parse_args([
        "quarantine", "clean",
        "--quarantine-dir", str(q_dir),
        "--policy", str(pol_file),
        "--json",
    ])
    captured_file = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured_file)
    rc_file = cmd.execute(args_file)
    assert rc_file == 0
    data_file = json.loads(captured_file.getvalue())
    assert data_file["dry_run"] is True
