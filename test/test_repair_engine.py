"""Unit and integration tests for Cognitive Code Repair Engine & Sandboxing (Phase 63.2)."""

from __future__ import annotations

import ast
import io
import json
from pathlib import Path
import sys
import pytest

from darkos.commands.repair import RepairCommand
from darkos.repair import (
    COWSandbox,
    CognitiveRepairEngine,
    DeficitType,
    MockRepairDriver,
    RepairDeficit,
    RepairPromptPayload,
    extract_code_block,
)


@pytest.fixture
def broken_workspace(tmp_path: Path):
    """Sets up a mock workspace with a broken python file and an unannotated function."""
    repo = tmp_path / "target_repo"
    repo.mkdir()

    # Broken syntax: unclosed parenthesis
    (repo / "broken.py").write_text("def broken_func(\n    print('hello')\n")

    # Unannotated function
    (repo / "calc.py").write_text("def compute(a, b):\n    return eval('a + b')\n")

    return repo


def test_cow_sandbox_isolation(broken_workspace):
    """Verifies that mutations in COW sandbox do not leak to the host repository (Inv-Repair-Sandbox-63)."""
    orig_content = (broken_workspace / "broken.py").read_text()
    sandbox = COWSandbox(broken_workspace)
    s_dir = sandbox.create()

    assert s_dir.exists()
    assert (s_dir / "broken.py").exists()

    # Mutate file in sandbox
    (s_dir / "broken.py").write_text("# mutated in sandbox")

    # Verify original workspace remains byte-identical
    assert (broken_workspace / "broken.py").read_text() == orig_content

    # Sync back
    sandbox.sync_back(files=["broken.py"])
    assert (broken_workspace / "broken.py").read_text() == "# mutated in sandbox"

    # Cleanup
    sandbox.cleanup()
    assert not s_dir.exists()


def test_extract_code_block():
    """Verifies markdown code block extraction."""
    fenced = "Here is the fix:\n```python\ndef foo(): pass\n```\nDone."
    assert extract_code_block(fenced) == "def foo(): pass"

    plain = "def bar(): pass"
    assert extract_code_block(plain) == "def bar(): pass"


def test_mock_repair_driver():
    """Verifies rule-based syntax and type deficit repair in MockRepairDriver."""
    driver = MockRepairDriver()
    payload = RepairPromptPayload(
        repo_name="test_repo",
        target_file="broken.py",
        deficits=[
            RepairDeficit(
                deficit_id="syn-1",
                file_path="broken.py",
                line_number=1,
                col_offset=0,
                deficit_type=DeficitType.SYNTAX_ERROR,
                message="syntax error",
            )
        ],
        file_content="def broken_func(\n    print('hello')\n",
    )
    repaired = driver.generate_repair(payload)
    assert "def broken_func():" in repaired
    # Verify AST can parse repaired code
    tree = ast.parse(repaired)
    assert tree is not None


def test_repair_engine_dry_run(broken_workspace):
    """Verifies dry-run simulation mode leaves repository files untouched."""
    orig_broken = (broken_workspace / "broken.py").read_text()
    engine = CognitiveRepairEngine(broken_workspace, driver=MockRepairDriver())

    summary = engine.repair_repository(apply=True, dry_run=True)

    assert summary.dry_run is True
    assert summary.total_files_evaluated >= 1
    assert summary.files_repaired >= 1
    assert (broken_workspace / "broken.py").read_text() == orig_broken
    assert "SIMULATION / DRY RUN" in summary.human_summary()


def test_repair_engine_apply_convergence(broken_workspace):
    """Verifies that applying repairs fixes syntax errors and updates files on host."""
    engine = CognitiveRepairEngine(broken_workspace, driver=MockRepairDriver())

    summary = engine.repair_repository(apply=True, dry_run=False)

    assert summary.dry_run is False
    assert summary.files_repaired >= 1
    assert summary.files_failed == 0

    # Verify that broken.py now compiles with ast.parse
    repaired_code = (broken_workspace / "broken.py").read_text()
    assert ast.parse(repaired_code) is not None

    rec = next(r for r in summary.records if r.file_path == "broken.py")
    assert rec.status == "CONVERGED"
    assert rec.patch_diff != ""


def test_repair_engine_retry_exhaustion(tmp_path: Path):
    """Verifies loop halts after 3 retries on non-convergent mutations (Inv-Repair-Convergence-63)."""
    repo = tmp_path / "unfixable_repo"
    repo.mkdir()
    (repo / "unfixable.py").write_text("def never_fixed(: pass\n")

    # Driver that always returns invalid syntax
    class FailingDriver(MockRepairDriver):
        def generate_repair(self, payload):
            return "def still_broken(:\n"

    engine = CognitiveRepairEngine(repo, driver=FailingDriver(), max_retries=3)
    summary = engine.repair_repository(apply=True, dry_run=False)

    assert summary.files_failed == 1
    rec = summary.records[0]
    assert rec.status == "FAILED"
    assert rec.attempts == 3
    assert "AST parse failed" in rec.error_message or "Exhausted" in rec.error_message


def test_cli_repair_run_dispatch(broken_workspace, monkeypatch):
    """Verifies CLI dispatch for 'darkos repair run'."""
    cmd = RepairCommand()
    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

    # Test run dry-run
    args = parser.parse_args(["repair", "run", str(broken_workspace), "--dry-run", "--json"])
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured)
    rc = cmd.execute(args)
    assert rc == 0
    res = json.loads(captured.getvalue())
    assert res["dry_run"] is True
    assert res["files_repaired"] >= 1
