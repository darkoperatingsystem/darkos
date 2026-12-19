"""Unit and integration tests for quarantine candidate eviction and pruning (Standard 50)."""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import pytest
import sys

from darkos.commands.quarantine import QuarantineCommand
from darkos.quarantine import (
    PrunePolicy,
    PruneRecord,
    PruneSummary,
    QuarantinePruner,
)


def _create_mock_repo(user_dir: Path, name: str, grade: str, days_old: float = 0.0) -> Path:
    repo_dir = user_dir / name
    repo_dir.mkdir(parents=True, exist_ok=True)
    (repo_dir / "src").mkdir(exist_ok=True)
    (repo_dir / "src" / "main.py").write_text("print('hello')", encoding="utf-8")
    scorecard = {"repo_name": name, "grade": grade, "composite_score": 75.0}
    (repo_dir / ".darkos_scorecard.json").write_text(json.dumps(scorecard), encoding="utf-8")

    if days_old > 0:
        past_time = datetime.now(timezone.utc).timestamp() - (days_old * 86400.0)
        os.utime(repo_dir, (past_time, past_time))
    return repo_dir


def test_prune_models():
    policy = PrunePolicy(
        older_than_days=14,
        evict_grades=["D", "F"],
        prune_orphans=True,
        prune_scratch=True,
        force_admitted=False,
        dry_run=True,
    )
    d = policy.to_dict()
    assert d["older_than_days"] == 14
    assert d["evict_grades"] == ["D", "F"]
    p_rec = PrunePolicy.from_dict(d)
    assert p_rec.prune_orphans is True

    record = PruneRecord(
        name="test-repo",
        path=Path("/tmp/test-repo"),
        category="raw_crawls",
        grade="F",
        reason="REJECTED_GRADE_F",
        bytes_reclaimed=4096,
        files_removed=3,
        pruned=True,
    )
    r_d = record.to_dict()
    assert r_d["name"] == "test-repo"
    assert r_d["human_bytes_reclaimed"] == "4 KB" or "4.00 KB" in r_d["human_bytes_reclaimed"]

    summary = PruneSummary(
        total_candidates=10,
        total_pruned=2,
        total_bytes_reclaimed=8192,
        total_files_removed=6,
        dry_run=True,
        records=[record],
    )
    s_d = summary.to_dict()
    assert s_d["total_pruned"] == 2
    assert "DRY RUN" in summary.human_summary()


def test_prune_grade_eviction(tmp_path: Path):
    quarantine_root = tmp_path / "quarantine"
    user_dir = quarantine_root / "bsommers"

    _create_mock_repo(user_dir, "repo_a", grade="A")
    _create_mock_repo(user_dir, "repo_c", grade="C")
    _create_mock_repo(user_dir, "repo_d", grade="D")
    _create_mock_repo(user_dir, "repo_f", grade="F")

    pruner = QuarantinePruner(quarantine_dir=quarantine_root)

    # 1. Dry run simulation
    policy_sim = PrunePolicy(evict_grades=["D", "F"], dry_run=True)
    summary_sim = pruner.prune(policy_sim)
    assert summary_sim.total_pruned == 2
    assert summary_sim.total_candidates == 4
    pruned_names = [r.name for r in summary_sim.records]
    assert "repo_d" in pruned_names
    assert "repo_f" in pruned_names
    # Files must still exist
    assert (user_dir / "repo_d").exists()
    assert (user_dir / "repo_f").exists()

    # 2. Live application
    policy_live = PrunePolicy(evict_grades=["D", "F"], dry_run=False)
    summary_live = pruner.prune(policy_live)
    assert summary_live.total_pruned == 2
    # D and F removed, A and C retained
    assert not (user_dir / "repo_d").exists()
    assert not (user_dir / "repo_f").exists()
    assert (user_dir / "repo_a").exists()
    assert (user_dir / "repo_c").exists()


def test_prune_ttl_eviction(tmp_path: Path):
    quarantine_root = tmp_path / "quarantine"
    user_dir = quarantine_root / "testuser"

    _create_mock_repo(user_dir, "old_repo", grade="B", days_old=15.0)
    _create_mock_repo(user_dir, "new_repo", grade="B", days_old=1.0)

    pruner = QuarantinePruner(quarantine_dir=quarantine_root)
    policy = PrunePolicy(older_than_days=7, dry_run=False)
    summary = pruner.prune(policy)

    assert summary.total_pruned == 1
    assert summary.records[0].name == "old_repo"
    assert "EXPIRED_TTL" in summary.records[0].reason
    assert not (user_dir / "old_repo").exists()
    assert (user_dir / "new_repo").exists()


