"""G8: factory/* branch shipping, opt-in --push, and the `darkos approve` merge gate."""

import subprocess
import sys
from pathlib import Path

import pytest

from test_e2e_unattended import (  # noqa: F401 - fixtures
    FIXED, BROKEN, FakeLLM, MILESTONE, PHASE, assert_clean_baseline, boot, chat, env, git, out, repo,
)
from darkos.control.boot_session import format_result
from darkos.control.git import GitCommitter

BRANCH = f"factory/{MILESTONE}-{PHASE}"


def _ship(repo, env, extra=()):
    llm = FakeLLM(lambda n: (200, chat([{"path": "calc.py", "content": FIXED}])))
    try:
        e = dict(env, DARKOS_LLM_BASE_URL=llm.url)
        cmd = [sys.executable, "-m", "darkos.cli", "boot", str(repo), "--executor", "subprocess",
               "--milestone", MILESTONE, "--phase", PHASE, "--instruction", "make tests pass",
               "--max-iterations", "4", *extra]
        return subprocess.run(cmd, env=e, cwd=repo.parent, capture_output=True, text=True, timeout=120)
    finally:
        llm.close()


def _approve(repo, env, *args):
    return subprocess.run([sys.executable, "-m", "darkos.cli", "approve", "--repo", str(repo), *args],
                          env=env, cwd=repo.parent, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)


# ---- unit ----
@pytest.mark.parametrize("m,p,want", [
    ("M1", "P1", "factory/M1-P1"),
    ("M 1/x", "Phase: 2!", "factory/M-1-x-Phase-2"),
    ("..", "a..b", "factory/a.b"),
    ("", "", "factory/run"),
])
def test_branch_name_sanitized(m, p, want):
    assert GitCommitter.factory_branch_name(m, p) == want


def test_branch_collision_gets_suffix(repo):
    git(repo, "branch", BRANCH)
    git(repo, "branch", BRANCH + "-2")
    assert GitCommitter.unique_branch_name(repo, MILESTONE, PHASE) == BRANCH + "-3"


def test_result_names_branch_and_sha_and_approve_hint():
    lines, code = format_result({"status": "shipped", "commit_sha": "abc1234", "branch": BRANCH, "journal_path": "j/x.md"})
    text = "\n".join(lines)
    assert code == 0 and "abc1234" in text and BRANCH in text
    assert f"branch {BRANCH} ready; run darkos approve" in text


def test_ship_branch_failure_leaves_no_branch(repo, monkeypatch):
    (repo / "calc.py").write_text(FIXED)
    monkeypatch.setattr(GitCommitter, "_execute_commit", classmethod(
        lambda cls, *a, **k: __import__("darkos.control.git", fromlist=["x"]).CommitResult(success=False, error="boom")))
    res = GitCommitter.commit_on_pass(repo, "M1", "P1", {"exit_code": 0, "passed": True, "duration_seconds": 0.1},
                                      paths=["calc.py"], ship_branch=True)
    assert not res.success
    assert git(repo, "branch", "--list", "factory/*").strip() == ""
    assert git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"


# ---- e2e ----
def test_boot_ships_to_factory_branch_main_untouched(repo, env):
    before = git(repo, "rev-parse", "main").strip()
    p = _ship(repo, env)
    assert p.returncode == 0, out(p)
    assert git(repo, "rev-parse", "main").strip() == before
    assert git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
    assert_clean_baseline(repo)
    assert git(repo, "show", f"{BRANCH}:calc.py") == FIXED
    sha = git(repo, "rev-parse", "--short", BRANCH).strip()
    assert BRANCH in p.stdout and sha[:7] in p.stdout
    assert f"branch {BRANCH} ready; run darkos approve" in p.stdout


def test_second_boot_gets_suffixed_branch(repo, env):
    assert _ship(repo, env).returncode == 0
    assert _ship(repo, env).returncode == 0
    assert BRANCH + "-2" in git(repo, "branch", "--list", "factory/*")


def test_no_push_by_default_and_push_only_factory_branch(repo, env, tmp_path):
    origin = tmp_path / "origin.git"
    subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
    git(repo, "remote", "add", "origin", str(origin))
    assert _ship(repo, env).returncode == 0
    assert subprocess.run(["git", "branch", "--list"], cwd=origin, capture_output=True, text=True).stdout.strip() == ""
    p = _ship(repo, env, ["--push"])  # second run -> -2 branch
    assert p.returncode == 0, out(p)
    remote = subprocess.run(["git", "branch", "--list"], cwd=origin, capture_output=True, text=True).stdout.split()
    assert remote == [BRANCH + "-2"], remote


def test_approve_yes_merges_into_main(repo, env):
    assert _ship(repo, env).returncode == 0
    lst = _approve(repo, env, "--list")
    assert BRANCH in lst.stdout
    p = _approve(repo, env, "--latest", "--yes")
    assert p.returncode == 0, out(p)
    assert git(repo, "show", "main:calc.py") == FIXED
    assert git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
    assert git(repo, "status", "--porcelain").strip() == ""


def test_approve_without_yes_noninteractive_does_not_merge(repo, env):
    assert _ship(repo, env).returncode == 0
    before = git(repo, "rev-parse", "main").strip()
    p = _approve(repo, env, BRANCH)
    assert p.returncode != 0
    assert "Nothing merged" in p.stdout
    assert git(repo, "rev-parse", "main").strip() == before
    assert BRANCH in p.stdout  # commit list shown


def test_approve_diverged_main_clean_merge_and_conflict_refused(repo, env):
    assert _ship(repo, env).returncode == 0
    (repo / "other.txt").write_text("x\n")
    git(repo, "add", "other.txt")
    git(repo, "commit", "-qm", "other")
    assert _approve(repo, env, BRANCH, "--yes").returncode == 0
    assert git(repo, "show", "main:calc.py") == FIXED and (repo / "other.txt").exists()

    # conflicting divergence is refused and main left intact
    git(repo, "checkout", "-q", "-b", "factory/conflict", "HEAD~2")
    (repo / "calc.py").write_text("def add(a, b):\n    return 42\n")
    git(repo, "commit", "-qam", "conflict")
    git(repo, "checkout", "-q", "main")
    before = git(repo, "rev-parse", "main").strip()
    p = _approve(repo, env, "factory/conflict", "--yes")
    assert p.returncode != 0
    assert git(repo, "rev-parse", "main").strip() == before
    assert git(repo, "status", "--porcelain").strip() == ""


def test_approve_refuses_non_factory_branch(repo, env):
    git(repo, "branch", "feature")
    assert _approve(repo, env, "feature", "--yes").returncode != 0


def test_halted_run_leaves_no_factory_branch(repo, env):
    llm = FakeLLM(lambda n: (500, "boom"))
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0
    assert git(repo, "branch", "--list", "factory/*").strip() == ""
    assert git(repo, "symbolic-ref", "--short", "HEAD").strip() == "main"
    assert_clean_baseline(repo)
