"""DarkOS Fleet Command: Multi-Tier Fleet Verification & Cryptographic Attestation (Phase 56.2)."""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..control.fleet_verifier import FleetVerifier
from ..control.workspace import WorkspaceTopologyMapper


def register_fleet_verify_subparser(sub: Any) -> None:
    """Registers verify-all subparser under darkos fleet."""
    p = sub.add_parser(
        "verify-all",
        help="Concurrently verify tests, compliance, capabilities, and cryptographic mesh across fleet",
        description="Concurrently verify tests, compliance, capabilities, and cryptographic mesh across fleet",
    )
    p.add_argument("--domain", "-d", help="Filter verification to a specific semantic domain")
    p.add_argument("--repos", "-r", nargs="*", default=None, help="Explicit repository list to verify")
    p.add_argument("--no-tests", action="store_true", help="Skip running local repository test suites")
    p.add_argument("--no-compliance", action="store_true", help="Skip running factory compliance audit")
    p.add_argument("--no-mesh", action="store_true", help="Skip bilateral cryptographic AKE attestation")
    p.add_argument("--concurrency", "-c", type=int, default=4, help="Max concurrency (default: 4)")
    p.add_argument("--strict", action="store_true", help="Exit with non-zero status if any node fails verification")
    p.add_argument("--json", action="store_true", help="Output raw JSON telemetry report")
    p.add_argument("--root", type=Path, default=None, help="Ecosystem root directory (defaults to ~/ecosystem)")


def execute_fleet_verify(args: argparse.Namespace) -> int:
    """Executes fleet-wide multi-tier verification and attestation."""
    eco_root = getattr(args, "root", None)
    verifier = FleetVerifier(ecosystem_root=eco_root)

    run_tests = not getattr(args, "no_tests", False)
    run_compliance = not getattr(args, "no_compliance", False)
    attest_mesh = not getattr(args, "no_mesh", False)
    domain_filter = getattr(args, "domain", None)
    explicit_repos = getattr(args, "repos", None)
    concurrency = getattr(args, "concurrency", 4)
    strict = getattr(args, "strict", False)

    report = verifier.verify_all_fleet(
        repo_names=explicit_repos,
        domain_filter=domain_filter,
        run_tests=run_tests,
        run_compliance=run_compliance,
        attest_mesh=attest_mesh,
        max_concurrency=concurrency,
    )

    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), indent=2))
    else:
        print("=" * 80)
        print("      ⚡ DARK SOFTWARE FACTORY: FLEET MULTI-TIER VERIFICATION ⚡")
        print("=" * 80)
        print(f"Total Nodes: {report.total_nodes} | Verified: {report.verified_nodes} | Failed: {report.failed_nodes}")
        print(f"Duration: {report.duration_seconds:.4f}s")
        print("-" * 80)
        print(f"{'REPOSITORY':<28} | {'TESTS':<10} | {'COMPLIANCE':<12} | {'CAPS':<6} | {'MESH ATTESTATION'}")
        print("-" * 80)
        for r in report.results:
            t_icon = "✅ Pass" if r.tests_passed else "❌ Fail"
            c_icon = "✅ Grade A" if r.compliance_passed else "❌ Non-A"
            cap_str = f"✅ {r.capabilities_count}" if r.capabilities_passed else "❌ 0"
            m_icon = "✅ AKE Ok" if r.attestation_passed else "❌ Fail"
            status_flag = "✅" if r.fully_verified else "⚠️"
            print(f"{status_flag} {r.repo_name:<26} | {t_icon:<10} | {c_icon:<12} | {cap_str:<6} | {m_icon}")
            if r.errors and not r.fully_verified:
                for err in r.errors[:2]:
                    print(f"    ↳ 🚨 {err[:70]}")
        print("=" * 80)

    if strict and report.failed_nodes > 0:
        return 1
    return 0
