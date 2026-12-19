"""Characterization tests pinning GitCommitter.commit_on_pass behavior (P2.5c)."""

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from darkos.control.git import GitCommitter

PASS = {"exit_code": 0, "duration_seconds": 1.5}


def _git(d: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=d, capture_output=True, text=True, check=True).stdout


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q")
    _git(tmp_path, "config", "user.email", "t@t")
    _git(tmp_path, "config", "user.name", "t")
    (tmp_path / "README.md").write_text("x")
    _git(tmp_path, "add", ".")
    _git(tmp_path, "-c", "commit.gpgsign=false", "commit", "-qm", "init")
    return tmp_path


def test_no_git_repo_generates_journal_only(tmp_path):
    res = GitCommitter.commit_on_pass(tmp_path, "M1", "Phase 1", PASS)
    assert res.success and res.files_staged == [] and res.commit_sha is None
    assert res.journal_path.exists()
    assert "no .git repository" in res.message


def test_clean_repo_nothing_to_commit(repo):
    res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert res.success and res.message == "Clean workspace; nothing to commit."
    assert res.journal_path is None
    assert not (repo / "journal").exists()


def test_only_disallowed_changes_is_clean(repo):
    (repo / "secret.txt").write_text("x")
    (repo / "journal").mkdir()
    (repo / "journal" / "a.md").write_text("x")
    res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert res.success and res.message == "Clean workspace; nothing to commit."


def test_successful_commit_stages_allowed_only(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x=1")
    (repo / "secret.txt").write_text("x")
    res = GitCommitter.commit_on_pass(repo, "M1", "Phase 2!", PASS)
    assert res.success and res.error is None
    assert res.commit_sha == _git(repo, "rev-parse", "HEAD").strip()[:7]
    assert "src/a.py" in res.files_staged
    assert any(f.startswith("journal/") for f in res.files_staged)
    assert "secret.txt" not in res.files_staged
    assert res.message.startswith("feat(phase-2): M1 verified passing [autonomous]")
    assert "Test Evidence: Exit code 0 in 1.50s" in res.message
    assert f"Journal: {res.journal_path.name}" in res.message
    assert "secret.txt" in _git(repo, "status", "--porcelain")


def test_empty_phase_slug_defaults_to_verification(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    res = GitCommitter.commit_on_pass(repo, "M1", "!!!", PASS)
    assert res.message.startswith("feat(verification): M1")


def test_failed_run_refuses_commit(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    res = GitCommitter.commit_on_pass(repo, "M1", "p", {"exit_code": 1})
    assert res.success is False and res.files_staged == []
    assert "Refusing to commit" in res.error and res.journal_path.exists()


def test_lock_contention(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    with patch.object(GitCommitter, "wait_for_git_lock", return_value=False):
        res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert not res.success and res.journal_path is not None
    assert res.error.startswith("Git lock contention")


def test_prestaged_disallowed_aborts(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    (repo / "bad.txt").write_text("x")
    _git(repo, "add", "bad.txt")
    res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert not res.success
    assert res.error.startswith("Pre-staged files outside allowlist detected")
    assert "bad.txt" in res.error
    assert "src/a.py" in res.files_staged  # -uall lists individual files


def test_commit_failure_reports_error(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    real = subprocess.run

    def fake(args, *a, **k):
        if "commit" in args:
            raise subprocess.CalledProcessError(1, args, stderr="boom\n")
        return real(args, *a, **k)

    with patch("darkos.control.git.subprocess.run", side_effect=fake):
        res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert not res.success and res.error == "Git commit failed: boom"
    assert "src/a.py" in res.files_staged  # from `git diff --staged`


def test_status_failure_in_main_flow(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    real = subprocess.run
    calls = {"n": 0}

    def fake(args, *a, **k):
        if args[:2] == ["git", "status"]:
            calls["n"] += 1
            if calls["n"] == 2:
                raise OSError("nope")
        return real(args, *a, **k)

    with patch("darkos.control.git.subprocess.run", side_effect=fake):
        res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert not res.success and res.error == "Failed to check git status: nope"


def test_rev_parse_failure_falls_back_to_stdout_sha(repo):
    (repo / "src").mkdir()
    (repo / "src" / "a.py").write_text("x")
    real = subprocess.run

    def fake(args, *a, **k):
        if args[:2] == ["git", "rev-parse"]:
            raise OSError("x")
        return real(args, *a, **k)

    with patch("darkos.control.git.subprocess.run", side_effect=fake):
        res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    assert res.success and res.commit_sha == _git(repo, "rev-parse", "HEAD").strip()[:7]
