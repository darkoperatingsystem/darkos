"""
Unit and Integration Tests for Phase 34.7 Wave 4: Fleet Cleanliness Gates, File Locking & Appliance Toolchain Verifier.
"""

import json
import os
from pathlib import Path
import subprocess
import time
from unittest.mock import patch

import pytest

from darkos.commands.registry import CommandRegistry
from darkos.control.fleet import (
    FleetLock,
    FleetLockError,
    FleetNode,
    FleetSynchronizer,
    FleetTopology,
    FleetTransaction,
    PosetStratum,
)
from darkos.control.image import (
    CVMISOBuilder,
    ISOBuildResult,
    ToolchainMissingError,
)


@pytest.fixture
def temp_git_repo(tmp_path: Path) -> Path:
    """Initializes a real git repository for testing cleanliness gates."""
    repo = tmp_path / "test_repo"
    repo.mkdir(parents=True, exist_ok=True)
    subprocess.run(["git", "init"], cwd=str(repo), capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(repo), capture_output=True, check=True)
    subprocess.run(["git", "config", "user.email", "tester@darkos.local"], cwd=str(repo), capture_output=True, check=True)
    
    # Create initial commit
    dummy = repo / "README.md"
    dummy.write_text("# Test Repo\n", encoding="utf-8")
    subprocess.run(["git", "add", "README.md"], cwd=str(repo), capture_output=True, check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=str(repo), capture_output=True, check=True)
    return repo


def test_check_git_cleanliness_non_git_repo(tmp_path: Path):
    """Non-git directory is treated as clean."""
    non_git = tmp_path / "non_git_dir"
    non_git.mkdir(parents=True, exist_ok=True)
    is_clean, dirty = FleetSynchronizer.check_git_cleanliness(non_git)
    assert is_clean is True
    assert dirty == ""


def test_check_git_cleanliness_clean_repo(temp_git_repo: Path):
    """Clean git repo returns (True, '')."""
    is_clean, dirty = FleetSynchronizer.check_git_cleanliness(temp_git_repo)
    assert is_clean is True
    assert dirty == ""


def test_check_git_cleanliness_dirty_repo(temp_git_repo: Path):
    """Dirty git repo with untracked or modified file returns (False, dirty_files)."""
    dirty_file = temp_git_repo / "untracked.txt"
    dirty_file.write_text("uncommitted work", encoding="utf-8")
    is_clean, dirty = FleetSynchronizer.check_git_cleanliness(temp_git_repo)
    assert is_clean is False
    assert "untracked.txt" in dirty


def test_fleet_sync_skips_dirty_node(tmp_path: Path, temp_git_repo: Path):
    """sync_fleet skips dirty repositories by default when skip_dirty=True."""
    # Make repo dirty
    dirty_file = temp_git_repo / "dirty_code.py"
    dirty_file.write_text("x = 1", encoding="utf-8")

    source_dir = tmp_path / "factory_instructions"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")

    node = FleetNode(
        name=temp_git_repo.name,
        path=temp_git_repo,
        stratum_tier=PosetStratum.AGENT_SWARMS,
        has_git=True,
    )

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[node],
        source_factory_dir=source_dir,
        skip_dirty=True,
        require_clean=False,
    )

    assert report["nodes_synced"] == 0
    assert len(report["skipped_dirty"]) == 1
    assert report["skipped_dirty"][0]["name"] == temp_git_repo.name
    assert not (temp_git_repo / "scripts" / "verify_factory_compliance.sh").exists()


def test_fleet_sync_force_dirty(tmp_path: Path, temp_git_repo: Path):
    """sync_fleet mutates dirty repository if skip_dirty=False."""
    dirty_file = temp_git_repo / "dirty_code.py"
    dirty_file.write_text("x = 1", encoding="utf-8")

    source_dir = tmp_path / "factory_instructions"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")

    node = FleetNode(
        name=temp_git_repo.name,
        path=temp_git_repo,
        stratum_tier=PosetStratum.AGENT_SWARMS,
        has_git=True,
    )

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[node],
        source_factory_dir=source_dir,
        skip_dirty=False,
        require_clean=False,
    )

    assert report["nodes_synced"] == 1
    assert len(report["skipped_dirty"]) == 0
    assert (temp_git_repo / "scripts" / "verify_factory_compliance.sh").is_file()


def test_fleet_sync_require_clean_aborts(tmp_path: Path, temp_git_repo: Path):
    """sync_fleet records error when require_clean=True and repo is dirty."""
    dirty_file = temp_git_repo / "dirty_code.py"
    dirty_file.write_text("x = 1", encoding="utf-8")

    source_dir = tmp_path / "factory_instructions"
    source_dir.mkdir(parents=True, exist_ok=True)

    node = FleetNode(
        name=temp_git_repo.name,
        path=temp_git_repo,
        stratum_tier=PosetStratum.AGENT_SWARMS,
        has_git=True,
    )

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[node],
        source_factory_dir=source_dir,
        skip_dirty=False,
        require_clean=True,
    )

    assert report["nodes_synced"] == 0
    assert len(report["errors"]) == 1
    assert "Git cleanliness violation" in report["errors"][0]



