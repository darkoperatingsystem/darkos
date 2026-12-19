"""
Tests for DarkOS Enterprise Security & OWASP Top 10 Penetration Auditor.
Verifies probes A01-A10, CLI commands, and Standard 31 complexity compliance.
"""

import argparse
import json
from pathlib import Path
import pytest

from darkos.commands.security_cmd import SecurityCommand
from darkos.control.security_audit import EnterpriseSecurityAuditor, OWASPCheckResult


@pytest.fixture
def auditor() -> EnterpriseSecurityAuditor:
    return EnterpriseSecurityAuditor()


def test_owasp_probes_individually(auditor: EnterpriseSecurityAuditor) -> None:
    """Verifies each OWASP Top 10 probe produces a passing result."""
    probes = [
        auditor.probe_access_control,
        auditor.probe_crypto_failures,
        auditor.probe_injection,
        auditor.probe_insecure_design,
        auditor.probe_misconfiguration,
        auditor.probe_vulnerable_components,
        auditor.probe_auth_failures,
        auditor.probe_integrity_failures,
        auditor.probe_logging_failures,
        auditor.probe_ssrf,
    ]
    assert len(probes) == 10
    for probe in probes:
        res: OWASPCheckResult = probe()
        assert res.passed is True
        assert res.status == "PASSED"
        assert res.cvss_score == 0.0
        assert len(res.evidence) > 0
        assert len(res.remediation) > 0


def test_full_security_audit(auditor: EnterpriseSecurityAuditor) -> None:
    """Verifies run_full_audit aggregates all 10 probes."""
    results = auditor.run_full_audit()
    assert len(results) == 10
    categories = {r.category for r in results}
    assert len(categories) == 10
    for i in range(1, 11):
        cat_id = f"A{i:02d}:2021"
        assert cat_id in categories


def test_markdown_report_generation(auditor: EnterpriseSecurityAuditor, tmp_path: Path) -> None:
    """Verifies formal Markdown report generation."""
    results = auditor.run_full_audit()
    out_file = tmp_path / "security_report.md"
    content = auditor.generate_markdown_report(results, output_path=out_file)

    assert "DarkOS v2.0.0 Enterprise Security & OWASP Top 10 Audit Report" in content
    assert "A01:2021" in content
    assert "A10:2021" in content
    assert "PASSED" in content
    assert out_file.is_file()
    assert out_file.read_text(encoding="utf-8") == content


def test_security_cli_default_execution(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """Verifies darkos security audit CLI command execution."""
    cmd = SecurityCommand()
    assert cmd.name == "security"
    assert "sec" in cmd.aliases

    out_file = tmp_path / "cli_report.md"
    args = argparse.Namespace(
        security_action="audit",
        output=out_file,
        json=False,
        strict=True,
        target_dir=None,
    )
    ret = cmd.execute(args)
    assert ret == 0
    captured = capsys.readouterr()
    assert "Enterprise Security & OWASP Top 10 Audit" in captured.out
    assert "Verdict: ✅ PASSED" in captured.out
    assert out_file.is_file()


def test_security_cli_json_mode(capsys: pytest.CaptureFixture) -> None:
    """Verifies darkos security audit --json output structure."""
    cmd = SecurityCommand()
    args = argparse.Namespace(
        security_action="audit",
        output=None,
        json=True,
        strict=False,
        target_dir=None,
    )
    ret = cmd.execute(args)
    assert ret == 0
    captured = capsys.readouterr()
    parsed = json.loads(captured.out)
    assert isinstance(parsed, list)
    assert len(parsed) == 10
    assert parsed[0]["category"] == "A01:2021"
    assert parsed[0]["status"] == "PASSED"


def test_security_cli_unknown_action(capsys: pytest.CaptureFixture) -> None:
    """Verifies handling of invalid security sub-action."""
    cmd = SecurityCommand()
    args = argparse.Namespace(security_action="invalid", output=None, json=False, strict=False)
    ret = cmd.execute(args)
    assert ret == 1
    captured = capsys.readouterr()
    assert "Unknown security action" in captured.out


def test_complexity_budget_phase_55_2() -> None:
    """Standard 31: All Python files <= 250 LOC."""
    root = Path(__file__).resolve().parents[1]
    files = [
        root / "src" / "darkos" / "control" / "security_audit.py",
        root / "src" / "darkos" / "commands" / "security_cmd.py",
        Path(__file__).resolve(),
    ]
    for f in files:
        assert f.is_file(), f"File {f} must exist"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc <= 250, f"Standard 31 violation: {f.name} has {loc} lines (max 250)"
