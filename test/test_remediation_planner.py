"""Unit and integration tests for RemediationPlanner, models, and CLI dispatch (Standard 50)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import pytest

from darkos.commands.remediate import RemediateCommand
from darkos.ingest.models import PillarScore, QualityScorecard
from darkos.ingest.scorer import QualityScorer
from darkos.remediate import (
    PillarDeficit,
    RemediationPlan,
    RemediationPlanner,
    RemediationTask,
    RemediationTaskType,
)


@pytest.fixture
def mock_grade_c_repo(tmp_path: Path) -> Path:
    """Creates a temporary Grade C candidate repository with build and test deficits."""
    repo = tmp_path / "candidate-module"
    repo.mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "README.md").write_text("# Candidate Compiler Module\n\nParser, AST and compiler utilities for software engineering.\n" + ("x" * 120), encoding="utf-8")
    (repo / "core.py").write_text('"""Core module."""\n\ndef calculate(x: int) -> int:\n    return x * 2\n', encoding="utf-8")
    return repo


@pytest.fixture
def mock_breached_repo(tmp_path: Path) -> Path:
    """Creates a temporary repository containing a critical credential leak."""
    repo = tmp_path / "breached-module"
    repo.mkdir(parents=True)
    (repo / ".git").mkdir()
    (repo / "README.md").write_text("# Breached Module\nLeaky module.\n", encoding="utf-8")
    (repo / "secrets.py").write_text('AWS_KEY = "AKIA1111111111111111"\n', encoding="utf-8")
    return repo


def test_remediation_models_serialization(tmp_path: Path):
    """Verifies RemediationPlan, RemediationTask, and PillarDeficit serialization."""
    deficit = PillarDeficit(
        pillar_key="build",
        pillar_name="Buildability",
        current_score=0.0,
        max_score=15.0,
        deficit=15.0,
        priority=1,
        findings=["No manifest found"],
    )
    task = RemediationTask(
        task_id="TASK-01",
        task_type=RemediationTaskType.PACKAGING_SYNTHESIS,
        target_pillar="build",
        description="Synthesize pyproject.toml",
        expected_point_gain=15.0,
        target_files=["pyproject.toml"],
    )
    plan = RemediationPlan(
        repo_name="sample-repo",
        repo_path=tmp_path,
        initial_score=52.0,
        initial_grade="C",
        deficits=[deficit],
        tasks=[task],
        projected_score=67.0,
        projected_grade="C",
        generated_at="2026-09-26T12:00:00Z",
    )

    d = plan.to_dict()
    assert d["repo_name"] == "sample-repo"
    assert d["initial_score"] == 52.0
    assert len(d["deficits"]) == 1
    assert len(d["tasks"]) == 1

    json_str = plan.to_json()
    parsed = json.loads(json_str)
    assert parsed["repo_name"] == "sample-repo"

    summary = plan.summary()
    assert "sample-repo" in summary
    assert "TASK-01" in summary or "PACKAGING_SYNTHESIS" in summary


def test_remediation_planner_diagnose_grade_c(mock_grade_c_repo: Path):
    """Verifies RemediationPlanner accurately detects deficits and projects Grade B/A elevation."""
    planner = RemediationPlanner()
    sc = QualityScorer.score_repository(mock_grade_c_repo)
    assert sc.grade == "C"

    plan = planner.analyze(mock_grade_c_repo, scorecard=sc)
    assert plan.repo_name == "candidate-module"
    assert plan.initial_grade == "C"

    # Deficits check: build, testing, docs must be identified
    keys = {d.pillar_key for d in plan.deficits}
    assert "build" in keys
    assert "testing" in keys

    # Tasks check: packaging and testing recipes generated
    task_types = {t.task_type for t in plan.tasks}
    assert RemediationTaskType.PACKAGING_SYNTHESIS in task_types
    assert RemediationTaskType.TEST_SUITE_SYNTHESIS in task_types

    # Score projection check: forecast elevates from Grade C to Grade B or A
    assert plan.projected_score > plan.initial_score
    assert plan.projected_score >= 70.0
    assert plan.projected_grade in {"A", "B"}


def test_remediation_planner_security_breach(mock_breached_repo: Path):
    """Verifies RemediationPlanner assigns highest priority to security breaches."""
    planner = RemediationPlanner()
    plan = planner.analyze(mock_breached_repo)

    assert plan.initial_grade == "D/F"
    assert len(plan.deficits) > 0
    # Security must be highest priority (0)
    sec_deficit = next(d for d in plan.deficits if d.pillar_key == "security")
    assert sec_deficit.priority == 0

    task_types = {t.task_type for t in plan.tasks}
    assert RemediationTaskType.SECURITY_HARDENING in task_types


def test_cli_remediate_plan_dispatch(mock_grade_c_repo: Path, capsys, tmp_path: Path):
    """Verifies darkos remediate plan CLI execution, JSON formatting, and output writing."""
    out_file = tmp_path / "plan.json"
    cmd = RemediateCommand()
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    args = parser.parse_args([
        "remediate", "plan", str(mock_grade_c_repo),
        "--output", str(out_file),
        "--json",
    ])

    rc = cmd.execute(args)
    captured = capsys.readouterr()
    assert rc == 0

    data = json.loads(captured.out)
    assert data["repo_name"] == "candidate-module"
    assert data["initial_grade"] == "C"
    assert len(data["tasks"]) >= 2
    assert out_file.exists()
    assert json.loads(out_file.read_text(encoding="utf-8"))["repo_name"] == "candidate-module"
