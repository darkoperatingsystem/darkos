"""Unit and integration tests for RepairVerifier and verification gates (Standard 50 / Standard 31)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from darkos.commands.repair import RepairCommand
from darkos.repair import (
    GateResult,
    GateStatus,
    RepairVerifier,
    VerificationGateReport,
)


def test_clean_workspace_passes(tmp_path: Path) -> None:
    """Verifies that clean code passes all gates with PASS verdict."""
    clean_file = tmp_path / "module.py"
    clean_file.write_text(
        "def compute_total(x: int, y: int) -> int:\n"
        "    return x + y\n",
        encoding="utf-8",
    )
    verifier = RepairVerifier(tmp_path)
    report = verifier.verify(run_tests=False)

    assert report.verdict == "PASS"
    assert report.gates["ast_syntax"].status == GateStatus.PASSED
    assert report.gates["security_hygiene"].status == GateStatus.PASSED
    assert report.gates["type_consistency"].status == GateStatus.PASSED
    assert report.gates["test_suite"].status == GateStatus.SKIPPED


def test_syntax_error_fails_gate(tmp_path: Path) -> None:
    """Verifies that syntax compilation errors fail the AST gate and overall verdict."""
    broken_file = tmp_path / "broken.py"
    broken_file.write_text("def broken_syntax(:\n    pass\n", encoding="utf-8")

    verifier = RepairVerifier(tmp_path)
    report = verifier.verify(run_tests=False)

    assert report.verdict == "FAIL"
    assert report.gates["ast_syntax"].status == GateStatus.FAILED
    assert len(report.gates["ast_syntax"].issues) > 0


def test_security_hygiene_violations(tmp_path: Path) -> None:
    """Verifies detection of prohibited dynamic execution and shell injection."""
    insecure_file = tmp_path / "vuln.py"
    insecure_file.write_text(
        "import subprocess\n"
        "def run_command(cmd: str) -> None:\n"
        "    eval(cmd)\n"
        "    exec(cmd)\n"
        "    subprocess.run(cmd, shell=True)\n",
        encoding="utf-8",
    )

    verifier = RepairVerifier(tmp_path)
    report = verifier.verify(run_tests=False)

    assert report.verdict == "FAIL"
    sec_gate = report.gates["security_hygiene"]
    assert sec_gate.status == GateStatus.FAILED
    assert len(sec_gate.issues) >= 3
    assert any("eval" in issue for issue in sec_gate.issues)
    assert any("exec" in issue for issue in sec_gate.issues)
    assert any("shell=True" in issue for issue in sec_gate.issues)


def test_type_consistency_standard_vs_strict(tmp_path: Path) -> None:
    """Verifies warning in standard mode vs failure in strict mode for unannotated functions."""
    untyped_file = tmp_path / "untyped.py"
    untyped_file.write_text(
        "def untyped_func(x, y):\n"
        "    return x + y\n",
        encoding="utf-8",
    )

    # Standard mode: WARNING does not fail overall verdict
    verifier = RepairVerifier(tmp_path, strict=False)
    report = verifier.verify(run_tests=False)
    assert report.verdict == "PASS"
    assert report.gates["type_consistency"].status == GateStatus.WARNING
    assert len(report.gates["type_consistency"].issues) > 0

    # Strict mode: WARNING elevates to FAIL
    verifier_strict = RepairVerifier(tmp_path, strict=True)
    report_strict = verifier_strict.verify(run_tests=False)
    assert report_strict.verdict == "FAIL"
    assert report_strict.gates["type_consistency"].status == GateStatus.FAILED


def test_single_file_verification(tmp_path: Path) -> None:
    """Verifies target path being a single file rather than a directory."""
    single_file = tmp_path / "solo.py"
    single_file.write_text(
        "def solo(msg: str) -> str:\n"
        "    return msg.strip()\n",
        encoding="utf-8",
    )
    verifier = RepairVerifier(single_file)
    report = verifier.verify(run_tests=False)
    assert report.verdict == "PASS"
    assert report.gates["ast_syntax"].status == GateStatus.PASSED


def test_test_suite_execution_gate(tmp_path: Path) -> None:
    """Verifies test runner execution with passing and failing test cases."""
    # Subtest 1: passing test
    code = tmp_path / "app.py"
    code.write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")
    test_file = tmp_path / "test_app.py"
    test_file.write_text("from app import add\ndef test_add() -> None:\n    assert add(1, 2) == 3\n", encoding="utf-8")

    verifier = RepairVerifier(tmp_path)
    report = verifier.verify(run_tests=True)
    assert report.gates["test_suite"].status == GateStatus.PASSED

    # Subtest 2: failing test
    test_file.write_text("from app import add\ndef test_add() -> None:\n    assert add(1, 2) == 999\n", encoding="utf-8")
    report_fail = verifier.verify(run_tests=True)
    assert report_fail.gates["test_suite"].status == GateStatus.FAILED
    assert report_fail.verdict == "FAIL"


def test_report_serialization_and_summary(tmp_path: Path) -> None:
    """Verifies dictionary conversion and human-readable summary output."""
    res = GateResult(gate_name="ast_syntax", status=GateStatus.PASSED, message="All good")
    report = VerificationGateReport(
        target_path=str(tmp_path),
        verdict="PASS",
        gates={"ast_syntax": res},
    )
    data = report.to_dict()
    assert data["verdict"] == "PASS"
    assert data["gates"]["ast_syntax"]["status"] == "PASSED"

    summary = report.human_summary()
    assert "🛡️ Adversarial Verification Report: ✅ PASS" in summary
    assert "ast_syntax: PASSED" in summary


def test_cli_repair_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """Verifies CLI dispatch for 'darkos repair verify'."""
    src = tmp_path / "main.py"
    src.write_text("def run() -> None:\n    pass\n", encoding="utf-8")

    cmd = RepairCommand()

    # Pass case
    args_pass = argparse.Namespace(
        repair_action="verify",
        target=tmp_path,
        strict=False,
        run_tests=False,
        json=True,
    )
    rc = cmd.execute(args_pass)
    assert rc == 0
    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert payload["verdict"] == "PASS"

    # Strict fail case with unannotated function
    unannotated = tmp_path / "bad.py"
    unannotated.write_text("def unannotated():\n    pass\n", encoding="utf-8")
    args_strict = argparse.Namespace(
        repair_action="verify",
        target=tmp_path,
        strict=True,
        run_tests=False,
        json=False,
    )
    rc_strict = cmd.execute(args_strict)
    assert rc_strict == 1
    captured_strict = capsys.readouterr()
    assert "Adversarial Verification Report: ❌ FAIL" in captured_strict.out
