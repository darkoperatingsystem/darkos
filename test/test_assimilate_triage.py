"""Tests for Stage 2 DistinctivenessScanner and TriageReport."""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from darkos.assimilate.triage import DistinctivenessScanner, SKIP_DIRS, TEST_FILE_RE, TriageReport
from darkos.assimilate.triage_profiler import StaticCodeProfile, profile_source_tree
from darkos.control.substrate_types import SubstrateRole


@dataclass
class FakeRepoDescriptor:
    full_name: str
    clone_url: str = ""
    local_path: Optional[Path] = None


def _init_git_repo(repo_dir: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "add", "."], cwd=str(repo_dir), check=True)
    subprocess.run(["git", "commit", "-q", "-m", "init"], cwd=str(repo_dir), check=True)


def test_high_value_python_cli_assimilate(tmp_path: Path) -> None:
    repo = tmp_path / "sec-scanner"
    (repo / "src" / "sec_scanner").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "README.md").write_text("# Sec Scanner\nAutomated CVE and vulnerability scanner.\n")
    (repo / "LICENSE").write_text(
        "MIT License\n\nPermission is hereby granted, free of charge, to any person obtaining a copy..."
    )
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "sec-scanner"\ndescription = "Security vulnerability scanner"\n\n'
        '[project.scripts]\nsecscan = "sec_scanner.cli:main"\n'
    )
    (repo / "src" / "sec_scanner" / "cli.py").write_text("def main(): pass\n")
    (repo / "tests" / "test_cli.py").write_text("def test_ok(): assert True\n")

    scanner = DistinctivenessScanner()
    report = scanner.scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/sec-scanner", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )

    assert isinstance(report, TriageReport)
    assert report.verdict == "assimilate"
    assert report.license_spdx == "MIT"
    assert report.cli_entrypoints == ["secscan"]
    assert report.test_files_count == 1
    assert "pyproject.toml" in report.detected_manifests
    assert SubstrateRole.SECURITY_VERIFIER in report.matched_substrate_roles
    assert report.distinctiveness_score >= 0.8


def test_duplicate_tool_marked_redundant(tmp_path: Path) -> None:
    repo = tmp_path / "dup-tool"
    (repo / "tests").mkdir(parents=True)
    (repo / "LICENSE").write_text("Permission is hereby granted, free of charge, to any person...")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "dup-tool"\n\n[project.scripts]\ndarkos-dup = "dup:main"\n'
    )
    (repo / "tests" / "test_dup.py").write_text("def test_dup(): pass\n")

    scanner = DistinctivenessScanner()
    report = scanner.scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/dup-tool", local_path=repo),
        workspace_tmp=tmp_path / "ws",
        existing_capabilities={"darkos-dup"},
    )

    assert report.verdict == "redundant"
    assert report.distinctiveness_score < 0.65


def test_empty_unlicensed_repo_rejected_and_partial_deferred(tmp_path: Path) -> None:
    empty_repo = tmp_path / "empty-repo"
    empty_repo.mkdir()
    scanner = DistinctivenessScanner()

    empty_report = scanner.scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/empty-repo", local_path=empty_repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert empty_report.verdict == "reject"
    assert empty_report.distinctiveness_score == 0.0

    partial_repo = tmp_path / "partial-repo"
    partial_repo.mkdir()
    (partial_repo / "README.md").write_text("Ontology RDF translator tool\n")
    (partial_repo / "pyproject.toml").write_text(
        '[project]\nname = "partial"\n\n[project.scripts]\nonto-cli = "onto:main"\n'
    )
    partial_report = scanner.scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/partial-repo", local_path=partial_repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert partial_report.verdict == "defer"
    assert SubstrateRole.ONTOLOGY_TRANSLATOR in partial_report.matched_substrate_roles


def test_sparse_git_clone_and_cargo_capabilities(tmp_path: Path) -> None:
    remote = tmp_path / "remote-rust"
    (remote / "docs").mkdir(parents=True)
    (remote / "tests").mkdir()
    (remote / "README.md").write_text("# Z3 Formal Verifier\n")
    (remote / "LICENSE").write_text("Apache License\nVersion 2.0, January 2004\n")
    (remote / "Cargo.toml").write_text(
        '[package]\nname = "z3-check"\nversion = "0.1.0"\n\n[[bin]]\nname = "z3-check"\npath = "src/main.rs"\n'
    )
    (remote / "docs" / "capabilities.json").write_text(
        json.dumps({"capabilities": [{"id": "formal-check", "description": "Formal proof verifier"}]})
    )
    (remote / "tests" / "cli_test.rs").write_text("#[test] fn ok() {}\n")
    _init_git_repo(remote)

    scanner = DistinctivenessScanner()
    report = scanner.scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/remote-rust", clone_url=str(remote), local_path=None),
        workspace_tmp=tmp_path / "sparse_ws",
    )

    assert report.verdict == "assimilate"
    assert report.license_spdx == "Apache-2.0"
    assert report.cli_entrypoints == ["z3-check"]
    assert "Cargo.toml" in report.detected_manifests
    assert "docs/capabilities.json" in report.detected_manifests
    assert SubstrateRole.FORMAL_LOGIC_VERIFIER in report.matched_substrate_roles
    assert len(report.head_sha) >= 7


