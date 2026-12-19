"""P0-2: OWASP probes must inspect real config/behaviour, not return literals."""
from pathlib import Path

import pytest

from darkos.control.security_audit import EnterpriseSecurityAuditor
from darkos.isolation.cvm import CVMExecutor

REAL_STATUSES = {"PASSED", "FAILED", "NOT_VERIFIED"}


def test_a05_reflects_real_cvm_default_network() -> None:
    res = EnterpriseSecurityAuditor().probe_misconfiguration()
    if CVMExecutor().offline:
        assert res.status == "PASSED"
    else:
        # CVM defaults to bridge networking: the probe must not claim PASSED/default-offline.
        assert res.status != "PASSED"
        assert "bridge" in res.evidence.lower()


def test_a05_detects_hardcoded_private_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "leak.py").write_text('K = "-----BEGIN PRIVATE KEY-----\\nabc"\n')
    monkeypatch.setattr(CVMExecutor, "__init__", lambda self, *a, **k: setattr(self, "offline", True))
    res = EnterpriseSecurityAuditor(repo_root=tmp_path).probe_misconfiguration()
    assert res.status == "FAILED"
    assert "leak.py" in res.evidence


def test_a05_passes_when_offline_default_and_no_keys(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.py").write_text("X = 1\n")
    monkeypatch.setattr(CVMExecutor, "__init__", lambda self, *a, **k: setattr(self, "offline", True))
    assert EnterpriseSecurityAuditor(repo_root=tmp_path).probe_misconfiguration().status == "PASSED"


def test_a04_exercises_circuit_breaker(monkeypatch: pytest.MonkeyPatch) -> None:
    from darkos.control import llm

    a = EnterpriseSecurityAuditor()
    assert a.probe_insecure_design().status == "PASSED"

    # A broken breaker (never opens) must make the probe fail.
    monkeypatch.setattr(llm.CircuitBreaker, "record_failure", lambda self: None)
    assert a.probe_insecure_design().status == "FAILED"


def test_a04_evidence_makes_no_unverified_claims() -> None:
    ev = EnterpriseSecurityAuditor().probe_insecure_design().evidence
    assert "SMT" not in ev and "Dual-gate" not in ev


def test_a06_a08_not_failed_for_foreign_repo(tmp_path: Path) -> None:
    """Target dir without DarkOS files: cannot verify -> NOT_VERIFIED, never a misleading PASSED/FAILED."""
    a = EnterpriseSecurityAuditor(repo_root=tmp_path)
    for res in (a.probe_vulnerable_components(), a.probe_integrity_failures()):
        assert res.status == "NOT_VERIFIED"
        assert not res.passed


def test_a08_verifies_manifest_hashes(tmp_path: Path) -> None:
    import hashlib, json

    d = tmp_path / "ontology" / "normative"
    d.mkdir(parents=True)
    (d / "A.ttl").write_text("data")
    good = hashlib.sha256(b"data").hexdigest()
    (d / "manifest.json").write_text(json.dumps({"modules": [{"file": "A.ttl", "sha256": good}]}))
    a = EnterpriseSecurityAuditor(repo_root=tmp_path)
    assert a.probe_integrity_failures().status == "PASSED"
    (d / "A.ttl").write_text("tampered")
    assert a.probe_integrity_failures().status == "FAILED"


def test_a06_requires_lockfile_and_makes_no_cve_claim(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text("[project]\nname='x'\n")
    a = EnterpriseSecurityAuditor(repo_root=tmp_path)
    assert a.probe_vulnerable_components().status == "FAILED"  # no lockfile
    (tmp_path / "uv.lock").write_text("version = 1\n")
    res = a.probe_vulnerable_components()
    assert res.status == "PASSED"
    assert "zero cve" not in res.evidence.lower()


def test_a06_a08_real_repo_pass() -> None:
    a = EnterpriseSecurityAuditor()
    assert a.probe_vulnerable_components().status == "PASSED"
    assert a.probe_integrity_failures().status == "PASSED"


def test_report_does_not_claim_pass_with_unverified(tmp_path: Path) -> None:
    a = EnterpriseSecurityAuditor(repo_root=tmp_path)
    report = a.generate_markdown_report(a.run_full_audit())
    assert "Grade A Enterprise Ready" not in report
    assert "NOT_VERIFIED" in report
