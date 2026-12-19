"""Unit and integration tests for RemediationScaffolder (Standard 50)."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import tempfile

import pytest
from darkos.cli import main
from darkos.ingest.scorer import QualityScorer
from darkos.remediate import RemediationScaffolder, ScaffoldResult


@pytest.fixture
def mock_scaffold_repo(tmp_path: Path) -> Path:
    """Creates a minimal Grade C/D repository fixture lacking packaging and docs."""
    repo = tmp_path / "candidate_pkg"
    repo.mkdir()

    # Core source file with standard library and external imports
    src_file = repo / "core.py"
    src_file.write_text(
        "import sys\n"
        "import os\n"
        "from pathlib import Path\n"
        "import requests\n"
        "from pydantic import BaseModel\n\n"
        "def compute() -> int:\n"
        "    return 42\n",
        encoding="utf-8",
    )

    # Local package module
    pkg_dir = repo / "mypkg"
    pkg_dir.mkdir()
    (pkg_dir / "__init__.py").write_text("from .sub import helper\n", encoding="utf-8")
    (pkg_dir / "sub.py").write_text("def helper(): pass\n", encoding="utf-8")

    # Short minimal README (< 100 chars)
    (repo / "README.md").write_text("# Candidate Pkg\nMinimal candidate.\n", encoding="utf-8")

    return repo


def test_scaffold_result_serialization(tmp_path: Path):
    """Verifies ScaffoldResult JSON and dictionary serialization."""
    res = ScaffoldResult(
        repo_name="demo-repo",
        repo_path=tmp_path,
        files_created=["pyproject.toml", "pytest.ini"],
        dependencies_detected=["requests", "pydantic"],
        dry_run=False,
        timestamp="2026-09-26T00:00:00Z",
    )
    data = res.to_dict()
    assert data["repo_name"] == "demo-repo"
    assert data["files_created"] == ["pyproject.toml", "pytest.ini"]
    assert "requests" in data["dependencies_detected"]

    json_str = res.to_json()
    parsed = json.loads(json_str)
    assert parsed["repo_name"] == "demo-repo"

    summary = res.summary()
    assert "Files Generated: 2" in summary
    assert "requests, pydantic" in summary


def test_detect_dependencies_ast(mock_scaffold_repo: Path):
    """Verifies AST dependency detection filters stdlib and local modules."""
    scaffolder = RemediationScaffolder()
    deps = scaffolder.detect_dependencies(mock_scaffold_repo)

    assert "requests" in deps
    assert "pydantic" in deps
    assert "sys" not in deps
    assert "os" not in deps
    assert "pathlib" not in deps
    assert "mypkg" not in deps


def test_scaffold_pyproject_and_docs(mock_scaffold_repo: Path):
    """Verifies synthesis of packaging manifests, pytest.ini, and doc expansion."""
    scaffolder = RemediationScaffolder()
    res = scaffolder.scaffold(mock_scaffold_repo, dry_run=False)

    assert "pyproject.toml" in res.files_created
    assert "pytest.ini" in res.files_created
    assert "README.md" in res.files_created
    assert "docs/ARCHITECTURE.md" in res.files_created
    assert "LICENSE" in res.files_created

    pyproject_content = (mock_scaffold_repo / "pyproject.toml").read_text(encoding="utf-8")
    assert 'name = "candidate_pkg"' in pyproject_content
    assert '"requests",' in pyproject_content
    assert '"pydantic",' in pyproject_content

    pytest_content = (mock_scaffold_repo / "pytest.ini").read_text(encoding="utf-8")
    assert "[pytest]" in pytest_content

    readme_content = (mock_scaffold_repo / "README.md").read_text(encoding="utf-8")
    assert len(readme_content) >= 500
    assert "## Architecture & Integration" in readme_content

    arch_content = (mock_scaffold_repo / "docs" / "ARCHITECTURE.md").read_text(encoding="utf-8")
    assert "candidate_pkg" in arch_content


def test_scaffold_dry_run(mock_scaffold_repo: Path):
    """Verifies dry-run mode performs analysis without modifying files."""
    scaffolder = RemediationScaffolder()
    res = scaffolder.scaffold(mock_scaffold_repo, dry_run=True)

    assert res.dry_run is True
    assert len(res.files_created) >= 4
    assert not (mock_scaffold_repo / "pyproject.toml").exists()
    assert not (mock_scaffold_repo / "pytest.ini").exists()
    assert not (mock_scaffold_repo / "docs" / "ARCHITECTURE.md").exists()


def test_scaffold_non_destructive_safety(mock_scaffold_repo: Path):
    """Verifies Inv-Remed-Safety-60: functional code is never altered."""
    src_file = mock_scaffold_repo / "core.py"
    initial_hash = hashlib.sha256(src_file.read_bytes()).hexdigest()

    scaffolder = RemediationScaffolder()
    scaffolder.scaffold(mock_scaffold_repo, dry_run=False)

    post_hash = hashlib.sha256(src_file.read_bytes()).hexdigest()
    assert initial_hash == post_hash


def test_cli_remediate_scaffold_dispatch(mock_scaffold_repo: Path, capsys: pytest.CaptureFixture):
    """Verifies CLI dispatch for darkos remediate scaffold."""
    exit_code = main(["remediate", "scaffold", str(mock_scaffold_repo), "--json"])
    assert exit_code == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["repo_name"] == "candidate_pkg"
    assert "pyproject.toml" in payload["files_created"]


def test_score_elevation_after_scaffold(mock_scaffold_repo: Path):
    """Verifies that scaffolding elevates Build and Documentation pillar scores."""
    initial_sc = QualityScorer.score_repository(mock_scaffold_repo)

    scaffolder = RemediationScaffolder()
    scaffolder.scaffold(mock_scaffold_repo, dry_run=False)

    post_sc = QualityScorer.score_repository(mock_scaffold_repo)

    # Build and Documentation pillars should both gain points
    assert post_sc.pillars["build"].score > initial_sc.pillars["build"].score
    assert post_sc.pillars["docs"].score > initial_sc.pillars["docs"].score
    assert post_sc.total_score > initial_sc.total_score
