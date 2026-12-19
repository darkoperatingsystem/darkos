"""End-to-end integration tests for FleetPipeline, FleetReport, and CLI sweep (Standard 50)."""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import sys
from typing import List
import pytest

from darkos.commands.ingest import IngestCommand
from darkos.ingest import (
    AdmissionDecision,
    AdmissionGate,
    FleetPipeline,
    FleetReport,
    QualityScorecard,
    QuarantineStatus,
    QuarantineWorkspace,
    RepoMetadata,
)


@pytest.fixture
def tmp_fleet_workspace(tmp_path: Path):
    """Creates a temporary workspace with mock repositories across different quality tiers."""
    q_dir = tmp_path / "quarantine"
    a_dir = tmp_path / "admitted"
    eco_dir = tmp_path / "ecosystem"
    q_dir.mkdir(parents=True)
    a_dir.mkdir(parents=True)
    eco_dir.mkdir(parents=True)

    # 1. High-quality repository (Grade A / B -> Admitted)
    repo_good = eco_dir / "autonomous-ai" / "agent-orchestrator"
    repo_good.mkdir(parents=True)
    (repo_good / ".git").mkdir()
    (repo_good / "README.md").write_text("# Agent Orchestrator\nAutonomous agent swarm system for factory.\n", encoding="utf-8")
    (repo_good / "pyproject.toml").write_text('[project]\nname = "agent-orchestrator"\nversion = "0.1.0"\n', encoding="utf-8")
    (repo_good / "pytest.ini").write_text("[pytest]\npython_files = test_*.py\n", encoding="utf-8")
    (repo_good / "docs").mkdir()
    (repo_good / "docs" / "guide.md").write_text("# Guide\nOperational guide for agents.\n", encoding="utf-8")
    (repo_good / "orchestrator.py").write_text('"""Agent orchestrator."""\n\ndef run():\n    return True\n', encoding="utf-8")
    test_dir = repo_good / "tests"
    test_dir.mkdir()
    (test_dir / "test_orchestrator.py").write_text("def test_run():\n    assert True\n", encoding="utf-8")

    # 2. Medium-quality repository without tests (Grade C -> Remediate)
    repo_med = eco_dir / "software-engineering" / "code-formatter"
    repo_med.mkdir(parents=True)
    (repo_med / ".git").mkdir()
    (repo_med / "README.md").write_text("# Code Formatter\nFormatting tool for AST trees.\n", encoding="utf-8")
    (repo_med / "pyproject.toml").write_text('[project]\nname = "code-formatter"\nversion = "0.1.0"\n', encoding="utf-8")
    (repo_med / "formatter.py").write_text('"""Code formatter."""\n\ndef fmt():\n    pass\n', encoding="utf-8")

    # 3. Flawed repository with secret breach (Grade D/F -> Rejected)
    repo_bad = eco_dir / "systems-programming" / "leaky-driver"
    repo_bad.mkdir(parents=True)
    (repo_bad / ".git").mkdir()
    (repo_bad / "README.md").write_text("# Leaky Driver\nSystems kernel driver.\n", encoding="utf-8")
    (repo_bad / "driver.py").write_text('API_KEY = "AKIA1111111111111111"\n', encoding="utf-8")

    mock_metas = [
        RepoMetadata(
            owner="testowner",
            name="agent-orchestrator",
            clone_url="https://github.com/testowner/agent-orchestrator",
            description="Autonomous agent swarm system",
            primary_language="Python",
        ),
        RepoMetadata(
            owner="testowner",
            name="code-formatter",
            clone_url="https://github.com/testowner/code-formatter",
            description="Formatting tool for AST trees",
            primary_language="Python",
        ),
        RepoMetadata(
            owner="testowner",
            name="leaky-driver",
            clone_url="https://github.com/testowner/leaky-driver",
            description="Systems kernel driver",
            primary_language="Python",
        ),
    ]

    return {
        "q_dir": q_dir,
        "a_dir": a_dir,
        "eco_dir": eco_dir,
        "mock_metas": mock_metas,
    }


