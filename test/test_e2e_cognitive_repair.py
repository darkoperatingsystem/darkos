"""End-to-End integration tests for fleet cognitive repair pipeline (Standard 50 / Standard 31)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.commands.repair import RepairCommand
from darkos.repair import (
    FleetRepairPipeline,
    MockRepairDriver,
    RepairSweepSummary,
)


def test_candidate_discovery(tmp_path: Path) -> None:
    """Verifies candidate repository discovery across quarantine hierarchy."""
    repo1 = tmp_path / "repo1"
    repo1.mkdir()
    (repo1 / "main.py").write_text("def hello() -> None:\n    pass\n", encoding="utf-8")

    repo2 = tmp_path / "repo2"
    repo2.mkdir()
    (repo2 / "app.py").write_text("def run() -> None:\n    pass\n", encoding="utf-8")

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()

    pipeline = FleetRepairPipeline(tmp_path)
    candidates = pipeline.discover_candidates()

    assert len(candidates) == 2
    assert repo1 in candidates
    assert repo2 in candidates
    assert empty_dir not in candidates


def test_single_candidate_discovery(tmp_path: Path) -> None:
    """Verifies discovering a single standalone target directory."""
    (tmp_path / "index.py").write_text("print('ok')\n", encoding="utf-8")
    pipeline = FleetRepairPipeline(tmp_path)
    candidates = pipeline.discover_candidates()
    assert candidates == [tmp_path]


def test_fleet_sweep_dry_run(tmp_path: Path) -> None:
    """Verifies that dry-run mode simulates repairs without touching files."""
    repo = tmp_path / "quarantine_candidate"
    repo.mkdir()
    bad_file = repo / "bad.py"
    bad_code = "def syntax_err(\n    return 42\n"
    bad_file.write_text(bad_code, encoding="utf-8")

    pipeline = FleetRepairPipeline(tmp_path, driver=MockRepairDriver())
    summary = pipeline.sweep(apply=False, dry_run=True)

    assert summary.total_candidates == 1
    assert summary.repaired_count == 1
    assert summary.dry_run is True
    # Original file must remain unchanged in dry-run
    assert bad_file.read_text(encoding="utf-8") == bad_code


def test_fleet_sweep_applied_mixed_fleet(tmp_path: Path) -> None:
    """Verifies full sweep applying repairs across multiple repositories with varying states."""
    # 1. Clean repo
    clean_repo = tmp_path / "clean_repo"
    clean_repo.mkdir()
    (clean_repo / "clean.py").write_text(
        "def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8"
    )

    # 2. Repairable syntax error repo
    repair_repo = tmp_path / "repair_repo"
    repair_repo.mkdir()
    (repair_repo / "syntax.py").write_text(
        "def foo(:\n    pass\n", encoding="utf-8"
    )

    pipeline = FleetRepairPipeline(tmp_path, driver=MockRepairDriver())
    summary = pipeline.sweep(apply=True, dry_run=False)

    assert summary.total_candidates == 2
    assert summary.clean_count == 1
    assert summary.repaired_count == 1
    assert summary.failed_count == 0
    assert summary.verified_count == 2

    # Check repaired file is now valid syntax
    repaired_code = (repair_repo / "syntax.py").read_text(encoding="utf-8")
    assert "def foo():" in repaired_code


def test_fleet_sweep_rejected_by_gate(tmp_path: Path) -> None:
    """Verifies that candidate containing security violation is flagged as REJECTED_BY_GATE."""
    vuln_repo = tmp_path / "vuln_repo"
    vuln_repo.mkdir()
    # 1. Repairable syntax error in file 1
    (vuln_repo / "syntax.py").write_text(
        "def bad(:\n    pass\n", encoding="utf-8"
    )
    # 2. Security violation in file 2
    (vuln_repo / "vuln.py").write_text(
        "def run_eval(x: str) -> None:\n    eval(x)\n", encoding="utf-8"
    )

    pipeline = FleetRepairPipeline(tmp_path, driver=MockRepairDriver())
    summary = pipeline.sweep(apply=True, dry_run=False)

    assert summary.total_candidates == 1
    record = summary.records[0]
    assert record.status == "REJECTED_BY_GATE"
    assert record.verification_verdict == "FAIL"



def test_fleet_sweep_report_generation(tmp_path: Path) -> None:
    """Verifies writing markdown and JSON reports."""
    repo = tmp_path / "cand"
    repo.mkdir()
    (repo / "clean.py").write_text("def test() -> None:\n    pass\n", encoding="utf-8")

    report_md = tmp_path / "report.md"
    report_json = tmp_path / "report.json"

    cmd = RepairCommand()
    args_md = argparse.Namespace(
        repair_action="sweep",
        target_root=tmp_path,
        provider="mock",
        model="qwen2.5-coder:7b",
        endpoint="http://localhost:11434",
        max_retries=3,
        apply=False,
        dry_run=True,
        strict=False,
        run_tests=False,
        report=report_md,
        json=False,
    )
    assert cmd.execute(args_md) == 0
    assert report_md.exists()
    assert "Cognitive Repair Fleet Sweep Summary:" in report_md.read_text(encoding="utf-8")

    args_json = argparse.Namespace(
        repair_action="sweep",
        target_root=tmp_path,
        provider="mock",
        model="qwen2.5-coder:7b",
        endpoint="http://localhost:11434",
        max_retries=3,
        apply=False,
        dry_run=True,
        strict=False,
        run_tests=False,
        report=report_json,
        json=True,
    )
    assert cmd.execute(args_json) == 0
    assert report_json.exists()
    data = json.loads(report_json.read_text(encoding="utf-8"))
    assert data["total_candidates"] == 1
    assert data["clean_count"] == 1
