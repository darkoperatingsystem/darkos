"""Unit and integration tests for quarantine storage metrics and quotas (Standard 50)."""

import json
from pathlib import Path
import pytest
import sys

from darkos.commands.quarantine import QuarantineCommand
from darkos.quarantine import (
    QuarantineBudgetConfig,
    QuarantineQuotaReport,
    QuarantineStorageMetrics,
    QuarantineStorageTracker,
    StorageCategory,
    StorageCategoryMetrics,
    format_bytes,
    parse_size,
)


def test_format_bytes_and_parse_size():
    assert format_bytes(500) == "500 B"
    assert format_bytes(1024) == "1024 B" or "1 KB" in format_bytes(1024)
    assert format_bytes(1024 * 1024) == "1.00 MB"
    assert format_bytes(1024 * 1024 * 1024) == "1.00 GB"

    assert parse_size(1000) == 1000
    assert parse_size("1024") == 1024
    assert parse_size("10KB") == 10 * 1024
    assert parse_size("500MB") == 500 * 1024 * 1024
    assert parse_size("2GB") == 2 * 1024 * 1024 * 1024
    assert parse_size("1TB") == 1024 * 1024 * 1024 * 1024

    with pytest.raises(ValueError):
        parse_size("invalid-size")


def test_models_serialization():
    cat = StorageCategoryMetrics(
        category=StorageCategory.RAW_CRAWLS,
        total_bytes=1048576,
        total_files=42,
        entry_count=3,
        details={"user": "bsommers"},
    )
    d = cat.to_dict()
    assert d["category"] == StorageCategory.RAW_CRAWLS
    assert d["human_size"] == "1.00 MB"
    cat_rec = StorageCategoryMetrics.from_dict(d)
    assert cat_rec.total_bytes == 1048576

    cfg = QuarantineBudgetConfig(max_bytes=1000, max_entries=50, warning_ratio=0.75)
    cfg_d = cfg.to_dict()
    assert cfg_d["max_bytes"] == 1000
    cfg_rec = QuarantineBudgetConfig.from_dict(cfg_d)
    assert cfg_rec.warning_ratio == 0.75

    metrics = QuarantineStorageMetrics(
        root_path=Path("/tmp/quarantine"),
        total_bytes=2048,
        total_files=10,
        total_entries=2,
        category_metrics={StorageCategory.RAW_CRAWLS: cat},
        scanned_at="2026-09-26T22:00:00Z",
    )
    m_d = metrics.to_dict()
    assert m_d["total_bytes"] == 2048
    m_rec = QuarantineStorageMetrics.from_dict(m_d)
    assert m_rec.total_entries == 2

    report = QuarantineQuotaReport(
        metrics=metrics,
        config=cfg,
        status="WARNING",
        usage_bytes_percent=85.0,
        usage_entries_percent=40.0,
    )
    r_d = report.to_dict()
    assert r_d["status"] == "WARNING"
    summary = report.human_summary()
    assert "WARNING" in summary
    assert "Categories:" in summary


def test_storage_tracker_measure_mock(tmp_path: Path):
    quarantine_root = tmp_path / "quarantine"
    quarantine_root.mkdir()

    # 1. raw_crawls
    user_dir = quarantine_root / "bsommers" / "repo1"
    user_dir.mkdir(parents=True)
    (user_dir / "file1.txt").write_text("hello" * 100, encoding="utf-8")

    # 2. admitted
    admitted_repo = quarantine_root / "admitted" / "autonomous-ai" / "repo2"
    admitted_repo.mkdir(parents=True)
    (admitted_repo / "app.py").write_text("print('test')" * 50, encoding="utf-8")

    # 3. archives
    archives_dir = quarantine_root / "archives" / "autonomous-ai"
    archives_dir.mkdir(parents=True)
    (archives_dir / "repo2.tar.gz").write_bytes(b"dummy archive data" * 20)

    # 4. scratch
    scratch_dir = quarantine_root / "remediation_scratch" / "test_scratch"
    scratch_dir.mkdir(parents=True)
    (scratch_dir / "temp.log").write_text("log data", encoding="utf-8")

    # 5. other
    (quarantine_root / "quarantine_manifest.json").write_text("{}", encoding="utf-8")

    tracker = QuarantineStorageTracker(quarantine_dir=quarantine_root)
    metrics = tracker.measure()

    assert metrics.total_bytes > 0
    assert metrics.total_files >= 5
    assert metrics.total_entries >= 4

    cats = metrics.category_metrics
    assert cats[StorageCategory.RAW_CRAWLS].entry_count == 1
    assert cats[StorageCategory.ADMITTED].entry_count == 1
    assert cats[StorageCategory.ARCHIVES].entry_count == 1
    assert cats[StorageCategory.SCRATCH].entry_count >= 1
    assert cats[StorageCategory.OTHER].total_files == 1


