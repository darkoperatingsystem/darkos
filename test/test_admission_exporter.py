"""Unit and integration tests for Fleet Admission Exporter (Standard 50)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.ingest import (
    AdmissionExporter,
    FleetAdmissionManifest,
    FleetAdmissionRecord,
)


@pytest.fixture
def mock_grade_a_repo(tmp_path: Path) -> Path:
    """Creates a temporary Grade A repository."""
    repo = tmp_path / "valid_engine"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "valid-engine"\nversion = "0.1.0"\n',
        encoding="utf-8",
    )
    (repo / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
    (repo / "LICENSE").write_text("MIT License\n", encoding="utf-8")
    (repo / "README.md").write_text(
        "# Valid Engine\n\nHigh-performance autonomous compiler and AST engine.\n"
        + ("x" * 200),
        encoding="utf-8",
    )
    (repo / "core.py").write_text(
        '"""Core engine."""\n\ndef run_engine() -> bool:\n    return True\n',
        encoding="utf-8",
    )
    tests_dir = repo / "tests"
    tests_dir.mkdir()
    (tests_dir / "test_core.py").write_text(
        "from core import run_engine\ndef test_run(): assert run_engine() is True\n",
        encoding="utf-8",
    )
    return repo


@pytest.fixture
def mock_breached_repo(tmp_path: Path) -> Path:
    """Creates a temporary repository containing a critical credential leak."""
    repo = tmp_path / "breached_tool"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "README.md").write_text("# Breached\nInsecure.\n", encoding="utf-8")
    (repo / "secrets.py").write_text('AWS_KEY = "AKIA1111111111111111"\n', encoding="utf-8")
    return repo


@pytest.fixture
def mock_low_score_repo(tmp_path: Path) -> Path:
    """Creates a temporary Grade D/F repository."""
    repo = tmp_path / "stub_tool"
    repo.mkdir()
    (repo / "stub.txt").write_text("empty\n", encoding="utf-8")
    return repo


def test_admission_models_serialization(tmp_path: Path):
    """Verifies FleetAdmissionRecord and FleetAdmissionManifest serialization."""
    rec = FleetAdmissionRecord(
        repo_name="valid_engine",
        source_path=tmp_path / "src" / "valid_engine",
        staged_path=tmp_path / "admitted" / "software-engineering" / "valid_engine",
        score=88.5,
        grade="A",
        taxonomy_domain="software-engineering",
        security_verdict="CLEAN",
        exported_at="2026-09-26T00:00:00Z",
    )
    d = rec.to_dict()
    assert d["repo_name"] == "valid_engine"
    assert d["grade"] == "A"
    assert d["score"] == 88.5

    rec2 = FleetAdmissionRecord.from_dict(d)
    assert rec2.repo_name == rec.repo_name
    assert rec2.score == rec.score

    manifest = FleetAdmissionManifest(
        total_exported=1,
        target_dir=tmp_path / "admitted",
        domain_distribution={"software-engineering": 1},
        records=[rec],
        generated_at="2026-09-26T00:00:00Z",
    )
    assert manifest.total_exported == 1
    assert "software-engineering: 1" in manifest.summary()

    json_str = manifest.to_json()
    parsed = json.loads(json_str)
    assert parsed["total_exported"] == 1
    assert len(parsed["records"]) == 1


def test_export_single_admitted_repo(mock_grade_a_repo: Path, tmp_path: Path):
    """Verifies export of a single qualified repository into domain partition."""
    admit_dir = tmp_path / "admitted_vault"
    exporter = AdmissionExporter(admit_dir=admit_dir, min_grade="B", min_score=70.0)

    record = exporter.export_repo(mock_grade_a_repo, target_dir=admit_dir, dry_run=False)
    assert record is not None
    assert record.repo_name == "valid_engine"
    assert record.grade in ("A", "B")
    assert record.score >= 70.0
    assert record.security_verdict == "CLEAN"

    # Verify filesystem partition
    staged = admit_dir / record.taxonomy_domain / "valid_engine"
    assert staged.exists()
    assert (staged / "pyproject.toml").exists()
    assert (staged / "core.py").exists()


def test_export_dry_run(mock_grade_a_repo: Path, tmp_path: Path):
    """Verifies dry-run mode returns record without creating destination directories."""
    admit_dir = tmp_path / "admitted_vault"
    exporter = AdmissionExporter(admit_dir=admit_dir)

    record = exporter.export_repo(mock_grade_a_repo, target_dir=admit_dir, dry_run=True)
    assert record is not None
    assert not (admit_dir / record.taxonomy_domain / "valid_engine").exists()


def test_export_filters_security_breach_and_low_score(
    mock_breached_repo: Path, mock_low_score_repo: Path, tmp_path: Path
):
    """Verifies Inv-Fleet-Export-61: breached or sub-threshold repositories are disqualified."""
    admit_dir = tmp_path / "admitted_vault"
    exporter = AdmissionExporter(admit_dir=admit_dir, min_grade="B", min_score=70.0)

    # Security breach must return None
    assert exporter.export_repo(mock_breached_repo, target_dir=admit_dir) is None

    # Grade D/F repository must return None
    assert exporter.export_repo(mock_low_score_repo, target_dir=admit_dir) is None


def test_export_fleet_batch(mock_grade_a_repo: Path, mock_breached_repo: Path, tmp_path: Path):
    """Verifies batch fleet export and manifest synthesis."""
    fleet_dir = tmp_path / "fleet_staging"
    fleet_dir.mkdir()

    # Move repos into fleet staging
    r1 = fleet_dir / "repo_alpha"
    mock_grade_a_repo.rename(r1)

    r2 = fleet_dir / "repo_breach"
    mock_breached_repo.rename(r2)

    admit_dir = tmp_path / "admitted_vault"
    exporter = AdmissionExporter(admit_dir=admit_dir)

    manifest = exporter.export_fleet(source_root=fleet_dir, target_dir=admit_dir, dry_run=False)
    assert manifest.total_exported == 1
    assert "repo_alpha" in [r.repo_name for r in manifest.records]
    assert "repo_breach" not in [r.repo_name for r in manifest.records]

    manifest_file = admit_dir / "admitted_fleet.json"
    assert manifest_file.exists()
    data = json.loads(manifest_file.read_text(encoding="utf-8"))
    assert data["total_exported"] == 1


def test_cli_ingest_export_dispatch(mock_grade_a_repo: Path, tmp_path: Path, capsys: pytest.CaptureFixture):
    """Verifies darkos ingest export CLI execution."""
    fleet_dir = tmp_path / "fleet"
    fleet_dir.mkdir()
    r = fleet_dir / "repo_service"
    mock_grade_a_repo.rename(r)

    admit_dir = tmp_path / "admitted_out"
    manifest_file = tmp_path / "custom_manifest.json"

    exit_code = main([
        "ingest", "export",
        "--source", str(fleet_dir),
        "--target-dir", str(admit_dir),
        "--manifest", str(manifest_file),
        "--json",
    ])
    assert exit_code == 0
    assert manifest_file.exists()

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["total_exported"] == 1
    assert payload["records"][0]["repo_name"] == "repo_service"
