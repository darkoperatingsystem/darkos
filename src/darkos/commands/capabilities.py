"""
DarkOS CLI: Capabilities Query, Ingestion, and Registry Verification Command.
Implements Standard 43.
"""

import argparse
import json
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.capabilities import CapabilityRegistry


class CapabilitiesCommand(BaseCommand):
    """Command managing machine and human-readable capability registry queries and verification."""

    @property
    def name(self) -> str:
        return "capabilities"

    @property
    def help(self) -> str:
        return "Query, inspect, and verify repository capabilities manifest (Standard 43)"

    @property
    def aliases(self) -> List[str]:
        return ["caps", "capability"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )

        parser.add_argument(
            "--query", "-q",
            dest="query",
            default=None,
            help="Search capabilities by keyword, id, or tag",
        )
        parser.add_argument(
            "--category", "-c",
            dest="category",
            default=None,
            help="Filter capabilities by category (e.g. Virtualization, Orchestration)",
        )
        parser.add_argument(
            "--status", "-s",
            dest="status",
            default=None,
            help="Filter capabilities by operational status (e.g. OPERATIONAL, PLANNED)",
        )
        parser.add_argument(
            "--answers",
            action="store_true",
            help="Output quick answers to common capability inquiries (Docker, ISO, CVM)",
        )
        parser.add_argument(
            "--verify",
            action="store_true",
            help="Verify capabilities manifest integrity and schema completeness",
        )
        parser.add_argument(
            "--run-commands",
            action="store_true",
            help="With --verify: execute every OPERATIONAL capability's verification_command (slow, opt-in)",
        )
        parser.add_argument(
            "--allow-requires",
            default="",
            metavar="LIST",
            help="With --run-commands: also run proofs that require these (comma-separated: native,network)",
        )
        parser.add_argument(
            "--detail",
            action="store_true",
            help="Display full detail for matching capabilities including entrypoints and verification",
        )
        parser.add_argument(
            "--sync-subordinates",
            action="store_true",
            help="Recursively reconcile and project capability manifests across subordinate repositories (Standard 48)",
        )
        parser.add_argument(
            "--recursive", "-r",
            action="store_true",
            help="Recursively reconcile subordinate repositories throughout hierarchy",
        )
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate reconciliation without writing files",
        )
        parser.add_argument(
            "--strict",
            action="store_true",
            help="Fail with non-zero exit code if capability drift is detected",
        )
        parser.add_argument(
            "--json",
            action="store_true",
            help="Output results in structured machine-readable JSON format",
        )

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        as_json = getattr(args, "json", False)

        if getattr(args, "verify", False):
            allow = {r.strip() for r in str(getattr(args, "allow_requires", "") or "").split(",") if r.strip()}
            ok, errors = CapabilityRegistry.verify_manifest(
                run_commands=getattr(args, "run_commands", False), allow_requires=allow
            )
            if as_json:
                print(json.dumps({"valid": ok, "errors": errors}, indent=2))
            else:
                if ok:
                    print("✅ [DarkOS] Capabilities Manifest Schema & Integrity Verified (Standard 43)")
                else:
                    print("❌ [DarkOS] Capabilities Manifest Verification Failed:", file=sys.stderr)
                    for err in errors:
                        print(f"  • {err}", file=sys.stderr)
            return 0 if ok else 1

        if getattr(args, "sync_subordinates", False):
            recursive = getattr(args, "recursive", False)
            dry_run = getattr(args, "dry_run", False)
            strict = getattr(args, "strict", False)
            results = CapabilityRegistry.reconcile_subordinates(recursive=recursive, dry_run=dry_run)
            drift = any(r.get("modified", r.get("reconciled", False)) for r in results)
            if as_json:
                print(json.dumps(results, indent=2))
            else:
                prefix = "🧪 [DarkOS] (DRY-RUN)" if dry_run else "🔄 [DarkOS]"
                print(f"{prefix} Recursive Capability Propagation & Reconciliation (Standard 48)")
                print("=" * 84)
                print(f"  {'Repository':<24} {'Stratum':<10} {'Status':<16} {'Manifest SHA-256':<20}")
                print("-" * 84)
                for res in results:
                    is_mod = res.get("modified", res.get("reconciled", False))
                    status_icon = "✨ MODIFIED" if is_mod else "✅ UP-TO-DATE"
                    sha = res.get("manifest_sha256", "")[:16] + "..." if res.get("manifest_sha256") else "N/A"
                    strat = f"Tier {res.get('stratum', 50)}"
                    print(f"  {res['repository']:<24} {strat:<10} {status_icon:<16} {sha:<20}")
                print("=" * 84)
            return 1 if (strict and drift) else 0

        if getattr(args, "answers", False):
            answers = CapabilityRegistry.get_quick_answers()
            if as_json:
                print(json.dumps(answers, indent=2))
            else:
                print("⚡ [DarkOS] Quick Capability Inquiries (Standard 43)")
                print("=" * 76)
                for key, val in answers.items():
                    title = key.replace("_", " ").title()
                    sup = "YES" if val.get("supported") else "NO"
                    print(f"  • {title} -> {sup}")
                    print(f"    Capability ID: {val.get('capability_id')}")
                    print(f"    Command      : {val.get('command')}")
                    if val.get("script"):
                        print(f"    Script       : {val.get('script')}")
                    if val.get("dockerfiles"):
                        print(f"    Dockerfiles  : {', '.join(val.get('dockerfiles', []))}")
                    print(f"    Details      : {val.get('details')}")
                    print("-" * 76)
            return 0

        query_str = getattr(args, "query", None)
        category = getattr(args, "category", None)
        status = getattr(args, "status", None)
        detail = getattr(args, "detail", False)

        records = CapabilityRegistry.query(query_str=query_str, category=category, status=status)

        if as_json:
            out_list = [
                {
                    "id": r.id,
                    "name": r.name,
                    "category": r.category,
                    "status": r.status,
                    "description": r.description,
                    "entrypoints": r.entrypoints,
                    "inputs": r.inputs,
                    "outputs": r.outputs,
                    "verification_command": r.verification_command,
                    "tags": r.tags,
                }
                for r in records
            ]
            print(json.dumps(out_list, indent=2))
            return 0

        print(f"🎯 [DarkOS] Capabilities Registry ({len(records)} matching capabilities)")
        print("=" * 90)
        print(f"{'ID':<20} | {'CATEGORY':<18} | {'STATUS':<12} | {'NAME'}")
        print("-" * 90)
        for r in records:
            print(f"{r.id:<20} | {r.category:<18} | {r.status:<12} | {r.name}")
            if detail:
                print(f"  Description : {r.description}")
                print(f"  Verification: {r.verification_command}")
                print(f"  Entrypoints : {json.dumps(r.entrypoints)}")
                print("-" * 90)
        print("=" * 90)
        return 0
