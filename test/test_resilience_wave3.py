"""
Multi-Tier Verification Suite for DarkOS Resilience Wave 3:
Transactional Code Synthesizer, Workspace Snapshot Buffers, and Multi-Iteration Baselines.
"""

from pathlib import Path
import subprocess
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from darkos.control import (
    BaseExecutor,
    CodeSynthesizer,
    FactoryRuntime,
    FactoryState,
    GenericLLMClient,
    SnapshotEntry,
    SynthesisResult,
    SynthesisTransaction,
    line_lead_node,
)


def test_synthesis_transaction_snapshot_and_rollback_existing_file(tmp_path: Path):
    """Verifies pre-mutation snapshots restore existing modified files to original state."""
    target_file = tmp_path / "core.py"
    target_file.write_text("def run(): return 'original'\n", encoding="utf-8")

    tx = SynthesisTransaction(tmp_path)
    tx.snapshot_file("core.py")

    target_file.write_text("def run(): return 'broken hypothesis'\n", encoding="utf-8")
    assert "broken hypothesis" in target_file.read_text(encoding="utf-8")

    result = tx.rollback()
    assert result["rolled_back"] is True
    assert result["restored_count"] == 1
    assert target_file.read_text(encoding="utf-8") == "def run(): return 'original'\n"


def test_synthesis_transaction_snapshot_and_rollback_new_file(tmp_path: Path):
    """Verifies rollback unlinks files newly created during synthesis."""
    new_file = tmp_path / "helpers" / "new_tool.py"
    assert not new_file.exists()

    tx = SynthesisTransaction(tmp_path)
    tx.snapshot_file("helpers/new_tool.py")

    new_file.parent.mkdir(parents=True, exist_ok=True)
    new_file.write_text("NEW_TOOL = True\n", encoding="utf-8")
    assert new_file.exists()

    result = tx.rollback()
    assert result["rolled_back"] is True
    assert not new_file.exists()
    assert any("deleted" in f for f in result["restored_files"])


def test_synthesis_transaction_binary_file_restoration(tmp_path: Path):
    """Verifies binary non-UTF-8 files are snapshotted and restored without corruption."""
    bin_file = tmp_path / "asset.bin"
    original_bytes = b"\x00\xff\xfe\x01\x02\x03\x80\x90\xaa"
    bin_file.write_bytes(original_bytes)

    tx = SynthesisTransaction(tmp_path)
    tx.snapshot_file("asset.bin")

    bin_file.write_bytes(b"\x00" * 20)
    assert bin_file.read_bytes() != original_bytes

    tx.rollback()
    assert bin_file.read_bytes() == original_bytes


def test_synthesis_transaction_commit_discards_snapshots(tmp_path: Path):
    """Verifies committing a transaction seals changes and prevents subsequent rollback."""
    file1 = tmp_path / "pkg.py"
    file1.write_text("v = 1\n", encoding="utf-8")

    tx = SynthesisTransaction(tmp_path)
    tx.snapshot_file("pkg.py")
    file1.write_text("v = 2\n", encoding="utf-8")

    tx.commit()
    assert tx.committed is True
    assert len(tx.snapshots) == 0

    with pytest.raises(RuntimeError) as exc_info:
        tx.rollback()
    assert "Cannot roll back a committed synthesis transaction" in str(exc_info.value)
    assert file1.read_text(encoding="utf-8") == "v = 2\n"


def test_synthesis_transaction_context_manager_auto_rollback(tmp_path: Path):
    """Verifies context manager unhandled exception triggers automatic rollback."""
    target_file = tmp_path / "module.py"
    target_file.write_text("BASELINE = True\n", encoding="utf-8")

    with pytest.raises(ValueError):
        with SynthesisTransaction(tmp_path) as tx:
            tx.snapshot_file("module.py")
            target_file.write_text("CORRUPTED = True\n", encoding="utf-8")
            raise ValueError("Unexpected synthesis failure")

    assert target_file.read_text(encoding="utf-8") == "BASELINE = True\n"


def test_synthesis_transaction_git_stash_snapshot(tmp_path: Path):
    """Verifies git repository creates an ephemeral git stash SHA snapshot if git is initialized."""
    subprocess.run(["git", "init"], cwd=str(tmp_path), capture_output=True, check=True)
    subprocess.run(["git", "config", "user.name", "Tester"], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "config", "user.email", "tester@factory.ai"], cwd=str(tmp_path), check=True)

    test_file = tmp_path / "test.txt"
    test_file.write_text("v1\n", encoding="utf-8")
    subprocess.run(["git", "add", "test.txt"], cwd=str(tmp_path), check=True)
    subprocess.run(["git", "commit", "-m", "Initial commit"], cwd=str(tmp_path), check=True)

    test_file.write_text("v2 uncommitted\n", encoding="utf-8")

    tx = SynthesisTransaction(tmp_path)
    assert tx.git_stash_sha is not None
    assert len(tx.git_stash_sha) == 40


