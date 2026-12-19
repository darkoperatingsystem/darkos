"""Tests for Stage 4 CollectiveIntegrator and darkos.assimilate package exports."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

from darkos.assimilate import (
    AssimilationLedger,
    CollectiveIntegrator,
    DistinctivenessScanner,
    IntegrationReport,
    LedgerEntry,
    LongRangeSensors,
    QuarantineAdapter,
    QuarantineResult,
    RepoDescriptor,
    TriageReport,
)


def _git(cwd: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout.strip()


def _init_temp_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "target_repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test User")
    _git(repo, "config", "user.email", "test@example.com")
    (repo / "README.md").write_text("# Target\n", encoding="utf-8")
    _git(repo, "add", "README.md")
    _git(repo, "commit", "-m", "initial commit")
    main_sha = _git(repo, "rev-parse", "main")
    return repo, main_sha


def _make_quarantine(tmp_path: Path, passed: bool = True) -> tuple[QuarantineResult, TriageReport]:
    sandbox = tmp_path / "sandbox"
    src_file = sandbox / "src" / "helper.py"
    src_file.parent.mkdir(parents=True)
    src_file.write_text("def greet() -> str:\n    return 'hi'\n", encoding="utf-8")

    q_res = QuarantineResult(
        repo="bsommers/Cool-Tool",
        passed=passed,
        sandbox_dir=sandbox,
        license_ok=passed,
        secrets_clean=passed,
        bandit_high_count=0 if passed else 1,
        adapted_files=[src_file],
        findings=[] if passed else ["bandit high finding"],
    )
    triage = TriageReport(
        repo="bsommers/Cool-Tool",
        head_sha="abc1234",
        detected_manifests=["pyproject.toml"],
        cli_entrypoints=["cool-tool"],
        test_files_count=2,
        license_spdx="MIT",
        matched_substrate_roles=["dsfo:CognitiveRouterRole"],
        distinctiveness_score=0.85,
        verdict="assimilate",
        rationale="Useful helper",
    )
    return q_res, triage


def test_package_exports() -> None:
    exported = [
        AssimilationLedger,
        CollectiveIntegrator,
        DistinctivenessScanner,
        IntegrationReport,
        LedgerEntry,
        LongRangeSensors,
        QuarantineAdapter,
        QuarantineResult,
        RepoDescriptor,
        TriageReport,
    ]
    assert all(obj is not None for obj in exported)


def test_integrate_fail_closed_when_quarantine_fails(tmp_path: Path) -> None:
    repo, main_sha = _init_temp_repo(tmp_path)
    q_res, triage = _make_quarantine(tmp_path, passed=False)

    report = CollectiveIntegrator().integrate(repo, q_res, triage)

    assert report.commit_sha is None
    assert report.errors
    assert _git(repo, "branch", "--list", "factory/*") == ""
    assert _git(repo, "rev-parse", "main") == main_sha


def test_integrate_dry_run_has_zero_mutations(tmp_path: Path) -> None:
    repo, main_sha = _init_temp_repo(tmp_path)
    q_res, triage = _make_quarantine(tmp_path, passed=True)

    report = CollectiveIntegrator().integrate(repo, q_res, triage, dry_run=True)

    assert report.branch == "factory/assimilate-cool-tool"
    assert report.commit_sha is None
    assert report.errors == []
    assert report.files_added == ["src/darkos/assimilated/cool-tool/src/helper.py"]
    assert not (repo / "src" / "darkos" / "assimilated").exists()
    assert not (repo / "planning" / "assimilation_ledger.json").exists()
    assert _git(repo, "branch", "--list", "factory/*") == ""
    assert _git(repo, "status", "--porcelain") == ""
    assert _git(repo, "rev-parse", "main") == main_sha


def test_integrate_full_on_temp_git_repo(tmp_path: Path) -> None:
    repo, main_sha = _init_temp_repo(tmp_path)
    q_res, triage = _make_quarantine(tmp_path, passed=True)

    report = CollectiveIntegrator().integrate(repo, q_res, triage, dry_run=False)

    assert report.errors == []
    assert report.branch == "factory/assimilate-cool-tool"
    assert report.commit_sha is not None
    assert report.files_added == ["src/darkos/assimilated/cool-tool/src/helper.py"]
    assert (repo / "src" / "darkos" / "assimilated" / "cool-tool" / "src" / "helper.py").is_file()

    # Main branch must remain completely untouched
    assert _git(repo, "rev-parse", "main") == main_sha
    assert _git(repo, "rev-parse", "--abbrev-ref", "HEAD") == "factory/assimilate-cool-tool"
    assert _git(repo, "status", "--porcelain") == ""

    # Ledger must be updated and committed
    ledger_path = repo / "planning" / "assimilation_ledger.json"
    assert ledger_path.is_file()
    payload = json.loads(ledger_path.read_text(encoding="utf-8"))
    entry = payload["entries"]["bsommers/Cool-Tool"]
    assert entry["status"] == "assimilated"
    assert entry["branch"] == "factory/assimilate-cool-tool"
    assert entry["substrate_role"] == "dsfo:CognitiveRouterRole"
