"""Unit and integration tests for RemediationTestGen (Standard 50)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

import pytest
from darkos.cli import main
from darkos.ingest.scorer import QualityScorer
from darkos.remediate import RemediationTestGen, TestGenResult


@pytest.fixture
def mock_candidate_repo(tmp_path: Path) -> Path:
    """Creates a mock candidate repository with functions and classes but zero tests."""
    repo = tmp_path / "calc_service"
    repo.mkdir()

    # Core module
    core_file = repo / "core.py"
    core_file.write_text(
        "class Calculator:\n"
        "    def add(self, a: int, b: int) -> int:\n"
        "        return a + b\n\n"
        "def compute_average(values: list) -> float:\n"
        "    return sum(values) / len(values) if values else 0.0\n\n"
        "async def async_fetch():\n"
        "    return 'ok'\n\n"
        "def _private_helper():\n"
        "    return 42\n",
        encoding="utf-8",
    )

    # Subpackage
    pkg_dir = repo / "utils"
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("from .text import format_text\n", encoding="utf-8")
    (pkg_dir / "text.py").write_text(
        "def format_text(s: str) -> str:\n"
        "    return s.strip().title()\n",
        encoding="utf-8",
    )

    return repo


def test_testgen_result_serialization(tmp_path: Path):
    """Verifies TestGenResult serialization to dictionary, JSON, and summary."""
    res = TestGenResult(
        repo_name="demo-calc",
        repo_path=tmp_path,
        test_files_created=["tests/test_auto_smoke.py"],
        symbols_tested=["calc.Calculator", "calc.add"],
        dry_run=False,
        timestamp="2026-09-26T00:00:00Z",
    )
    d = res.to_dict()
    assert d["repo_name"] == "demo-calc"
    assert d["test_files_created"] == ["tests/test_auto_smoke.py"]
    assert "calc.Calculator" in d["symbols_tested"]

    j = res.to_json()
    parsed = json.loads(j)
    assert parsed["repo_name"] == "demo-calc"

    summary = res.summary()
    assert "Test Files Generated: 1" in summary
    assert "Symbols Covered: 2" in summary


def test_discover_modules_and_symbols(mock_candidate_repo: Path):
    """Verifies that AST module discovery extracts public functions, classes, and submodules."""
    tg = RemediationTestGen()
    symbols = tg.discover_modules_and_symbols(mock_candidate_repo)

    assert "core" in symbols
    assert "Calculator" in symbols["core"]["classes"]
    assert "compute_average" in symbols["core"]["functions"]
    assert "async_fetch" in symbols["core"]["functions"]
    assert "_private_helper" not in symbols["core"]["functions"]

    assert "utils.text" in symbols or "utils" in symbols


def test_generate_test_suite_and_execution(mock_candidate_repo: Path):
    """Verifies test suite synthesis and clean execution under pytest."""
    tg = RemediationTestGen()
    res = tg.generate(mock_candidate_repo, dry_run=False)

    assert "tests/test_auto_smoke.py" in res.files_created
    test_path = mock_candidate_repo / "tests" / "test_auto_smoke.py"
    assert test_path.exists()

    content = test_path.read_text(encoding="utf-8")
    assert "def test_environment_smoke():" in content
    assert "def test_import_core():" in content
    assert "def test_symbols_core():" in content

    # Run the synthesized test file with pytest in-process
    ret = pytest.main([str(test_path), "-v", "-s"])
    assert ret == pytest.ExitCode.OK


def test_generate_dry_run(mock_candidate_repo: Path):
    """Verifies dry-run mode returns planned telemetry without writing files."""
    tg = RemediationTestGen()
    res = tg.generate(mock_candidate_repo, dry_run=True)

    assert res.dry_run is True
    assert "tests/test_auto_smoke.py" in res.files_created
    assert not (mock_candidate_repo / "tests").exists()


def test_testgen_non_destructive_safety(mock_candidate_repo: Path):
    """Verifies Inv-Remed-Safety-60: functional code is never altered."""
    core_file = mock_candidate_repo / "core.py"
    before_hash = hashlib.sha256(core_file.read_bytes()).hexdigest()

    tg = RemediationTestGen()
    tg.generate(mock_candidate_repo, dry_run=False)

    after_hash = hashlib.sha256(core_file.read_bytes()).hexdigest()
    assert before_hash == after_hash


def test_pillar2_score_elevation(mock_candidate_repo: Path):
    """Verifies that generated test suites elevate Pillar 2 (Testing Rigor) score >= 14.0 pts."""
    initial_sc = QualityScorer.score_repository(mock_candidate_repo)
    assert initial_sc.pillars["testing"].score == 0.0

    tg = RemediationTestGen()
    tg.generate(mock_candidate_repo, dry_run=False)

    post_sc = QualityScorer.score_repository(mock_candidate_repo)
    assert post_sc.pillars["testing"].score >= 14.0
    assert post_sc.total_score > initial_sc.total_score


def test_cli_remediate_testgen_dispatch(mock_candidate_repo: Path, capsys: pytest.CaptureFixture):
    """Verifies CLI dispatch for darkos remediate testgen."""
    exit_code = main(["remediate", "testgen", str(mock_candidate_repo), "--json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["repo_name"] == "calc_service"
    assert "tests/test_auto_smoke.py" in payload["test_files_created"]
