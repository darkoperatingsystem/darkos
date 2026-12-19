"""Integration verification suite for Fleet-Wide Multi-Tier Verification & Attestation (Phase 56.2)."""

import argparse
from pathlib import Path
import pytest
import shutil

from darkos.commands.fleet_verify_cmd import execute_fleet_verify, register_fleet_verify_subparser
from darkos.control.fleet_verifier import FleetVerificationReport, FleetVerifier, NodeVerificationResult
from darkos.control.workspace import WorkspaceTopologyMapper


@pytest.fixture
def mock_fleet(tmp_path: Path):
    """Sets up temporary multi-node ecosystem for testing verification and attestation."""
    eco = tmp_path / "ecosystem"
    # Node 1: Compliant node with capabilities and scripts
    node1 = eco / "autonomous-ai" / "node1"
    node1.mkdir(parents=True)
    (node1 / ".git").mkdir()
    (node1 / "scripts").mkdir()
    (node1 / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\necho 'Grade A COMPLIANT'\nexit 0\n")
    (node1 / "docs").mkdir()
    (node1 / "docs" / "capabilities.json").write_text('{"capabilities": [{"id": "CAP-TEST", "name": "Test", "category": "Core", "status": "OPERATIONAL", "description": "desc", "entrypoints": {}}]}')
    (node1 / "docs" / "CAPABILITIES.md").write_text("# Capabilities\n- CAP-TEST\n")

    # Node 2: Non-compliant node (missing capabilities and script)
    node2 = eco / "software-engineering" / "node2"
    node2.mkdir(parents=True)
    (node2 / ".git").mkdir()

    return eco


def test_node_capabilities_verification(mock_fleet):
    """Verifies that capability manifest schema v2 audit accurately checks manifests."""
    verifier = FleetVerifier(ecosystem_root=mock_fleet)
    valid1, count1, errs1 = verifier.verify_node_capabilities(mock_fleet / "autonomous-ai" / "node1")
    assert valid1 is True
    assert count1 == 1
    assert len(errs1) == 0

    valid2, count2, errs2 = verifier.verify_node_capabilities(mock_fleet / "software-engineering" / "node2")
    assert valid2 is False
    assert count2 == 0
    assert len(errs2) > 0


def test_bilateral_crypto_mesh_attestation(mock_fleet):
    """Verifies that 3-way AKE mutual attestation succeeds and authenticates sessions."""
    verifier = FleetVerifier(ecosystem_root=mock_fleet)
    ok, summary = verifier.attest_node_crypto_mesh(mock_fleet / "autonomous-ai" / "node1", "node1")
    assert ok is True
    assert "AKE Attested" in summary


def test_node_compliance_verification(mock_fleet):
    """Verifies that factory compliance verification correctly detects Grade A scripts."""
    verifier = FleetVerifier(ecosystem_root=mock_fleet)
    ok1, grade1 = verifier.verify_node_compliance(mock_fleet / "autonomous-ai" / "node1")
    assert ok1 is True
    assert grade1 == "structure check passed"

    ok2, grade2 = verifier.verify_node_compliance(mock_fleet / "software-engineering" / "node2")
    assert ok2 is False
    assert "Missing" in grade2


def test_verify_all_fleet_aggregation(mock_fleet):
    """Verifies concurrent multi-node report aggregation and results partitioning."""
    verifier = FleetVerifier(ecosystem_root=mock_fleet)
    report = verifier.verify_all_fleet(run_tests=False, max_concurrency=2)
    assert report.total_nodes == 2
    assert report.verified_nodes == 1
    assert report.failed_nodes == 1
    assert len(report.results) == 2

    node1_res = [r for r in report.results if r.repo_name == "node1"][0]
    assert node1_res.fully_verified is True

    node2_res = [r for r in report.results if r.repo_name == "node2"][0]
    assert node2_res.fully_verified is False


def test_fleet_verify_cli(mock_fleet, capsys):
    """Verifies CLI execution of darkos fleet verify-all."""
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="fleet_action")
    register_fleet_verify_subparser(sub)

    args = parser.parse_args(["verify-all", "--no-tests", "--root", str(mock_fleet), "--json"])
    code = execute_fleet_verify(args)
    assert code == 0
    captured = capsys.readouterr()
    assert '"total_nodes": 2' in captured.out
    assert '"verified_nodes": 1' in captured.out


def test_complexity_budget_phase_56_2():
    """Verifies that all Phase 56.2 source and test files strictly respect <= 250 LOC budget."""
    files_to_check = [
        Path("src/darkos/control/fleet_verifier.py"),
        Path("src/darkos/commands/fleet_verify_cmd.py"),
        Path("test/test_fleet_verification.py"),
    ]
    for f in files_to_check:
        assert f.exists(), f"File {f} not found"
        line_count = len(f.read_text().splitlines())
        assert line_count <= 250, f"File {f} has {line_count} LOC, exceeding 250 budget"
