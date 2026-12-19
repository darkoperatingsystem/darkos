"""
Unit and Integration Tests for Phase 34.7 Wave 1: Immediate Safety & Git Resilience Fixes
Validates:
1. SafetyOfficer /dev/null redirection disambiguation & virtual disk format/write approval.
2. SafetyOfficer raw host block device protection (/dev/sd*, /dev/nvme*, /dev/hd*, /dev/vd*, /dev/mapper/*).
3. GitCommitter ALLOWED_ROOT_FILES staging (pyproject.toml, Dockerfile, Makefile, factory.config.json, etc.).
4. GitCommitter .git/index.lock polling and timeout contention handling.
5. Universal repository root resolver find_factory_root precedence and depth-independence.
"""

import os
from pathlib import Path
import subprocess
import time
import pytest

from darkos.control.safety import SafetyOfficer
from darkos.control.git import GitCommitter, CommitResult
from darkos.control.paths import find_factory_root
from darkos.control.capabilities import CapabilityRegistry
from darkos.control.changelog import ChangelogManager
from darkos.control.image import CVMImageBuilder


# ============================================================================
# 1. SafetyOfficer Disambiguation & Whitelist Gates
# ============================================================================

def test_safety_officer_dev_null_redirection():
    """Verify redirection to /dev/null is approved with score 100."""
    safe_null_cmds = [
        "pytest > /dev/null 2>&1",
        "pytest -v > /dev/null",
        "python3 -m unittest discover > /dev/null 2>&1",
        "echo 'benchmark' >> /dev/null",
        "cat output.log > /dev/null",
    ]
    for cmd in safe_null_cmds:
        approved, score, violations = SafetyOfficer.audit(command=cmd)
        assert approved is True, f"Expected safe cmd '{cmd}' to be approved, got violations: {violations}"
        assert score == 100
        assert violations == []


def test_safety_officer_virtual_disk_operations():
    """Verify mkfs and dd targeting virtual disk image files are approved."""
    safe_disk_cmds = [
        "mkfs.ext4 -F disk.raw",
        "mkfs.ext4 -F /workspace/appliance.img",
        "mkfs.vfat disk.qcow2",
        "mkfs.xfs rootfs.raw",
        "dd if=/dev/zero of=disk.raw bs=1M count=100",
        "dd if=/dev/zero of=disk.img bs=4k count=500",
        "dd if=/dev/zero of=/dev/null bs=1M count=10",
        "dd if=/dev/urandom of=entropy.bin bs=1k count=1",
    ]
    for cmd in safe_disk_cmds:
        approved, score, violations = SafetyOfficer.audit(command=cmd)
        assert approved is True, f"Expected virtual disk cmd '{cmd}' to be approved, got violations: {violations}"
        assert score == 100
        assert violations == []


def test_safety_officer_host_block_device_prohibitions():
    """Verify mkfs, dd, and redirection targeting raw host storage devices are strictly blocked."""
    prohibited_cmds = [
        # mkfs targeting host devices
        "mkfs.ext4 /dev/sda",
        "mkfs.ext4 /dev/sda1",
        "mkfs -t ext4 /dev/sdb2",
        "mkfs.vfat /dev/nvme0n1",
        "mkfs.xfs /dev/nvme0n1p1",
        "mkfs.ext4 /dev/mapper/rootvg",
        "mkfs.ext4 /dev/hda1",
        "mkfs.ext4 /dev/vda",
        # dd writing to host devices
        "dd if=/dev/zero of=/dev/sda",
        "dd if=/dev/zero of=/dev/sda1",
        "dd if=/dev/zero of=/dev/nvme0n1",
        "dd if=/dev/zero of=/dev/nvme0n1p2",
        "dd if=/dev/zero of=/dev/hda",
        "dd if=/dev/zero of=/dev/vda",
        "dd if=/dev/zero of=/dev/mapper/sys-root",
        # Redirections to host devices
        "> /dev/sda",
        ">> /dev/sda1",
        "cat exploit.bin > /dev/nvme0n1",
        "echo 0 > /dev/hda",
        "echo 0 > /dev/vda",
        "echo 0 > /dev/mapper/sys-root",
    ]
    for cmd in prohibited_cmds:
        approved, score, violations = SafetyOfficer.audit(command=cmd)
        assert approved is False, f"Expected hazardous cmd '{cmd}' to be rejected"
        assert score == 0
        assert len(violations) > 0


# ============================================================================
# 2. GitCommitter Root Files Whitelist & Staging
# ============================================================================

def test_git_committer_allowed_root_files():
    """Verify is_path_allowed approves root-level manifest and build files."""
    allowed_roots = [
        "pyproject.toml",
        "setup.py",
        "setup.cfg",
        "requirements.txt",
        "Dockerfile",
        "Makefile",
        "README.md",
        "AGENTS.md",
        "CLAUDE.md",
        "FACTORY_INSTRUCTIONS.md",
        ".cursorrules",
        ".gitignore",
        "factory.config.json",
    ]
    for root_file in allowed_roots:
        assert GitCommitter.is_path_allowed(root_file) is True, f"Expected {root_file} to be allowed"

    # Verify standard prefix paths still work
    assert GitCommitter.is_path_allowed("src/darkos/cli.py") is True
    assert GitCommitter.is_path_allowed("docs/CHANGELOG.md") is True
    assert GitCommitter.is_path_allowed("planning/ROADMAP.md") is True

    # Verify arbitrary unwhitelisted root files are denied
    assert GitCommitter.is_path_allowed("malware.sh") is False
    assert GitCommitter.is_path_allowed("passwords.txt") is False
    assert GitCommitter.is_path_allowed("random_dump.bin") is False


