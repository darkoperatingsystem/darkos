"""Unit and Integration Tests for DarkOS Self-Introspection Engine."""

from pathlib import Path

from darkos.cli import main
from darkos.introspect import (
    ComplexityAnalyzer,
    ComplexityBudget,
    EntropyRisk,
    IntrospectionGate,
    IntrospectionReporter,
)


def test_analyze_file(tmp_path: Path):
    test_file = tmp_path / "sample.py"
    test_file.write_text(
        """import os
import sys

class Worker:
    def __init__(self):
        pass

    def do_work(self, items):
        for i in items:
            if i > 0:
                print(i)
"""
    )

    analyzer = ComplexityAnalyzer()
    res = analyzer.analyze_file(test_file)

    assert res is not None
    assert res.name == "sample.py"
    assert res.function_count == 2
    assert res.class_count == 1
    assert res.import_count == 2
    assert res.entropy_risk == EntropyRisk.LOW


def test_behemoth_detection(tmp_path: Path):
    behemoth = tmp_path / "behemoth.py"
    # Create 300 lines of code with nested branches
    lines = ["# Monolithic file"]
    for i in range(260):
        lines.append(f"def func_{i}():\n    if True:\n        pass")
    behemoth.write_text("\n".join(lines))

    budget = ComplexityBudget(max_file_loc=250, max_function_count=15)
    analyzer = ComplexityAnalyzer(budget=budget)
    res = analyzer.analyze_file(behemoth)

    assert res is not None
    assert res.entropy_risk in (EntropyRisk.HIGH, EntropyRisk.CRITICAL)
    assert len(res.violations) >= 2


def test_introspection_reporter_and_adr_draft(tmp_path: Path):
    test_dir = tmp_path / "src"
    test_dir.mkdir()
    # Create file that exceeds max_file_loc
    content = "\n".join([f"def func_{i}(): pass" for i in range(20)])
    (test_dir / "mod.py").write_text(content)

    analyzer = ComplexityAnalyzer(budget=ComplexityBudget(max_function_count=10))
    report = analyzer.analyze_directory(test_dir)

    md = IntrospectionReporter.to_markdown(report)
    assert "DarkOS Self-Introspection & Complexity Forecast Report" in md
    assert "mod.py" in md

    draft_adr = IntrospectionReporter.generate_draft_adr(report.files[0])
    assert "Architecture Decision Record: [ADR-DRAFT]" in draft_adr
    assert "mod.py" in draft_adr


def test_cli_introspect_command(tmp_path: Path, capsys):
    test_dir = tmp_path / "test_pkg"
    test_dir.mkdir()
    (test_dir / "app.py").write_text("def main(): pass\n")
    adr_path = tmp_path / "draft_adr.md"

    ret = main(["introspect", str(test_dir), "--draft-adr", str(adr_path), "--json"])
    assert ret == 0

    assert adr_path.is_file()
    captured = capsys.readouterr()
    assert '"total_files": 1' in captured.out


def test_dual_gate_introspection_protocol(tmp_path: Path):
    test_dir = tmp_path / "pkg"
    test_dir.mkdir()

    # 1. Clean file passes both planning and action gates
    (test_dir / "clean.py").write_text("def run(): return 42\n")
    analyzer = ComplexityAnalyzer()

    rep_planning = analyzer.analyze_directory(test_dir, gate=IntrospectionGate.PLANNING)
    assert rep_planning.gate_passed is True
    assert "PASSED" in rep_planning.gate_message

    rep_action = analyzer.analyze_directory(test_dir, gate=IntrospectionGate.ACTION)
    assert rep_action.gate_passed is True
    assert "PASSED" in rep_action.gate_message

    # CLI verification
    ret_plan = main(["introspect", str(test_dir), "--gate", "planning"])
    assert ret_plan == 0

    ret_act = main(["introspect", str(test_dir), "--gate", "action"])
    assert ret_act == 0

    # 2. Add behemoth file triggering critical risk
    behemoth = test_dir / "behemoth.py"
    behemoth.write_text("\n".join([f"def func_{i}(): pass" for i in range(200)]))

    analyzer_tight = ComplexityAnalyzer(budget=ComplexityBudget(max_function_count=15))
    rep_plan_fail = analyzer_tight.analyze_directory(test_dir, gate=IntrospectionGate.PLANNING)
    assert rep_plan_fail.gate_passed is False

    rep_act_fail = analyzer_tight.analyze_directory(test_dir, gate=IntrospectionGate.ACTION)
    assert rep_act_fail.gate_passed is False

    # CLI blocks on action gate
    ret_act_blocked = main(["introspect", str(test_dir), "--gate", "action", "--max-loc", "50"])
    assert ret_act_blocked == 1


def test_stratified_complexity_budget_resolution():
    budget = ComplexityBudget()
    assert budget.get_loc_budget_for_file("src/darkos/engine.py") == 250
    assert budget.get_loc_budget_for_file("src/darkos/commands/run.py") == 350
    assert budget.get_loc_budget_for_file("src/darkos/models.py") == 350
    assert budget.get_loc_budget_for_file("test/test_core.py") == 400

    assert budget.get_function_budget_for_file("src/darkos/engine.py") == 15
    assert budget.get_function_budget_for_file("test/test_core.py") == 25


def test_stratified_file_analysis(tmp_path: Path):
    test_file = tmp_path / "test_suite.py"
    # Create 280 lines of test functions
    lines = [f"def test_item_{i}():\n    assert {i} >= 0" for i in range(140)]
    test_file.write_text("\n".join(lines))

    analyzer = ComplexityAnalyzer()
    res_test = analyzer.analyze_file(test_file)
    assert res_test is not None
    # 280 LOC is within test budget of 400, and 140 functions is over 25
    assert not any("Exceeds LOC budget" in v for v in res_test.violations)

    domain_file = tmp_path / "domain_engine.py"
    domain_file.write_text("\n".join(lines))
    res_domain = analyzer.analyze_file(domain_file)
    assert res_domain is not None
    # 280 LOC is over domain budget of 250
    assert any("Exceeds LOC budget" in v for v in res_domain.violations)

