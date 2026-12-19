"""D2/D3: boot commit stages exactly the patched files, never artifacts, and never fakes SHIPPED."""

import subprocess
from pathlib import Path

import pytest

from darkos.control.boot_session import format_result
from darkos.control.git import GitCommitter
from darkos.control.synthesizer import CodeSynthesizer
from darkos.isolation.runtime import _finalize_session

PASS = {"exit_code": 0, "passed": True, "duration_seconds": 0.1}
BR = "factory/M1-Phase-1"  # G8: shipping lands on a factory branch, never the current one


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


def _patch(repo: Path, rel: str, content: str) -> None:
    tx = CodeSynthesizer.get_active_transaction(repo) or CodeSynthesizer.begin_transaction(repo)
    tx.snapshot_file(rel)
    p = repo / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(content)


def _ship(repo: Path) -> dict:
    state = {"status": "shipped", "test_results": dict(PASS)}
    _finalize_session(state, repo, "M1", "Phase 1")
    return state


def _head_files(repo: Path, ref: str = BR) -> set:
    return set(_git(repo, "show", "--name-only", "--format=", ref).split())


def test_flat_layout_fix_is_committed(repo):
    (repo / "calc.py").write_text("def add(a, b): return a - b\n")
    _git(repo, "add", "calc.py")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "buggy")
    before = _git(repo, "rev-parse", "HEAD")
    _patch(repo, "calc.py", "def add(a, b): return a + b\n")
    state = _ship(repo)
    assert _git(repo, "rev-parse", BR) != before
    assert _git(repo, "rev-parse", "HEAD") == before  # G8: current branch untouched
    assert "calc.py" in _head_files(repo)
    assert state["commit_sha"] and state["status"] == "shipped"


def test_tests_dir_layout_fix_is_committed(repo):
    (repo / "tests").mkdir()
    (repo / "tests" / "helper.py").write_text("v = 1\n")
    _git(repo, "add", ".")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "base")
    before = _git(repo, "rev-parse", "HEAD")
    _patch(repo, "tests/helper.py", "v = 2\n")
    _patch(repo, "app/mod.py", "x = 1\n")
    _ship(repo)
    assert _git(repo, "rev-parse", BR) != before
    assert {"tests/helper.py", "app/mod.py"} <= _head_files(repo)


def test_unrelated_dirty_files_are_not_staged(repo):
    _patch(repo, "calc.py", "x = 1\n")
    (repo / "other.py").write_text("unrelated\n")
    _ship(repo)
    assert "other.py" not in _head_files(repo)
    assert "other.py" in _git(repo, "status", "--porcelain")


def test_uncommitted_patch_is_not_reported_shipped(repo, monkeypatch):
    _patch(repo, "calc.py", "x = 1\n")
    monkeypatch.setattr(GitCommitter, "_stage_known", classmethod(lambda cls, t, p, j: []))
    state = _ship(repo)
    assert state["status"] != "shipped"
    assert state["errors"]
    lines, code = format_result(state)
    assert code != 0
    assert not any("Milestone SHIPPED" in ln for ln in lines)


def test_failed_commit_is_not_reported_shipped(repo, monkeypatch):
    _patch(repo, "calc.py", "x = 1\n")
    monkeypatch.setattr(
        GitCommitter, "_execute_commit",
        classmethod(lambda cls, *a, **k: __import__("darkos.control.git", fromlist=["x"]).CommitResult(
            success=False, error="boom")),
    )
    state = _ship(repo)
    _, code = format_result(state)
    assert code != 0


@pytest.mark.parametrize("legacy", [False, True])
def test_build_artifacts_never_staged(repo, legacy):
    for rel in (
        "src/pkg/__pycache__/m.cpython-312.pyc",
        "pkg.egg-info/PKG-INFO",
        ".pytest_cache/v/cache/x",
        "stray.pyc",
        "src/pkg/__init__.py",
    ):
        f = repo / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("x")
    if legacy:
        res = GitCommitter.commit_on_pass(repo, "M1", "p", PASS)
    else:
        res = GitCommitter.commit_on_pass(
            repo, "M1", "p", PASS,
            paths=["src/pkg/__init__.py", "src/pkg/__pycache__/m.cpython-312.pyc", "stray.pyc", "pkg.egg-info/PKG-INFO"],
        )
    assert res.success and res.commit_sha
    files = _head_files(repo, "HEAD")  # direct commit_on_pass (no ship_branch)
    assert "src/pkg/__init__.py" in files
    assert not [f for f in files if f.endswith(".pyc") or "__pycache__" in f or "egg-info" in f or ".pytest_cache" in f]
