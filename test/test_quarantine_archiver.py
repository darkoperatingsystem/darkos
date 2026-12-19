"""Unit tests for Quarantine Cold Archive Compression & Restoration Engine (Phase 62.3)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import tarfile
import tempfile
import pytest

from darkos.commands.quarantine import QuarantineCommand
from darkos.quarantine import (
    ArchiveRecord,
    ArchiveSecurityError,
    ArchiveSummary,
    QuarantineArchiver,
)


@pytest.fixture
def temp_quarantine_env(tmp_path: Path):
    """Sets up a temporary quarantine directory structure."""
    q_dir = tmp_path / "quarantine"
    admitted = q_dir / "admitted"
    archives = q_dir / "archives"
    admitted.mkdir(parents=True)
    archives.mkdir(parents=True)

    # Seed an admitted repo
    repo_dir = admitted / "fast_python" / "test_repo"
    repo_dir.mkdir(parents=True)
    (repo_dir / "main.py").write_text("print('hello world')\n" * 50)
    (repo_dir / "README.md").write_text("# Test Repo\n" * 20)
    (repo_dir / "scorecard.json").write_text(json.dumps({
        "scorecard": {"final_score": 92.0, "letter_grade": "A"},
        "recommended_taxonomy": "fast_python"
    }))

    return q_dir, repo_dir


def test_archive_single_repo_success(temp_quarantine_env):
    """Verifies single repository compression, SHA-256 calculation, and source removal."""
    q_dir, repo_dir = temp_quarantine_env
    archiver = QuarantineArchiver(quarantine_dir=q_dir)

    record = archiver.archive_repo(repo_dir, domain="fast_python", remove_source=True, dry_run=False)

    assert record.status == "SUCCESS"
    assert record.repo_name == "test_repo"
    assert record.domain == "fast_python"
    assert record.source_removed is True
    assert not repo_dir.exists()  # Source directory removed post-verification
    assert record.archive_path.exists()
    assert record.sha256 != ""
    assert record.compressed_bytes > 0
    assert record.uncompressed_bytes > record.compressed_bytes
    assert record.space_saved_bytes > 0


def test_archive_keep_source(temp_quarantine_env):
    """Verifies archiving with remove_source=False preserves source directory."""
    q_dir, repo_dir = temp_quarantine_env
    archiver = QuarantineArchiver(quarantine_dir=q_dir)

    record = archiver.archive_repo(repo_dir, domain="fast_python", remove_source=False, dry_run=False)

    assert record.status == "SUCCESS"
    assert record.source_removed is False
    assert repo_dir.exists()
    assert record.archive_path.exists()


def test_archive_dry_run(temp_quarantine_env):
    """Verifies dry-run simulation creates no archive and deletes nothing."""
    q_dir, repo_dir = temp_quarantine_env
    archiver = QuarantineArchiver(quarantine_dir=q_dir)

    record = archiver.archive_repo(repo_dir, domain="fast_python", remove_source=True, dry_run=True)

    assert record.status == "SIMULATED"
    assert record.source_removed is False
    assert repo_dir.exists()
    assert not record.archive_path.exists()
    assert record.sha256 == "SIMULATED_HASH"


def test_archive_admitted_batch(temp_quarantine_env):
    """Verifies batch archiving across multiple admitted domain partitions."""
    q_dir, _ = temp_quarantine_env
    archiver = QuarantineArchiver(quarantine_dir=q_dir)

    # Add another domain & repo
    sec_repo = q_dir / "admitted" / "reasoning_engine" / "agent_brain"
    sec_repo.mkdir(parents=True)
    (sec_repo / "agent.py").write_text("class Brain: pass\n" * 100)

    summary = archiver.archive_admitted(remove_source=True, dry_run=False)

    assert summary.total_archives == 2
    assert summary.total_uncompressed_bytes > summary.total_compressed_bytes
    assert summary.total_space_saved_bytes > 0
    assert len(summary.records) == 2
    assert not (q_dir / "admitted" / "fast_python" / "test_repo").exists()
    assert not sec_repo.exists()

    # Check summary dict and human summary
    d = summary.to_dict()
    assert d["total_archives"] == 2
    assert "Human" not in d
    assert "Quarantine Cold Archiving Complete" in summary.human_summary()


def test_unpack_repo_success(temp_quarantine_env, tmp_path: Path):
    """Verifies unpacking a verified archive restores exact file contents."""
    q_dir, repo_dir = temp_quarantine_env
    archiver = QuarantineArchiver(quarantine_dir=q_dir)

    record = archiver.archive_repo(repo_dir, domain="fast_python", remove_source=True, dry_run=False)
    assert record.archive_path.exists()

    restore_dir = tmp_path / "restored"
    target = archiver.unpack_repo(record.archive_path, target_dir=restore_dir)

    assert target == restore_dir
    unpacked_repo = restore_dir / "test_repo"
    assert unpacked_repo.exists()
    assert (unpacked_repo / "main.py").exists()
    assert "hello world" in (unpacked_repo / "main.py").read_text()


def test_unpack_tar_slip_rejection(tmp_path: Path):
    """Verifies Tar Slip path traversal attacks are rejected (Inv-Archive-Traversal-62)."""
    malicious_archive = tmp_path / "evil.tar.gz"
    with tarfile.open(malicious_archive, "w:gz") as tar:
        data = b"malicious content"
        ti = tarfile.TarInfo(name="../escape.txt")
        ti.size = len(data)
        tar.addfile(ti, io.BytesIO(data))

    archiver = QuarantineArchiver()
    dest = tmp_path / "unpack_dest"

    with pytest.raises(ArchiveSecurityError, match="Malicious archive member with path traversal"):
        archiver.unpack_repo(malicious_archive, target_dir=dest)

    assert not (tmp_path / "escape.txt").exists()


def test_cli_archive_and_unpack(temp_quarantine_env, monkeypatch):
    """Verifies CLI dispatch for 'darkos quarantine archive' and 'darkos quarantine unpack'."""
    q_dir, repo_dir = temp_quarantine_env

    # 1. Test CLI archive (dry-run)
    cmd = QuarantineCommand()
    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

    args = parser.parse_args(["quarantine", "archive", "--quarantine-dir", str(q_dir), "--all-admitted", "--json"])
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured)
    rc = cmd.execute(args)
    assert rc == 0
    res = json.loads(captured.getvalue())
    assert res["dry_run"] is True
    assert res["total_archives"] == 1

    # 2. Test CLI archive (--apply)
    args_apply = parser.parse_args(["quarantine", "archive", "--quarantine-dir", str(q_dir), "--all-admitted", "--apply", "--json"])
    captured_apply = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured_apply)
    rc_apply = cmd.execute(args_apply)
    assert rc_apply == 0
    res_apply = json.loads(captured_apply.getvalue())
    assert res_apply["dry_run"] is False
    assert res_apply["total_archives"] == 1
    archive_file = res_apply["records"][0]["archive_path"]

    # 3. Test CLI unpack
    restore_target = q_dir / "cli_restored"
    args_unpack = parser.parse_args(["quarantine", "unpack", archive_file, "--target-dir", str(restore_target), "--json"])
    captured_unpack = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured_unpack)
    rc_unpack = cmd.execute(args_unpack)
    assert rc_unpack == 0
    res_unpack = json.loads(captured_unpack.getvalue())
    assert res_unpack["archive"] == archive_file
    assert Path(res_unpack["restored_to"]).exists()
