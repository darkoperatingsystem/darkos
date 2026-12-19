"""Unit and Integration Tests for DarkOS Dispatch & Wave CLI (Phase 45.3)."""

import json
from pathlib import Path
from unittest.mock import patch

import pytest
from darkos.cli import main


def test_dispatch_help(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["dispatch", "--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "Dispatch wave-partitioned tasks" in captured.out
    assert "plan" in captured.out
    assert "run" in captured.out


def test_wave_alias_help(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["wave", "--help"])
    assert exc.value.code == 0
    captured = capsys.readouterr()
    assert "Dispatch wave-partitioned tasks" in captured.out


def test_dispatch_plan_ascii(capsys):
    ret = main(["dispatch", "plan", "--format", "ascii"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "POSET TOPOLOGICAL WAVE SCHEDULE PLAN" in captured.out
    assert "Wave 0" in captured.out
    assert "central_skills" in captured.out
    assert "factory_instructions" in captured.out


def test_dispatch_plan_mermaid(capsys):
    ret = main(["dispatch", "plan", "--domain", "autonomous-ai", "--format", "mermaid"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "flowchart TD" in captured.out
    assert "subgraph Wave_0" in captured.out
    assert "Wave_0 ==> Wave_1" in captured.out


def test_dispatch_plan_json(capsys):
    ret = main(["dispatch", "plan", "--repos", "factory_instructions", "central_skills", "--format", "json"])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["total_repos"] == 2
    assert data["total_waves"] == 1
    assert len(data["waves"]) == 1
    assert "factory_instructions" in data["waves"][0]["repo_names"]
    assert "central_skills" in data["waves"][0]["repo_names"]


def test_dispatch_run_dry_run_table(capsys):
    ret = main([
        "dispatch", "run", "echo 'dry-run test {repo_name}'",
        "--domain", "autonomous-ai",
        "--dry-run",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    assert "POSET WAVE TASK DISPATCH REPORT" in captured.out
    assert "Passed: 13" in captured.out
    assert "Failed: 0" in captured.out
    assert "W0" in captured.out
    assert "central_skills" in captured.out
    assert "PASSED" in captured.out


def test_dispatch_run_dry_run_json(capsys):
    ret = main([
        "dispatch", "run", "uv run pytest",
        "--repos", "factory_instructions", "central_skills",
        "--name", "ci_tests",
        "--dry-run",
        "--json",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["task_name"] == "ci_tests"
    assert data["total_repos"] == 2
    assert data["succeeded_count"] == 2
    assert data["failed_count"] == 0
    assert not data["aborted_early"]
    assert len(data["results"]) == 2


def test_wave_run_alias(capsys):
    ret = main([
        "wave", "run", "echo 'hello'",
        "--repos", "factory_instructions",
        "--dry-run",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    assert "POSET WAVE TASK DISPATCH REPORT" in captured.out
    assert "factory_instructions" in captured.out


def test_dispatch_run_non_dry_run_missing_dir(tmp_path: Path, capsys):
    ret = main([
        "dispatch", "run", "pytest",
        "--repos", "factory_instructions",
        "--ecosystem-root", str(tmp_path),
    ])
    assert ret == 1
    captured = capsys.readouterr()
    assert "POSET WAVE TASK DISPATCH REPORT" in captured.out
    assert "Failed: 1" in captured.out
    assert "FAILED" in captured.out
    assert "Repository directory does not exist" in captured.out


def test_dispatch_no_action_error(capsys):
    ret = main(["dispatch"])
    assert ret == 1
    captured = capsys.readouterr()
    assert "No dispatch action specified" in captured.err
