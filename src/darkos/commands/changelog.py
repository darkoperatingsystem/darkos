"""
DarkOS CLI: Consolidated Changelog & Documentation Synchronization Command.
Implements Standard 42.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.changelog import ChangelogManager


class ChangelogCommand(BaseCommand):
    """Command managing consolidated changelog inspection, generation, and pre-commit verification."""

    @property
    def name(self) -> str:
        return "changelog"

    @property
    def help(self) -> str:
        return "Inspect, generate, and verify consolidated changelog and documentation synchronization"

    @property
    def aliases(self) -> List[str]:
        return ["cl", "changes"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )

        sub_actions = parser.add_subparsers(
            dest="changelog_action",
            help="Changelog action (status, verify, generate, append)",
        )

        # 1. status / verify
        status_p = sub_actions.add_parser("status", help="Inspect changelog and documentation drift status")
        status_p.add_argument("--strict", action="store_true", help="Fail if documentation drift is detected")

        verify_p = sub_actions.add_parser("verify", help="Verify pre-commit changelog and docs synchronization")
        verify_p.add_argument("--strict", action="store_true", default=True, help="Enforce strict pre-commit gate")

        # 2. generate
        gen_p = sub_actions.add_parser("generate", help="Generate formatted changelog entry")
        gen_p.add_argument("--version", default="v1.33.0", help="Semantic release version")
        gen_p.add_argument("--title", default=None, help="Summary title")
        gen_p.add_argument("--added", action="append", help="Added feature description")
        gen_p.add_argument("--changed", action="append", help="Changed behavior description")
        gen_p.add_argument("--security", action="append", help="Security hardening description")
        gen_p.add_argument("--fixed", action="append", help="Bug fix description")
        gen_p.add_argument("--append", action="store_true", help="Automatically append to docs/CHANGELOG.md")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "changelog_action", None) or "status"

        if action in ("status", "verify"):
            status = ChangelogManager.verify_pre_commit(strict=getattr(args, "strict", False))

            if getattr(args, "json", False):
                print(json.dumps({
                    "changelog_path": str(status.changelog_path),
                    "exists": status.exists,
                    "is_fresh": status.is_fresh,
                    "staged_substantive_files": status.staged_substantive_files,
                    "staged_docs_files": status.staged_docs_files,
                    "drift_detected": status.drift_detected,
                    "message": status.message,
                }, indent=2))
            else:
                print("📑 [DarkOS] Changelog & Documentation Synchronization Audit (Standard 42)")
                print(f"  • Canonical Changelog : {status.changelog_path}")
                print(f"  • File Exists         : {status.exists}")
                print(f"  • Staged Substantive  : {len(status.staged_substantive_files)} files")
                print(f"  • Staged Docs/Logs    : {len(status.staged_docs_files)} files")
                print(f"  • Drift Detected      : {status.drift_detected}")
                print("------------------------------------------------------------------")
                if status.drift_detected:
                    print(f"⚠️  {status.message}", file=sys.stderr)
                else:
                    print(f"✅ {status.message}")

            if action == "verify" and status.drift_detected:
                return 1
            return 0

        elif action == "generate":
            ver = getattr(args, "version", "v1.33.0")
            title = getattr(args, "title", None)
            added = getattr(args, "added", None)
            changed = getattr(args, "changed", None)
            security = getattr(args, "security", None)
            fixed = getattr(args, "fixed", None)
            do_append = getattr(args, "append", False)

            entry = ChangelogManager.generate_entry(
                version=ver,
                title=title,
                added=added,
                changed=changed,
                security=security,
                fixed=fixed,
            )

            if do_append:
                ChangelogManager.append_entry(entry)
                print(f"✅ Appended new entry for {ver} to docs/CHANGELOG.md")
            else:
                print(entry)
            return 0

        else:
            print(f"❌ Unknown changelog action: {action}", file=sys.stderr)
            return 1