def test_fleet_lock_acquire_and_release(tmp_path: Path):
    """FleetLock acquires file, writes holder PID, and cleanly unlocks."""
    repo = tmp_path / "lock_test_repo"
    repo.mkdir(parents=True, exist_ok=True)

    lock = FleetLock(repo, timeout=2.0)
    assert not lock.is_locked

    with lock:
        assert lock.is_locked
        assert lock.lock_path.is_file()
        data = json.loads(lock.lock_path.read_text(encoding="utf-8"))
        assert data["pid"] == os.getpid()
        assert data["holder"] == "darkos-fleet-sync"

    assert not lock.is_locked
    assert not lock.lock_path.is_file()


def test_fleet_lock_contention(tmp_path: Path):
    """Concurrent FleetLock on same directory raises FleetLockError after timeout."""
    repo = tmp_path / "contentious_repo"
    repo.mkdir(parents=True, exist_ok=True)

    lock1 = FleetLock(repo, timeout=2.0)
    lock2 = FleetLock(repo, timeout=0.3)

    lock1.acquire()
    try:
        with pytest.raises(FleetLockError) as exc_info:
            lock2.acquire()
        assert "Timed out" in str(exc_info.value)
        assert exc_info.value.holder_pid == os.getpid()
    finally:
        lock1.release()


def test_fleet_lock_stale_detection(tmp_path: Path):
    """FleetLock breaks and replaces stale lock files older than stale_seconds."""
    repo = tmp_path / "stale_repo"
    repo.mkdir(parents=True, exist_ok=True)
    lock_file = repo / ".fleet.lock"
    lock_file.write_text(json.dumps({"pid": 99999, "timestamp": time.time() - 500}), encoding="utf-8")
    
    # Set old mtime
    past_time = time.time() - 400
    os.utime(lock_file, (past_time, past_time))

    lock = FleetLock(repo, timeout=1.0, stale_seconds=100.0)
    assert lock.acquire() is True
    try:
        assert lock.is_locked
        data = json.loads(lock.lock_path.read_text(encoding="utf-8"))
        assert data["pid"] == os.getpid()
    finally:
        lock.release()


def test_fleet_transaction_rollback(tmp_path: Path):
    """FleetTransaction restores modified files and unlinks newly created files."""
    ws = tmp_path / "tx_ws"
    ws.mkdir(parents=True, exist_ok=True)
    existing_file = ws / "existing.txt"
    existing_file.write_text("original content", encoding="utf-8")

    tx = FleetTransaction(ws)
    new_file = ws / "new.txt"

    # Record mutations
    tx.record_mutation(existing_file)
    tx.record_mutation(new_file)

    # Perform mutations
    existing_file.write_text("corrupted content", encoding="utf-8")
    new_file.write_text("new content", encoding="utf-8")

    # Rollback
    restored = tx.rollback()
    assert restored == 2
    assert existing_file.read_text(encoding="utf-8") == "original content"
    assert not new_file.exists()


def test_fleet_sync_atomic_rollback_on_failure(tmp_path: Path):
    """sync_fleet automatically rolls back changes if an exception occurs midway."""
    target_repo = tmp_path / "rollback_repo"
    target_repo.mkdir(parents=True, exist_ok=True)
    (target_repo / "scripts").mkdir(parents=True, exist_ok=True)
    existing_script = target_repo / "scripts" / "verify_factory_compliance.sh"
    existing_script.write_text("#!/bin/bash\n# original script\n", encoding="utf-8")

    source_dir = tmp_path / "factory_instructions"
    source_dir.mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (source_dir / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\n# new script\n", encoding="utf-8")

    node = FleetNode(
        name=target_repo.name,
        path=target_repo,
        stratum_tier=PosetStratum.AGENT_SWARMS,
    )

    # Mock inject_anchor to raise an unhandled error midway through sync
    with patch.object(FleetSynchronizer, "inject_anchor", side_effect=RuntimeError("Disk write simulated crash")):
        report = FleetSynchronizer.sync_fleet(
            fleet_nodes=[node],
            source_factory_dir=source_dir,
            inject_synergy_anchors=True,
            skip_dirty=False,
        )

    assert report["nodes_synced"] == 0
    assert len(report["rolled_back_nodes"]) == 1
    assert report["rolled_back_nodes"][0]["name"] == target_repo.name
    # File should have been rolled back to original content
    assert existing_script.read_text(encoding="utf-8") == "#!/bin/bash\n# original script\n"


def test_cli_fleet_sync_cleanliness_options():
    """FleetCommand register_parser parses cleanliness gate and lock flags."""
    reg = CommandRegistry()
    fleet_cmd = reg.get("fleet")
    assert fleet_cmd is not None

    import argparse
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers()
    fleet_cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    parsed = parser.parse_args(["fleet", "sync", "--skip-dirty", "--require-clean", "--no-lock", "--lock-timeout", "10.0"])
    assert parsed.skip_dirty is True
    assert parsed.require_clean is True
    assert parsed.use_locks is False
    assert parsed.lock_timeout == 10.0