def test_minimal_readme_python_repo_matches_formal_verifier_via_ast(tmp_path: Path) -> None:
    repo = tmp_path / "alpha-tool"
    (repo / "src" / "alpha").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "README.md").write_text("# alpha\n")
    (repo / "LICENSE").write_text("Permission is hereby granted, free of charge, to any person...")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "alpha"\n\n[project.scripts]\nalpha-run = "alpha.engine:run"\n'
    )
    (repo / "src" / "alpha" / "engine.py").write_text(
        '"""Automated SMT solver and formal proof checker."""\n'
        "import z3\n\n"
        "class ProofVerifier:\n"
        "    def verify_formula(self, expr):\n"
        "        return z3.Solver()\n\n"
        "def _private_helper():\n"
        "    return None\n"
    )
    (repo / "tests" / "test_engine.py").write_text(
        "def test_check():\n"
        "    assert 1 == 1\n"
    )

    profile = profile_source_tree(repo, SKIP_DIRS, TEST_FILE_RE)
    assert isinstance(profile, StaticCodeProfile)
    assert profile.python_modules == 1
    assert profile.non_trivial_modules == 1
    assert "ProofVerifier" in profile.public_symbols
    assert "verify_formula" in profile.public_symbols
    assert "_private_helper" not in profile.public_symbols
    assert "z3" in profile.imports

    report = DistinctivenessScanner().scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/alpha-tool", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert SubstrateRole.FORMAL_LOGIC_VERIFIER in report.matched_substrate_roles
    assert report.non_trivial_modules == 1
    assert report.public_symbols_count >= 2
    assert report.test_assertions_count == 1
    assert report.verdict == "assimilate"
    assert report.distinctiveness_score == 1.0


def test_minimal_readme_rust_repo_matches_pki_provider(tmp_path: Path) -> None:
    repo = tmp_path / "rs-vault"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "README.md").write_text("# rs-vault\n")
    (repo / "LICENSE").write_text("Apache License\nVersion 2.0\n")
    (repo / "Cargo.toml").write_text(
        '[package]\nname = "rs-vault"\nversion = "0.1.0"\n\n[[bin]]\nname = "rs-vault"\npath = "src/main.rs"\n'
    )
    (repo / "src" / "lib.rs").write_text(
        "//! Internal X509 certificate authority and PKI helper.\n"
        "use x509_parser::certificate;\n"
        "use rustls::ServerConfig;\n\n"
        "/// Validates a TLS signature bundle.\n"
        "pub struct CertAuthority {}\n"
        "pub fn sign_bundle() -> bool { true }\n"
    )
    (repo / "tests" / "pki_test.rs").write_text(
        "#[test]\nfn checks_sig() {\n    assert_eq!(2 + 2, 4);\n}\n"
    )

    report = DistinctivenessScanner().scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/rs-vault", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER in report.matched_substrate_roles
    assert report.non_trivial_modules == 1
    assert report.public_symbols_count >= 2
    assert report.test_assertions_count >= 2
    assert report.verdict == "assimilate"
    assert report.distinctiveness_score == 1.0


def test_empty_test_stub_penalized_and_deferred(tmp_path: Path) -> None:
    repo = tmp_path / "stub-only"
    (repo / "src" / "stub").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "LICENSE").write_text("Permission is hereby granted, free of charge, to any person...")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "stub-only"\n\n[project.scripts]\nstubcli = "stub.cli:main"\n'
    )
    (repo / "src" / "stub" / "cli.py").write_text("def main():\n    return 0\n")
    (repo / "tests" / "test_stub.py").write_text("def test_stub(): pass\n")

    report = DistinctivenessScanner().scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/stub-only", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert report.test_files_count == 1
    assert report.test_assertions_count == 0
    assert report.distinctiveness_score == 0.65
    assert report.verdict == "defer"
    assert "stubs-only" in report.rationale


def test_pytest_raises_earns_full_test_credit_and_assimilate(tmp_path: Path) -> None:
    repo = tmp_path / "raises-tool"
    (repo / "src" / "raises_tool").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "LICENSE").write_text("Permission is hereby granted, free of charge, to any person...")
    (repo / "pyproject.toml").write_text(
        '[project]\nname = "raises-tool"\n\n[project.scripts]\nrtool = "raises_tool.cli:main"\n'
    )
    (repo / "src" / "raises_tool" / "cli.py").write_text("def main():\n    raise ValueError('bad')\n")
    (repo / "tests" / "test_cli.py").write_text(
        "import pytest\n\n"
        "def test_raises():\n"
        "    with pytest.raises(ValueError):\n"
        "        raise ValueError('bad')\n"
    )

    report = DistinctivenessScanner().scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/raises-tool", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert report.test_files_count == 1
    assert report.test_assertions_count == 1
    assert report.distinctiveness_score == 0.80
    assert report.verdict == "assimilate"


def test_malformed_python_source_handled_gracefully(tmp_path: Path) -> None:
    repo = tmp_path / "broken-py"
    (repo / "src").mkdir(parents=True)
    (repo / "tests").mkdir()
    (repo / "LICENSE").write_text("Permission is hereby granted, free of charge, to any person...")
    (repo / "pyproject.toml").write_text('[project]\nname = "broken-py"\n')
    (repo / "src" / "broken.py").write_text("def broken(:\n    pass\n")
    (repo / "tests" / "test_broken.py").write_text("def test_bad(:\n    assert True\n")

    report = DistinctivenessScanner().scan_candidate(
        FakeRepoDescriptor(full_name="bsommers/broken-py", local_path=repo),
        workspace_tmp=tmp_path / "ws",
    )
    assert isinstance(report, TriageReport)
    assert report.test_files_count == 1
    assert report.test_assertions_count == 0
    assert report.verdict == "defer"
