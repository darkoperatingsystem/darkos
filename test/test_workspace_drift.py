"""Unit and Integration Tests for WorkspaceDriftDetector (Phase 44.3)."""

import json
from pathlib import Path
import subprocess

import pytest
from darkos.cli import main
from darkos.control.drift import (
    RepoDriftRecord,
    WorkspaceDriftDetector,
    WorkspaceDriftSummary,
)


def _init_git_repo(path: Path, commit_msg: str = "Init") -> str:
    """Helper to initialize a git repo with a commit and return HEAD SHA."""
    path.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(path), check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(path), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(path), check=True)
    (path / "README.md").write_text(f"Repo {path.name}")
    subprocess.run(["git", "add", "README.md"], cwd=str(path), check=True)
    subprocess.run(["git", "commit", "-m", commit_msg], cwd=str(path), check=True, stdout=subprocess.PIPE)
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), check=True, stdout=subprocess.PIPE, text=True)
    return res.stdout.strip()


def test_drift_missing_in_target(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"
    _init_git_repo(source / "flowscope")

    detector = WorkspaceDriftDetector()
    drift_map, summary = detector.detect_drift(target_root=target, source_root=source)

    assert "flowscope" in drift_map
    rec = drift_map["flowscope"]
    assert rec.exists_in_source is True
    assert rec.exists_in_target is False
    assert rec.has_drift is True
    assert summary.missing_target >= 1
    assert summary.drift_detected is True


def test_drift_uncommitted_changes(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"
    _init_git_repo(source / "flowscope")

    # Add uncommitted modification
    (source / "flowscope" / "new_file.py").write_text("print('hello')")

    detector = WorkspaceDriftDetector()
    drift_map, summary = detector.detect_drift(target_root=target, source_root=source)

    rec = drift_map["flowscope"]
    assert len(rec.uncommitted_changes) > 0
    assert rec.has_drift is True
    assert summary.with_uncommitted >= 1


def test_drift_untracked_env_files(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"
    _init_git_repo(source / "flowscope")

    # Add untracked .env file
    (source / "flowscope" / ".env.local").write_text("SECRET=123")

    detector = WorkspaceDriftDetector()
    drift_map, summary = detector.detect_drift(target_root=target, source_root=source)

    rec = drift_map["flowscope"]
    assert ".env.local" in rec.untracked_env_files
    assert rec.has_drift is True
    assert summary.with_env >= 1


def test_drift_head_match_and_mismatch(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"

    source_head = _init_git_repo(source / "flowscope", "First commit")
    
    # Clone source to target to match HEAD
    target_repo = target / "systems-programming" / "flowscope"
    target_repo.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "clone", str(source / "flowscope"), str(target_repo)], check=True, stdout=subprocess.PIPE)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(target_repo), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(target_repo), check=True)

    detector = WorkspaceDriftDetector()
    drift_map, _ = detector.detect_drift(target_root=target, source_root=source)
    assert drift_map["flowscope"].head_match is True

    # Make new commit in target to cause mismatch
    (target_repo / "edit.txt").write_text("edit")
    subprocess.run(["git", "add", "edit.txt"], cwd=str(target_repo), check=True)
    subprocess.run(["git", "commit", "-m", "Mismatch commit"], cwd=str(target_repo), check=True, stdout=subprocess.PIPE)

    drift_map2, summary2 = detector.detect_drift(target_root=target, source_root=source)
    assert drift_map2["flowscope"].head_match is False
    assert summary2.head_mismatches >= 1


def test_discover_orphans(tmp_path: Path):
    source = tmp_path / "src"
    _init_git_repo(source / "flowscope")  # recognized taxonomy repo
    _init_git_repo(source / "unrecognized-rogue-repo-123")  # orphan

    detector = WorkspaceDriftDetector()
    orphans = detector.discover_orphans(source)
    assert "unrecognized-rogue-repo-123" in orphans
    assert "flowscope" not in orphans


def test_domain_filtering(tmp_path: Path):
    target = tmp_path / "ecosystem"
    source = tmp_path / "src"

    detector = WorkspaceDriftDetector()
    drift_map, summary = detector.detect_drift(
        target_root=target,
        source_root=source,
        domain_filter="systems-programming",
    )
    assert len(drift_map) == 2
    assert "flowscope" in drift_map
    assert "gael" in drift_map
    assert "factory_instructions" not in drift_map


def test_cli_drift_json_format(tmp_path: Path, capsys):
    target = tmp_path / "test_eco"
    source = tmp_path / "test_src"
    target.mkdir()
    source.mkdir()

    ret = main([
        "workspace",
        "drift",
        "--target-root",
        str(target),
        "--source-root",
        str(source),
        "--domain",
        "systems-programming",
        "--json",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert "summary" in data
    assert "repositories" in data
    assert "flowscope" in data["repositories"]


def test_cli_drift_strict_mode(tmp_path: Path):
    target = tmp_path / "test_eco"
    source = tmp_path / "test_src"
    _init_git_repo(source / "flowscope")

    # With missing repo in target, --strict returns 1
    ret = main([
        "workspace",
        "drift",
        "--target-root",
        str(target),
        "--source-root",
        str(source),
        "--strict",
    ])
    assert ret == 1