def test_storage_tracker_symlink_containment(tmp_path: Path):
    """Verifies Inv-Quota-Precision-62: external symlinks are not traversed."""
    external_dir = tmp_path / "external_data"
    external_dir.mkdir()
    # Create 500 KB file in external dir
    (external_dir / "huge_payload.bin").write_bytes(b"A" * (500 * 1024))

    quarantine_root = tmp_path / "quarantine"
    quarantine_root.mkdir()
    repo_dir = quarantine_root / "testuser" / "repo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "small.txt").write_text("small", encoding="utf-8")

    # Symlink to external directory inside repo
    symlink_path = repo_dir / "external_link"
    try:
        symlink_path.symlink_to(external_dir)
    except (OSError, NotImplementedError):
        pytest.skip("Symlinks not supported in this environment")

    tracker = QuarantineStorageTracker(quarantine_dir=quarantine_root)
    metrics = tracker.measure()

    # The 500 KB external payload must NOT be counted in total_bytes
    assert metrics.total_bytes < 100 * 1024


def test_quota_evaluation_thresholds(tmp_path: Path):
    metrics = QuarantineStorageMetrics(
        root_path=tmp_path,
        total_bytes=1000,
        total_files=10,
        total_entries=5,
    )

    tracker = QuarantineStorageTracker(quarantine_dir=tmp_path)

    # 1. OK
    cfg_ok = QuarantineBudgetConfig(max_bytes=2000, max_entries=10, warning_ratio=0.8)
    report_ok = tracker.evaluate_quota(metrics, cfg_ok)
    assert report_ok.status == "OK"

    # 2. WARNING on bytes
    cfg_warn = QuarantineBudgetConfig(max_bytes=1200, max_entries=10, warning_ratio=0.8)
    report_warn = tracker.evaluate_quota(metrics, cfg_warn)
    assert report_warn.status == "WARNING"

    # 3. WARNING on entries
    cfg_warn_e = QuarantineBudgetConfig(max_bytes=5000, max_entries=6, warning_ratio=0.8)
    report_warn_e = tracker.evaluate_quota(metrics, cfg_warn_e)
    assert report_warn_e.status == "WARNING"

    # 4. BREACH on bytes
    cfg_breach_b = QuarantineBudgetConfig(max_bytes=800, max_entries=10, warning_ratio=0.8)
    report_breach_b = tracker.evaluate_quota(metrics, cfg_breach_b)
    assert report_breach_b.status == "BREACH"

    # 5. BREACH on entries
    cfg_breach_e = QuarantineBudgetConfig(max_bytes=2000, max_entries=4, warning_ratio=0.8)
    report_breach_e = tracker.evaluate_quota(metrics, cfg_breach_e)
    assert report_breach_e.status == "BREACH"


def test_cli_quarantine_quota_dispatch(tmp_path: Path, capsys):
    quarantine_root = tmp_path / "quarantine"
    quarantine_root.mkdir()
    (quarantine_root / "manifest.json").write_text("{}", encoding="utf-8")

    cmd = QuarantineCommand()

    import argparse
    # 1. Test human summary output
    args = argparse.Namespace(
        quarantine_action="quota",
        quarantine_dir=quarantine_root,
        max_size="1GB",
        max_entries=100,
        warning_ratio=0.8,
        json=False,
    )
    exit_code = cmd.execute(args)
    assert exit_code == 0
    out = capsys.readouterr().out
    assert "Quarantine Storage Quota Status: OK" in out
    assert "manifest.json" not in out or "other" in out

    # 2. Test JSON output
    args_json = argparse.Namespace(
        quarantine_action="quota",
        quarantine_dir=quarantine_root,
        max_size="1B",  # will trigger breach (2 bytes > 1 byte)
        max_entries=100,
        warning_ratio=0.8,
        json=True,
    )
    exit_code_json = cmd.execute(args_json)
    assert exit_code_json == 2  # BREACH
    out_json = capsys.readouterr().out
    data = json.loads(out_json)
    assert data["status"] == "BREACH"
    assert data["usage_bytes_percent"] >= 100.0