def test_prune_orphan_and_scratch(tmp_path: Path):
    quarantine_root = tmp_path / "quarantine"
    quarantine_root.mkdir(parents=True, exist_ok=True)
    user_dir = quarantine_root / "testuser"

    # Manifest contains only registered_repo
    manifest = [{"name": "registered_repo"}]
    (quarantine_root / "quarantine_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")

    _create_mock_repo(user_dir, "registered_repo", grade="B")
    _create_mock_repo(user_dir, "orphan_repo", grade="B")

    # Create scratch folder
    scratch_dir = quarantine_root / "remediation_scratch" / "job_99"
    scratch_dir.mkdir(parents=True)
    (scratch_dir / "temp.log").write_text("test log", encoding="utf-8")

    pruner = QuarantinePruner(quarantine_dir=quarantine_root)
    policy = PrunePolicy(prune_orphans=True, prune_scratch=True, dry_run=False)
    summary = pruner.prune(policy)

    pruned_names = [r.name for r in summary.records]
    assert "orphan_repo" in pruned_names
    assert "job_99" in pruned_names
    assert not (user_dir / "orphan_repo").exists()
    assert not scratch_dir.exists()
    assert (user_dir / "registered_repo").exists()


def test_admitted_repo_protection(tmp_path: Path):
    """Verifies Inv-Prune-Safety-62: admitted Grade A/B repositories are shielded."""
    quarantine_root = tmp_path / "quarantine"
    admitted_repo = quarantine_root / "admitted" / "autonomous-ai" / "prime_agent"
    admitted_repo.mkdir(parents=True)
    (admitted_repo / "app.py").write_text("code", encoding="utf-8")
    past_time = datetime.now(timezone.utc).timestamp() - (30.0 * 86400.0)
    os.utime(admitted_repo, (past_time, past_time))

    pruner = QuarantinePruner(quarantine_dir=quarantine_root)

    # 1. Standard TTL prune without force_admitted: admitted repo MUST NOT be pruned
    policy_standard = PrunePolicy(older_than_days=5, force_admitted=False, dry_run=False)
    summary_std = pruner.prune(policy_standard)
    assert summary_std.total_pruned == 0
    assert admitted_repo.exists()

    # 2. Prune with force_admitted: admitted repo can be pruned
    policy_force = PrunePolicy(older_than_days=5, force_admitted=True, dry_run=False)
    summary_force = pruner.prune(policy_force)
    assert summary_force.total_pruned == 1
    assert not admitted_repo.exists()


def test_cli_quarantine_prune_dispatch(tmp_path: Path, capsys):
    quarantine_root = tmp_path / "quarantine"
    user_dir = quarantine_root / "testuser"
    _create_mock_repo(user_dir, "bad_repo", grade="F")

    cmd = QuarantineCommand()

    import argparse
    # 1. Dry run CLI call
    args_sim = argparse.Namespace(
        quarantine_action="prune",
        quarantine_dir=quarantine_root,
        older_than=None,
        evict_grades="F",
        orphans=False,
        scratch=False,
        apply=False,
        force_admitted=False,
        json=False,
    )
    exit_sim = cmd.execute(args_sim)
    assert exit_sim == 0
    out_sim = capsys.readouterr().out
    assert "DRY RUN" in out_sim
    assert "bad_repo" in out_sim
    assert (user_dir / "bad_repo").exists()

    # 2. Live apply JSON CLI call
    args_live = argparse.Namespace(
        quarantine_action="prune",
        quarantine_dir=quarantine_root,
        older_than=None,
        evict_grades="F",
        orphans=False,
        scratch=False,
        apply=True,
        force_admitted=False,
        json=True,
    )
    exit_live = cmd.execute(args_live)
    assert exit_live == 0
    out_live = capsys.readouterr().out
    data = json.loads(out_live)
    assert data["total_pruned"] == 1
    assert data["dry_run"] is False
    assert not (user_dir / "bad_repo").exists()