def test_code_synthesizer_multi_iteration_baseline_preservation(tmp_path: Path):
    """Verifies multiple consecutive synthesis iterations preserve the initial baseline on rollback."""
    core_file = tmp_path / "compute.py"
    core_file.write_text("def calculate(): return 10\n", encoding="utf-8")

    mock_llm = MagicMock(spec=GenericLLMClient)

    mock_llm.complete.return_value = {
        "thought": "Hypothesis 1",
        "files": [{"path": "compute.py", "content": "def calculate(): return 20\n"}],
        "test_command": "pytest",
    }
    res1 = CodeSynthesizer.synthesize_and_apply(
        target_dir=tmp_path,
        instruction="Fix calculation",
        test_results={"exit_code": 1, "passed": False},
        llm_client=mock_llm,
    )
    assert res1.success is True
    assert core_file.read_text(encoding="utf-8") == "def calculate(): return 20\n"

    mock_llm.complete.return_value = {
        "thought": "Hypothesis 2",
        "files": [
            {"path": "compute.py", "content": "def calculate(): return 30\n"},
            {"path": "helper.py", "content": "HELPER = True\n"},
        ],
        "test_command": "pytest",
    }
    res2 = CodeSynthesizer.synthesize_and_apply(
        target_dir=tmp_path,
        instruction="Fix calculation again",
        test_results={"exit_code": 1, "passed": False},
        llm_client=mock_llm,
    )
    assert res2.success is True
    assert core_file.read_text(encoding="utf-8") == "def calculate(): return 30\n"
    assert (tmp_path / "helper.py").exists()

    rollback_info = CodeSynthesizer.rollback_active(tmp_path)
    assert rollback_info is not None
    assert rollback_info["rolled_back"] is True
    assert core_file.read_text(encoding="utf-8") == "def calculate(): return 10\n"
    assert not (tmp_path / "helper.py").exists()


def test_line_lead_node_rollback_on_anti_spinning(tmp_path: Path):
    """Verifies line_lead_node triggers rollback when anti-spinning max_iterations is exceeded."""
    target_file = tmp_path / "lib.py"
    target_file.write_text("ORIGINAL_LIB = True\n", encoding="utf-8")

    tx = CodeSynthesizer.begin_transaction(tmp_path)
    tx.snapshot_file("lib.py")
    target_file.write_text("CORRUPTED_LIB = True\n", encoding="utf-8")

    state: FactoryState = {
        "iteration_count": 5,
        "max_iterations": 5,
        "target_dir": str(tmp_path),
        "status": "running",
        "command_to_run": "pytest",
        "code_diff": "",
        "security_verdict": "pending",
        "history": [],
        "errors": [],
        "test_results": {"passed": False},
    }

    result = line_lead_node(state)
    assert result["status"] == "halted"
    assert result["rolled_back"] is True
    assert "Anti-spinning triggered" in result["errors"][0]
    assert target_file.read_text(encoding="utf-8") == "ORIGINAL_LIB = True\n"


def test_line_lead_node_rollback_on_security_violation(tmp_path: Path):
    """Verifies line_lead_node triggers rollback when code patch is rejected by SafetyOfficer."""
    target_file = tmp_path / "safe.py"
    target_file.write_text("SAFE = True\n", encoding="utf-8")

    tx = CodeSynthesizer.begin_transaction(tmp_path)
    tx.snapshot_file("safe.py")

    mock_llm = MagicMock(spec=GenericLLMClient)
    mock_llm.complete.return_value = {
        "thought": "Prohibited attack",
        "files": [{"path": "safe.py", "content": "import os\nos.system('rm -rf /')\n"}],
        "test_command": "pytest",
    }

    state: FactoryState = {
        "iteration_count": 1,
        "max_iterations": 5,
        "target_dir": str(tmp_path),
        "status": "running",
        "test_results": {"passed": False, "stderr": "test failure"},
    }

    result = line_lead_node(state, llm_client=mock_llm)
    assert result["status"] == "halted"
    assert result["rolled_back"] is True
    assert target_file.read_text(encoding="utf-8") == "SAFE = True\n"


def test_factory_runtime_rollback_on_failed_verification(tmp_path: Path):
    """Verifies FactoryRuntime automatically rolls back uncommitted synthesis on session failure."""
    target_file = tmp_path / "service.py"
    target_file.write_text("def service(): return 'baseline'\n", encoding="utf-8")

    tx = CodeSynthesizer.begin_transaction(tmp_path)
    tx.snapshot_file("service.py")
    target_file.write_text("def service(): return 'failed_fix'\n", encoding="utf-8")

    mock_exec = MagicMock(spec=BaseExecutor)
    mock_exec.run_command.return_value = {
        "command": "pytest",
        "exit_code": 1,
        "stdout": "",
        "stderr": "AssertionError",
        "duration_seconds": 0.1,
        "passed": False,
        "timed_out": False,
        "executor": "mock",
    }

    runtime = FactoryRuntime(
        target_dir=tmp_path,
        max_iterations=1,
        executor=mock_exec,
        fallback_on_error=False,
    )

    final_state = runtime.run_sync(instruction="Fix service")
    assert final_state.get("rolled_back") is True
    assert target_file.read_text(encoding="utf-8") == "def service(): return 'baseline'\n"