def test_fleet_pipeline_mock_sweep(tmp_fleet_workspace):
    """Verifies FleetPipeline multi-stage sweep preserves quality tiers and gating decisions."""
    q_dir = tmp_fleet_workspace["q_dir"]
    a_dir = tmp_fleet_workspace["a_dir"]
    eco_dir = tmp_fleet_workspace["eco_dir"]
    mock_metas = tmp_fleet_workspace["mock_metas"]

    pipeline = FleetPipeline(
        quarantine=QuarantineWorkspace(root_dir=q_dir),
        admit_dir=a_dir,
        ecosystem_dir=eco_dir,
    )

    report = pipeline.run_sweep(
        target="testowner",
        limit=10,
        mock_repos=mock_metas,
        dry_run=True,
    )

    assert report.total_discovered == 3
    assert report.total_evaluated == 3
    assert report.admitted_count == 1
    assert report.remediate_count == 1
    assert report.rejected_count == 1

    assert report.grade_distribution.get("A", 0) + report.grade_distribution.get("B", 0) == 1
    assert report.grade_distribution.get("C", 0) == 1
    assert report.grade_distribution.get("D/F", 0) == 1

    dossier = report.generate_dossier()
    assert "# Fleet Ingestion & Qualification Dossier: `testowner`" in dossier
    assert "## 1. Executive Summary" in dossier
    assert "## 2. 6-Pillar Quality Matrix Analysis" in dossier
    assert "## 3. 9-Domain Ecosystem Classification Distribution" in dossier
    assert "## 4. Admitted Repositories Catalog" in dossier
    assert "## 5. Remediation Backlog" in dossier


def test_fleet_report_serialization():
    """Verifies FleetReport serialization round-trip."""
    report = FleetReport(
        target="testtarget",
        total_discovered=5,
        total_evaluated=5,
        admitted_count=2,
        remediate_count=2,
        rejected_count=1,
        average_score=72.4,
        grade_distribution={"A": 1, "B": 1, "C": 2, "D/F": 1},
        domain_distribution={"autonomous-ai": 3, "software-engineering": 2},
        pillar_averages={"health": 18.0, "testing": 14.0, "docs": 12.0, "build": 14.0, "security": 8.0, "taxonomy": 6.4},
        generated_at="2026-09-26T12:00:00Z",
    )
    d = report.to_dict()
    assert d["target"] == "testtarget"
    assert d["total_discovered"] == 5
    assert d["admitted_count"] == 2
    assert d["average_score"] == 72.4
    assert "autonomous-ai" in d["domain_distribution"]


def test_cli_ingest_sweep_dispatch(tmp_fleet_workspace, monkeypatch, capsys):
    """Verifies darkos ingest sweep CLI execution and report output."""
    q_dir = tmp_fleet_workspace["q_dir"]
    a_dir = tmp_fleet_workspace["a_dir"]
    eco_dir = tmp_fleet_workspace["eco_dir"]
    mock_metas = tmp_fleet_workspace["mock_metas"]
    rep_file = tmp_fleet_workspace["q_dir"] / "audit_report.md"

    cmd = IngestCommand()
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    # Monkeypatch query_repositories to return mock_metas
    from darkos.ingest.crawler import GitHubCrawler
    monkeypatch.setattr(GitHubCrawler, "query_repositories", lambda self, owner, limit=100: mock_metas)

    args = parser.parse_args([
        "ingest", "sweep", "testowner",
        "--quarantine-dir", str(q_dir),
        "--admit-dir", str(a_dir),
        "--report", str(rep_file),
        "--dry-run",
        "--json",
    ])
    # Patch ecosystem_dir in FleetPipeline
    monkeypatch.setattr(FleetPipeline, "_find_local_repo", lambda self, name: next((p for p in eco_dir.rglob(name) if p.is_dir()), None))

    rc = cmd.execute(args)
    captured = capsys.readouterr()
    assert rc == 0

    data = json.loads(captured.out)
    assert data["target"] == "testowner"
    assert data["total_discovered"] == 3
    assert data["admitted_count"] == 1
    assert rep_file.exists()
    assert "# Fleet Ingestion & Qualification Dossier: `testowner`" in rep_file.read_text(encoding="utf-8")
