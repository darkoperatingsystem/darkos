"""Tests for Phase 5 ReleasePackager (post-build ontology, SBOM, signing, ship commit)."""

import json
from pathlib import Path
import subprocess

from darkos.control.release_packager import PackagingReport, ReleasePackager
from darkos.crypto.identity import ComponentPKIEngine


def _init_temp_git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "sample_app"
    (repo / "src").mkdir(parents=True)
    (repo / "planning").mkdir(parents=True)
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "sample-app"\nversion = "0.2.0"\n'
        'description = "Sample service"\ndependencies = ["pydantic>=2.0"]\n',
        encoding="utf-8",
    )
    (repo / "planning" / "INTENT.md").write_text(
        "# Sample App Intent\nDeliver a verified Python service.\n",
        encoding="utf-8",
    )
    (repo / "src" / "app.py").write_text(
        "class SampleHandler:\n    def run(self) -> int:\n        return 1\n",
        encoding="utf-8",
    )

    subprocess.run(["git", "init", "-b", "main"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "add", "."], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=str(repo), check=True, capture_output=True)
    return repo


def test_release_packager_end_to_end(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    packager = ReleasePackager()
    test_results = {"exit_code": 0, "duration_seconds": 0.42, "passed": 3, "failed": 0}

    report = packager.package(
        repo_path=repo,
        milestone="m1",
        phase="phase5",
        test_results=test_results,
        sign=True,
        run_compliance=True,
    )

    assert isinstance(report, PackagingReport)
    assert report.branch == "factory/m1-phase5"
    assert report.commit_sha is not None and len(report.commit_sha) >= 7
    assert report.ontology_lint_ok is True
    assert report.compliance_ok is True
    assert report.capabilities_ok is False
    assert report.changelog_ok is False
    assert report.errors == []

    # Git branch created, original branch restored, artifacts committed on ship branch
    head_branch = subprocess.check_output(
        ["git", "rev-parse", "--abbrev-ref", "HEAD"], cwd=str(repo), text=True
    ).strip()
    assert head_branch == "main"

    ship_files = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", report.branch], cwd=str(repo), text=True
    ).splitlines()
    assert "ontology/product_domain.ttl" in ship_files
    assert "ontology/product_domain.logic" in ship_files
    assert "artifacts/sbom.json" in ship_files
    assert "artifacts/release.sig" in ship_files

    # SBOM emission on ship branch
    assert report.sbom_path == repo / "artifacts" / "sbom.json"
    sbom_raw = subprocess.check_output(
        ["git", "show", f"{report.branch}:artifacts/sbom.json"], cwd=str(repo), text=True
    )
    sbom_data = json.loads(sbom_raw)
    assert sbom_data["bomFormat"] == "CycloneDX"
    assert sbom_data["specVersion"] == "1.5"
    assert any(c["name"] == "pydantic" for c in sbom_data["components"])

    # Signature emission & Ed25519 verification on ship branch
    assert report.signature_path == repo / "artifacts" / "release.sig"
    sig_raw = subprocess.check_output(
        ["git", "show", f"{report.branch}:artifacts/release.sig"], cwd=str(repo), text=True
    )
    sig_doc = json.loads(sig_raw)
    assert sig_doc["algorithm"] == "Ed25519"
    payload_bytes = json.dumps(sig_doc["manifest"], sort_keys=True).encode("utf-8")
    assert ComponentPKIEngine.verify(
        bytes.fromhex(sig_doc["public_key"]),
        payload_bytes,
        bytes.fromhex(sig_doc["signature"]),
    )


def test_release_packager_unsigned_and_compliance_gate(tmp_path: Path) -> None:
    repo = _init_temp_git_repo(tmp_path)
    scripts_dir = repo / "scripts"
    scripts_dir.mkdir()
    comp_script = scripts_dir / "verify_factory_compliance.sh"
    comp_script.write_text("#!/usr/bin/env bash\nexit 1\n", encoding="utf-8")
    subprocess.run(["git", "add", "scripts"], cwd=str(repo), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "add failing compliance"], cwd=str(repo), check=True, capture_output=True)

    report = ReleasePackager().package(
        repo_path=repo,
        milestone="m2",
        phase="p1",
        test_results={"exit_code": 0, "duration_seconds": 0.1, "passed": 1, "failed": 0},
        sign=False,
        run_compliance=True,
    )

    assert report.compliance_ok is False
    assert report.signature_path is None
    assert report.sbom_path == repo / "artifacts" / "sbom.json"
    ship_files = subprocess.check_output(
        ["git", "ls-tree", "-r", "--name-only", report.branch], cwd=str(repo), text=True
    ).splitlines()
    assert "artifacts/sbom.json" in ship_files
    assert "artifacts/release.sig" not in ship_files
    assert any("Compliance check failed" in e for e in report.errors)
