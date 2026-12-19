"""End-to-End integration test suite for DarkOS Fleet Knowledge Convergence (Milestone 61)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.commands.fleet import FleetCommand
from darkos.fleet.converge import FleetConvergenceRunner
from darkos.fleet.models import FleetConvergenceConfig, FleetConvergenceReport


def test_fleet_convergence_models():
    """Asserts FleetConvergenceReport models serialization and dossier generation."""
    report = FleetConvergenceReport(
        total_evaluated=10,
        total_admitted=8,
        total_excluded=2,
        domain_distribution={"software-engineering": 6, "autonomous-ai": 2},
        total_symbols_indexed=45,
        graph_nodes_count=20,
        graph_edges_count=35,
        skills_discovered=3,
        skills_harmonized=2,
        skills_duplicate=1,
        duration_seconds=3.14,
    )

    data = report.to_dict()
    assert data["total_admitted"] == 8
    assert data["domain_distribution"]["autonomous-ai"] == 2

    json_str = report.to_json()
    roundtrip = json.loads(json_str)
    assert roundtrip["total_admitted"] == 8

    dossier = report.generate_dossier()
    assert "# Fleet Knowledge Convergence Dossier" in dossier
    assert "software-engineering" in dossier
    assert "Standard 50" in dossier


def _create_mock_admitted_repo(root: Path, name: str, domain: str, score: float, grade: str, with_skill: bool = False) -> Path:
    repo_dir = root / name
    repo_dir.mkdir(parents=True, exist_ok=True)
    src_dir = repo_dir / "src"
    src_dir.mkdir(exist_ok=True)
    (src_dir / "__init__.py").write_text("# init\n", encoding="utf-8")
    (src_dir / "app.py").write_text(f"def {name}_run():\n    return '{name}'\n", encoding="utf-8")
    (repo_dir / "pyproject.toml").write_text(f'[project]\nname = "{name}"\nversion = "0.1.0"\n', encoding="utf-8")
    (repo_dir / "README.md").write_text(f"# {name}\nSample documentation.", encoding="utf-8")

    # Stash quality scorecard for AdmissionExporter
    scorecard = {
        "repo_name": name,
        "composite_score": score,
        "grade": grade,
        "pillar_scores": {
            "taxonomy_fit": 10.0,
            "security": 15.0,
        },
        "recommended_taxonomy": domain,
        "taxonomy_domain": domain,
        "security_verdict": "CLEAN",
    }
    (repo_dir / ".darkos_scorecard.json").write_text(json.dumps(scorecard), encoding="utf-8")

    if with_skill:
        skill_dir = repo_dir / "skills" / f"{name}-skill"
        skill_dir.mkdir(parents=True, exist_ok=True)
        (skill_dir / "SKILL.md").write_text(
            f"---\nname: {name}-skill\ndescription: Skill for {name}.\ncategory: {domain}\n---\n# Skill\n",
            encoding="utf-8",
        )
    return repo_dir


def test_fleet_convergence_runner_mock_pipeline(tmp_path: Path):
    """Asserts end-to-end convergence executes export, feed, skills, and dossier."""
    source_dir = tmp_path / "source"
    _create_mock_admitted_repo(source_dir, "alpha_repo", "software-engineering", 85.0, "B", with_skill=True)
    _create_mock_admitted_repo(source_dir, "beta_repo", "autonomous-ai", 95.0, "A", with_skill=False)

    admitted_dir = tmp_path / "admitted"
    manifest_path = admitted_dir / "admitted_fleet.json"
    db_path = tmp_path / "sensory_graph.db"
    vault_dir = tmp_path / "vault"
    report_path = tmp_path / "reports" / "FLEET_CONVERGENCE_REPORT.md"

    config = FleetConvergenceConfig(
        source_dir=source_dir,
        admitted_dir=admitted_dir,
        manifest_path=manifest_path,
        db_path=db_path,
        vault_dir=vault_dir,
        report_path=report_path,
        dry_run=False,
    )

    runner = FleetConvergenceRunner(config)
    report = runner.run()

    assert report.total_admitted == 2
    assert report.graph_nodes_count >= 2
    assert report.skills_discovered == 1
    assert report.skills_harmonized == 1
    assert report_path.exists()

    dossier = report_path.read_text(encoding="utf-8")
    assert "alpha_repo" in dossier or "software-engineering" in dossier
    assert "autonomous-ai" in dossier


def test_fleet_convergence_runner_dry_run(tmp_path: Path):
    """Asserts dry-run mode does not create graph database or vault directories."""
    source_dir = tmp_path / "source_dry"
    _create_mock_admitted_repo(source_dir, "dry_repo", "software-engineering", 88.0, "B", with_skill=True)

    admitted_dir = tmp_path / "admitted_dry"
    manifest_path = admitted_dir / "admitted_fleet.json"
    db_path = tmp_path / "sensory_graph_dry.db"
    vault_dir = tmp_path / "vault_dry"
    report_path = tmp_path / "report_dry.md"

    config = FleetConvergenceConfig(
        source_dir=source_dir,
        admitted_dir=admitted_dir,
        manifest_path=manifest_path,
        db_path=db_path,
        vault_dir=vault_dir,
        report_path=report_path,
        dry_run=True,
    )

    runner = FleetConvergenceRunner(config)
    report = runner.run()

    assert report.total_admitted == 1
    assert not db_path.exists()
    assert not vault_dir.exists()
    assert not report_path.exists()


def test_cli_fleet_converge_dispatch(tmp_path: Path, capsys):
    """Asserts CLI dispatch of 'darkos fleet converge'."""
    source_dir = tmp_path / "cli_source"
    _create_mock_admitted_repo(source_dir, "cli_repo", "software-engineering", 90.0, "A")

    cmd = FleetCommand()
    args = argparse.Namespace(
        fleet_action="converge",
        source=source_dir,
        admitted_dir=tmp_path / "cli_admitted",
        manifest=tmp_path / "cli_admitted" / "manifest.json",
        db=tmp_path / "cli_feed.db",
        vault_dir=tmp_path / "cli_vault",
        report=tmp_path / "cli_report.md",
        dry_run=False,
        json=True,
    )

    ret = cmd.execute(args)
    assert ret == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["total_admitted"] == 1
