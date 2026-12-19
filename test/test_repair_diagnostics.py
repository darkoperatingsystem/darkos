"""Unit tests for AST Deficit Diagnoser & Repair Prompt Synthesizer (Phase 63.1)."""

from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import pytest

from darkos.commands.repair import RepairCommand
from darkos.repair import (
    ASTDeficitDiagnoser,
    DeficitType,
    RepairDeficit,
    RepairPlan,
    RepairPromptPayload,
    RepairPromptSynthesizer,
)


@pytest.fixture
def mock_repair_repo(tmp_path: Path):
    """Sets up a mock workspace with clean, syntax-broken, and unannotated Python files."""
    repo = tmp_path / "broken_repo"
    repo.mkdir()

    # 1. Syntax broken file
    (repo / "syntax_broken.py").write_text("def broken_func(\n    print('missing closing paren')\n")

    # 2. Deficit file (missing types & eval)
    (repo / "semantic_deficit.py").write_text(
        "def compute(a, b):\n"
        "    return eval('a + b')\n"
    )

    # 3. Clean file
    (repo / "clean.py").write_text(
        "def add(x: int, y: int) -> int:\n"
        "    return x + y\n"
    )

    return repo


def test_models_serialization():
    """Verifies dataclass serialization and deserialization across repair models."""
    deficit = RepairDeficit(
        deficit_id="syn-test-10",
        file_path="src/main.py",
        line_number=10,
        col_offset=4,
        deficit_type=DeficitType.SYNTAX_ERROR,
        message="invalid syntax",
        snippet=" > 10 | def foo(:",
    )
    d = deficit.to_dict()
    assert d["deficit_type"] == "SYNTAX_ERROR"
    assert d["line_number"] == 10

    restored = RepairDeficit.from_dict(d)
    assert restored.deficit_id == deficit.deficit_id
    assert restored.deficit_type == DeficitType.SYNTAX_ERROR

    payload = RepairPromptPayload(
        repo_name="my_repo",
        target_file="src/main.py",
        deficits=[deficit],
        system_prompt="fix it",
        user_prompt="please fix",
        file_content="def foo(:",
    )
    p_dict = payload.to_dict()
    assert len(p_dict["deficits"]) == 1

    restored_p = RepairPromptPayload.from_dict(p_dict)
    assert restored_p.repo_name == "my_repo"
    assert len(restored_p.deficits) == 1

    plan = RepairPlan(
        repo_name="my_repo",
        repo_path="/path/to/repo",
        total_deficits=1,
        deficits_by_type={"SYNTAX_ERROR": 1},
        deficits=[deficit],
        payloads=[payload],
    )
    plan_dict = plan.to_dict()
    assert plan_dict["total_deficits"] == 1
    assert "Cognitive Repair Plan" in plan.human_summary()


def test_diagnose_syntax_error(mock_repair_repo):
    """Verifies that syntax errors are correctly localized with line and column coordinates."""
    diagnoser = ASTDeficitDiagnoser(mock_repair_repo)
    broken_file = mock_repair_repo / "syntax_broken.py"

    deficits = diagnoser.diagnose_file(broken_file)
    assert len(deficits) == 1
    d = deficits[0]
    assert d.deficit_type == DeficitType.SYNTAX_ERROR
    assert d.line_number >= 1
    assert "syntax" in d.message.lower() or "was never closed" in d.message.lower() or "invalid syntax" in d.message.lower()
    assert " > " in d.snippet


def test_diagnose_semantic_deficits(mock_repair_repo):
    """Verifies detection of unannotated functions and insecure dynamic calls."""
    diagnoser = ASTDeficitDiagnoser(mock_repair_repo)
    deficit_file = mock_repair_repo / "semantic_deficit.py"

    deficits = diagnoser.diagnose_file(deficit_file)
    assert len(deficits) >= 2

    types = {d.deficit_type for d in deficits}
    assert DeficitType.TYPE_DEFICIT in types
    assert DeficitType.SECURITY_HYGIENE in types


def test_diagnose_clean_file(mock_repair_repo):
    """Verifies that clean, fully typed code yields zero deficits."""
    diagnoser = ASTDeficitDiagnoser(mock_repair_repo)
    clean_file = mock_repair_repo / "clean.py"

    deficits = diagnoser.diagnose_file(clean_file)
    assert len(deficits) == 0


def test_prompt_synthesizer_plan(mock_repair_repo):
    """Verifies end-to-end prompt synthesis and plan generation across repository files."""
    synthesizer = RepairPromptSynthesizer(mock_repair_repo)
    plan = synthesizer.synthesize_plan()

    assert plan.repo_name == "broken_repo"
    assert plan.total_deficits >= 3
    assert len(plan.payloads) == 2  # syntax_broken.py and semantic_deficit.py

    for p in plan.payloads:
        assert p.system_prompt != ""
        assert p.user_prompt != ""
        assert p.file_content != ""
        assert "Target File" in p.user_prompt
        assert len(p.deficits) > 0


def test_cli_repair_plan_dispatch(mock_repair_repo, monkeypatch, tmp_path: Path):
    """Verifies CLI dispatch for 'darkos repair plan' with JSON and file output."""
    cmd = RepairCommand()
    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="subcommand")
    cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

    # 1. JSON output
    args = parser.parse_args(["repair", "plan", str(mock_repair_repo), "--json"])
    captured = io.StringIO()
    monkeypatch.setattr(sys, "stdout", captured)
    rc = cmd.execute(args)
    assert rc == 0
    res = json.loads(captured.getvalue())
    assert res["repo_name"] == "broken_repo"
    assert res["total_deficits"] >= 3

    # 2. Output to file
    out_file = tmp_path / "plan.json"
    args_file = parser.parse_args(["repair", "plan", str(mock_repair_repo), "--output", str(out_file)])
    rc_file = cmd.execute(args_file)
    assert rc_file == 0
    assert out_file.exists()
    plan_data = json.loads(out_file.read_text())
    assert plan_data["total_deficits"] >= 3
