"""Unit and integration tests for quarantined external repository ingestion (Phase 59.1)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import stat
import pytest

from darkos.cli import main
from darkos.ingest import (
    CrawlRequest,
    CrawlSummary,
    GitHubCrawler,
    QuarantineEntry,
    QuarantineStatus,
    QuarantineWorkspace,
    RepoMetadata,
)


def test_models():
    """Asserts data models serialize and deserialize accurately."""
    meta = RepoMetadata(
        owner="bsommers",
        name="test-repo",
        clone_url="https://github.com/bsommers/test-repo.git",
        description="A test repository",
        primary_language="Python",
        stars=42,
    )
    assert meta.full_name == "bsommers/test-repo"
    meta_dict = meta.to_dict()
    assert RepoMetadata.from_dict(meta_dict).name == "test-repo"

    entry = QuarantineEntry(
        entry_id="bsommers/test-repo",
        repo_metadata=meta,
        staged_path=Path("/tmp/quarantine/bsommers/test-repo"),
        status=QuarantineStatus.STAGED,
        staged_at="2026-09-25T12:00:00Z",
    )
    entry_dict = entry.to_dict()
    reloaded = QuarantineEntry.from_dict(entry_dict)
    assert reloaded.entry_id == "bsommers/test-repo"
    assert reloaded.status == QuarantineStatus.STAGED

    summary = CrawlSummary(target="bsommers", total_discovered=10, entries=[entry])
    assert summary.to_dict()["total_discovered"] == 10


def test_quarantine_workspace_containment(tmp_path: Path):
    """Asserts CRMA containment and jail escape detection (Inv-CRMA-59.1)."""
    q_root = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_root)
    assert q_root.is_dir()
    assert ws.manifest_file.is_file()

    # Valid internal path
    internal = q_root / "bsommers" / "repo1"
    assert ws.validate_containment(internal) == internal.resolve()

    # Outside escape attempt
    outside = tmp_path / "outside_jail"
    with pytest.raises(PermissionError, match="escapes quarantine jail"):
        ws.validate_containment(outside)


def test_quarantine_sanitize_and_record(tmp_path: Path):
    """Asserts stripping of executable bits and git hook suppression (Inv-Sandbox-59.1)."""
    q_root = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_root)

    repo_dir = q_root / "bsommers" / "secure-repo"
    repo_dir.mkdir(parents=True)
    exec_script = repo_dir / "build.sh"
    exec_script.write_text("#!/bin/sh\necho malicious\n", encoding="utf-8")
    os.chmod(exec_script, 0o755)
    assert (exec_script.stat().st_mode & 0o111) != 0

    # Initialize dummy git directory
    (repo_dir / ".git").mkdir()

    meta = RepoMetadata(owner="bsommers", name="secure-repo", clone_url="https://example.com/repo.git")
    entry = ws.record_entry(meta, repo_dir, commit_hash="abc1234")

    assert entry.file_count >= 1
    assert entry.is_non_executable is True
    # Verify file mode has executable bits stripped
    assert (exec_script.stat().st_mode & 0o111) == 0

    # Verify manifest persistence
    ws2 = QuarantineWorkspace(root_dir=q_root)
    assert ws2.get_entry("bsommers/secure-repo") is not None


def test_crawler_filtering():
    """Asserts repository filtering by fork, archive, and language constraints."""
    repos = [
        RepoMetadata(owner="u", name="r1", clone_url="", is_fork=False, is_archived=False, primary_language="Python"),
        RepoMetadata(owner="u", name="r2", clone_url="", is_fork=True, is_archived=False, primary_language="Python"),
        RepoMetadata(owner="u", name="r3", clone_url="", is_fork=False, is_archived=True, primary_language="Rust"),
        RepoMetadata(owner="u", name="r4", clone_url="", is_fork=False, is_archived=False, primary_language="Go"),
    ]

    crawler = GitHubCrawler()
    # Filter 1: Exclude forks and archives
    req1 = CrawlRequest(target="u", include_forks=False, include_archived=False)
    res1 = crawler.filter_repositories(repos, req1)
    assert [r.name for r in res1] == ["r1", "r4"]

    # Filter 2: Filter by language
    req2 = CrawlRequest(target="u", include_forks=True, language="Python")
    res2 = crawler.filter_repositories(repos, req2)
    assert [r.name for r in res2] == ["r1", "r2"]


def test_crawler_crawl_with_mock_clone(tmp_path: Path):
    """Asserts end-to-end crawl cycle with simulated git clone."""
    q_root = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_root)

    def mock_clone(meta: RepoMetadata, dest: Path):
        dest.mkdir(parents=True, exist_ok=True)
        (dest / "README.md").write_text("# Mock Repo\n", encoding="utf-8")
        return True, "mockcommit123", None

    crawler = GitHubCrawler(quarantine=ws, clone_fn=mock_clone)
    mock_repos = [
        RepoMetadata(owner="bsommers", name="repo-alpha", clone_url="https://github.com/bsommers/repo-alpha"),
        RepoMetadata(owner="bsommers", name="repo-beta", clone_url="https://github.com/bsommers/repo-beta"),
    ]

    req = CrawlRequest(target="bsommers", limit=10)
    summary = crawler.crawl(req, mock_repos=mock_repos)

    assert summary.total_discovered == 2
    assert summary.total_cloned == 2
    assert (q_root / "bsommers" / "repo-alpha" / "README.md").is_file()
    assert ws.get_entry("bsommers/repo-alpha") is not None


def test_cli_ingest_crawl_and_status(tmp_path: Path, capsys):
    """Asserts DarkOS CLI dispatch for ingest crawl and status subcommands."""
    q_root = tmp_path / "quarantine_cli"

    # Ingest crawl with dry run
    rc_crawl = main(["ingest", "crawl", "bsommers", "--quarantine-dir", str(q_root), "--dry-run", "--json"])
    assert rc_crawl == 0
    crawl_out = json.loads(capsys.readouterr().out)
    assert crawl_out["target"] == "bsommers"

    # Ingest status
    rc_status = main(["ingest", "status", "--quarantine-dir", str(q_root), "--json"])
    assert rc_status == 0
    status_out = json.loads(capsys.readouterr().out)
    assert isinstance(status_out, list)