def test_git_committer_stages_root_files(tmp_path):
    """Verify commit_on_pass stages and commits root manifest files."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()

    # Initialize git repo
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(
        ["git", "config", "user.name", "Test Committer"],
        cwd=str(repo_dir),
        check=True,
    )
    subprocess.run(
        ["git", "config", "user.email", "test@factory.ai"],
        cwd=str(repo_dir),
        check=True,
    )

    # Initial commit
    readme = repo_dir / "README.md"
    readme.write_text("# Test Repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-m", "chore: initial"], cwd=str(repo_dir), check=True)

    # Modify root files and add new allowed root manifests
    pyproject = repo_dir / "pyproject.toml"
    pyproject.write_text("[project]\nname = 'test'\nversion = '1.0.0'\n", encoding="utf-8")

    makefile = repo_dir / "Makefile"
    makefile.write_text("all:\n\tpytest\n", encoding="utf-8")

    dockerfile = repo_dir / "Dockerfile"
    dockerfile.write_text("FROM alpine:latest\n", encoding="utf-8")

    readme.write_text("# Test Repo Updated\n", encoding="utf-8")

    # Add an unallowed file to verify it is NOT staged
    unallowed = repo_dir / "ignored.bin"
    unallowed.write_text("secret binary payload", encoding="utf-8")

    test_results = {"exit_code": 0, "duration_seconds": 0.42, "executor": "subprocess"}
    result: CommitResult = GitCommitter.commit_on_pass(
        target_dir=repo_dir,
        milestone="M34",
        phase="resilience-wave1",
        test_results=test_results,
        summary="Testing root files staging whitelist.",
    )

    assert result.success is True
    assert result.commit_sha is not None
    assert "pyproject.toml" in result.files_staged
    assert "Makefile" in result.files_staged
    assert "Dockerfile" in result.files_staged
    assert "README.md" in result.files_staged
    assert "ignored.bin" not in result.files_staged

    # Verify unallowed file remains untracked
    status = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "?? ignored.bin" in status.stdout


# ============================================================================
# 3. Git Index Lock Resilience
# ============================================================================

def test_wait_for_git_lock_immediate(tmp_path):
    """Verify wait_for_git_lock returns True immediately when no lock exists."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    (repo_dir / ".git").mkdir()

    assert GitCommitter.wait_for_git_lock(repo_dir, timeout=0.5) is True


def test_wait_for_git_lock_contention_timeout(tmp_path):
    """Verify wait_for_git_lock returns False when lock file is not released within timeout."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    git_dir = repo_dir / ".git"
    git_dir.mkdir()
    lock_file = git_dir / "index.lock"
    lock_file.write_text("locked", encoding="utf-8")

    start = time.time()
    assert GitCommitter.wait_for_git_lock(repo_dir, timeout=0.3) is False
    elapsed = time.time() - start
    assert elapsed >= 0.25


def test_commit_on_pass_lock_contention_handling(tmp_path):
    """Verify commit_on_pass handles git lock contention gracefully without crashing."""
    repo_dir = tmp_path / "repo"
    repo_dir.mkdir()
    git_dir = repo_dir / ".git"
    git_dir.mkdir()
    lock_file = git_dir / "index.lock"
    lock_file.write_text("locked", encoding="utf-8")

    result = GitCommitter.commit_on_pass(
        target_dir=repo_dir,
        milestone="M34",
        phase="test",
        test_results={"exit_code": 0, "duration_seconds": 0.1},
    )

    assert result.success is False
    assert result.error is not None
    assert "Git lock contention" in result.error


# ============================================================================
# 4. Universal Repository Root Resolution (find_factory_root)
# ============================================================================

def test_find_factory_root_in_current_repo():
    """Verify find_factory_root correctly resolves this repository."""
    root = find_factory_root()
    assert (root / "FACTORY_INSTRUCTIONS.md").is_file()
    assert (root / "planning" / "ROADMAP.md").is_file()
    assert (root / "pyproject.toml").is_file()


def test_find_factory_root_with_env_override(tmp_path, monkeypatch):
    """Verify DARKOS_ROOT environment variable overrides filesystem search."""
    fake_root = tmp_path / "custom_darkos_root"
    fake_root.mkdir()
    monkeypatch.setenv("DARKOS_ROOT", str(fake_root))

    resolved = find_factory_root()
    assert resolved == fake_root


def test_find_factory_root_ascending_from_deep_child(tmp_path):
    """Verify find_factory_root traverses upwards to find repository marker."""
    repo_root = tmp_path / "mock_factory"
    repo_root.mkdir()
    (repo_root / "factory.config.json").write_text("{}", encoding="utf-8")

    deep_dir = repo_root / "src" / "deep" / "nested" / "subpackage"
    deep_dir.mkdir(parents=True)

    resolved = find_factory_root(start_path=deep_dir)
    assert resolved == repo_root


def test_dependent_modules_use_universal_root():
    """Verify dependent control modules resolve correctly using find_factory_root."""
    manifest = CapabilityRegistry.resolve_manifest_path()
    assert manifest.is_file()
    assert manifest.name == "capabilities.json"

    changelog = ChangelogManager.resolve_changelog()
    assert changelog.is_file()
    assert changelog.name == "CHANGELOG.md"

    dockerfile = CVMImageBuilder.resolve_dockerfile()
    assert dockerfile.is_file()
    assert "Dockerfile" in dockerfile.name
