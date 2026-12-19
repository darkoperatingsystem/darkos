"""End-to-end integration tests for the autonomous remediation pipeline (Standard 50)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

import pytest
from darkos.cli import main
from darkos.remediate import (
    RemediationRecord,
    RemediationReport,
    RemediationRunner,
)


@pytest.fixture
def mock_grade_c_target(tmp_path: Path) -> Path:
    """Creates a mock Grade C candidate repository (53.5 baseline points)."""
    repo = tmp_path / "telemetry_service"
    repo.mkdir()
    (repo / ".git").mkdir()

    # Functional domain logic
    src_file = repo / "core.py"
    src_file.write_text(
        "import sys\n"
        "import os\n"
        "from pathlib import Path\n\n"
        "class TelemetryMonitor:\n"
        "    def check_health(self) -> bool:\n"
        "        return True\n\n"
        "def gather_metrics() -> dict:\n"
        "        return {'status': 'healthy', 'cpu': 0.15}\n",
        encoding="utf-8",
    )

    # MIT License
    (repo / "LICENSE").write_text("MIT License\nCopyright (c) 2026\n", encoding="utf-8")

    # Descriptive README with taxonomy keywords
    (repo / "README.md").write_text(
        "# Telemetry Service\n\nParser, AST, and compiler telemetry daemon for autonomous agents.\n"
        + ("x" * 120),
        encoding="utf-8",
    )

    return repo


def test_remediation_models_and_dossier(tmp_path: Path):
    """Verifies RemediationRecord, RemediationReport, and dossier synthesis."""
    rec = RemediationRecord(
        repo_name="telemetry_service",
        repo_path=tmp_path / "telemetry_service",
        initial_score=53.5,
        initial_grade="C",
        final_score=85.5,
        final_grade="A",
        score_delta=32.0,
        admitted=True,
        verified=True,
        tasks_executed=["PACKAGING", "TEST_SUITE"],
        timestamp="2026-09-26T00:00:00Z",
    )
    assert rec.admitted is True
    assert "ADMITTED" in rec.summary()

    report = RemediationReport(
        total_evaluated=1,
        total_elevated=1,
        average_initial_score=53.5,
        average_final_score=85.5,
        average_score_gain=32.0,
        records=[rec],
        generated_at="2026-09-26T00:00:00Z",
    )
    dossier = report.generate_dossier()
    assert "# Autonomous Quarantine Remediation Dossier" in dossier
    assert "telemetry_service" in dossier
    assert "✅ Admitted (Grade A)" in dossier


def test_closed_loop_remediate_repo(mock_grade_c_target: Path):
    """Verifies end-to-end remediation elevates Grade C repo to Grade B/A."""
    runner = RemediationRunner()
    record = runner.remediate_repo(mock_grade_c_target, dry_run=False, min_admit_score=70.0)

    assert record.initial_score < 70.0
    assert record.initial_grade == "C"
    assert record.final_score >= 70.0
    assert record.final_grade in ("A", "B")
    assert record.score_delta > 15.0
    assert record.verified is True
    assert record.admitted is True
    assert len(record.tasks_executed) >= 1

    # Verify artifacts exist
    assert (mock_grade_c_target / "pyproject.toml").exists()
    assert (mock_grade_c_target / "pytest.ini").exists()
    assert (mock_grade_c_target / "tests" / "test_auto_smoke.py").exists()


def test_closed_loop_remediate_dry_run(mock_grade_c_target: Path):
    """Verifies dry-run mode forecasts elevation without writing artifacts."""
    runner = RemediationRunner()
    record = runner.remediate_repo(mock_grade_c_target, dry_run=True, min_admit_score=70.0)

    assert record.final_score >= 70.0
    assert record.admitted is True
    assert not (mock_grade_c_target / "pyproject.toml").exists()
    assert not (mock_grade_c_target / "tests").exists()


def test_remediation_safety_invariant(mock_grade_c_target: Path):
    """Verifies Inv-Remed-Safety-60: core domain logic is byte-for-byte identical."""
    src_file = mock_grade_c_target / "core.py"
    initial_hash = hashlib.sha256(src_file.read_bytes()).hexdigest()

    runner = RemediationRunner()
    runner.remediate_repo(mock_grade_c_target, dry_run=False)

    final_hash = hashlib.sha256(src_file.read_bytes()).hexdigest()
    assert initial_hash == final_hash


def test_remediation_sweep_multiple_repos(tmp_path: Path):
    """Verifies batch sweep across multiple candidate repositories."""
    fleet_dir = tmp_path / "fleet_staging"
    fleet_dir.mkdir()

    # Repo 1
    r1 = fleet_dir / "repo_alpha"
    r1.mkdir()
    (r1 / "core.py").write_text("def run_alpha(): return 1\n", encoding="utf-8")
    (r1 / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (r1 / "README.md").write_text("# Alpha\nInfrastructure tool.\n", encoding="utf-8")

    # Repo 2
    r2 = fleet_dir / "repo_beta"
    r2.mkdir()
    (r2 / "main.py").write_text("class BetaWorker: pass\n", encoding="utf-8")
    (r2 / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (r2 / "README.md").write_text("# Beta\nAutonomous engine.\n", encoding="utf-8")

    runner = RemediationRunner()
    report = runner.run_sweep(target_root=fleet_dir, dry_run=False)

    assert report.total_evaluated == 2
    assert report.total_elevated == 2
    assert report.average_score_gain > 0.0

    dossier = report.generate_dossier()
    assert "repo_alpha" in dossier
    assert "repo_beta" in dossier


def test_cli_remediate_run_dispatch(mock_grade_c_target: Path, capsys: pytest.CaptureFixture):
    """Verifies CLI dispatch for darkos remediate run."""
    exit_code = main(["remediate", "run", str(mock_grade_c_target), "--json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["repo_name"] == "telemetry_service"
    assert payload["admitted"] is True
    assert payload["final_score"] >= 70.0


def test_cli_remediate_sweep_dispatch(tmp_path: Path, capsys: pytest.CaptureFixture):
    """Verifies CLI dispatch for darkos remediate sweep."""
    fleet_dir = tmp_path / "fleet"
    fleet_dir.mkdir()
    r = fleet_dir / "mod_one"
    r.mkdir()
    (r / "core.py").write_text("def ping(): return 'pong'\n", encoding="utf-8")
    (r / "LICENSE").write_text("MIT\n", encoding="utf-8")
    (r / "README.md").write_text("# Mod\nService.\n", encoding="utf-8")

    report_file = tmp_path / "reports" / "REMEDIATION_REPORT.md"
    exit_code = main([
        "remediate", "sweep",
        "--target-root", str(fleet_dir),
        "--report", str(report_file),
        "--json",
    ])
    assert exit_code == 0
    assert report_file.exists()

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["total_evaluated"] == 1
    assert payload["total_elevated"] == 1
