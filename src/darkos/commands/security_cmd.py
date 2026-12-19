"""
DarkOS CLI: Security & OWASP Top 10 Penetration Audit Subcommand.
Executes automated security probes and generates formal audit reports (Standard 05).
"""

import argparse
import json
from pathlib import Path
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.security_audit import EnterpriseSecurityAuditor


class SecurityCommand(BaseCommand):
    """Subcommand for enterprise security auditing and penetration testing."""

    @property
    def name(self) -> str:
        return "security"

    @property
    def help(self) -> str:
        return "Enterprise security and OWASP Top 10 penetration auditor"

    @property
    def aliases(self) -> List[str]:
        return ["sec"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            aliases=self.aliases,
            help=self.help,
            parents=[parent_parser],
        )
        sec_sub = parser.add_subparsers(dest="security_action", help="Security actions")

        # darkos security audit
        audit_p = sec_sub.add_parser("audit", help="Run full OWASP Top 10 security audit")
        audit_p.add_argument(
            "--output", "-o",
            type=Path,
            default=Path("security-reports/2026-09-21-darkos-v2.0.0-enterprise-security-audit.md"),
            help="Path to output markdown report",
        )
        audit_p.add_argument("--json", action="store_true", help="Output raw JSON results")
        audit_p.add_argument("--strict", action="store_true", help="Fail if any probe fails")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "security_action", None) or "audit"
        if action != "audit":
            print(f"Unknown security action: {action}. Available: audit")
            return 1

        repo_root = getattr(args, "target_dir", None) or Path.cwd()
        auditor = EnterpriseSecurityAuditor(repo_root=repo_root)
        results = auditor.run_full_audit()

        passed = sum(1 for r in results if r.passed)
        failed = len(results) - passed

        if getattr(args, "json", False):
            payload = [
                {
                    "category": r.category,
                    "name": r.name,
                    "status": r.status,
                    "cvss_score": r.cvss_score,
                    "evidence": r.evidence,
                    "remediation": r.remediation,
                }
                for r in results
            ]
            print(json.dumps(payload, indent=2))
        else:
            print("🛡️  [DarkOS] Enterprise Security & OWASP Top 10 Audit")
            print("=" * 68)
            for r in results:
                icon = "✅" if r.passed else "❌"
                print(f"  {icon} [{r.category}] {r.name}: {r.status} (CVSS: {r.cvss_score:.1f})")
                print(f"     Evidence: {r.evidence}")
            print("=" * 68)
            verdict = "✅ PASSED (Grade A Enterprise Posture)" if failed == 0 else f"❌ FAILED ({failed} failed)"
            print(f"  Verdict: {verdict}")

        output_path = getattr(args, "output", None)
        if output_path:
            report_str = auditor.generate_markdown_report(results, output_path=output_path)
            if not getattr(args, "json", False):
                print(f"  📄 Report saved: {output_path}")

        if getattr(args, "strict", False) and failed > 0:
            return 1
        return 0
