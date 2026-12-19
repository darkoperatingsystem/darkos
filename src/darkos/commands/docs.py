"""DarkOS CLI: ``darkos docs`` — generated documentation facts and verification (A+ M70)."""

import argparse
import json
from pathlib import Path
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.doc_facts import FactsError, collect_facts, write_block
from ..control.doc_verify import verify_docs
from ..control.tenets_doc import write_tenets_doc


class DocsCommand(BaseCommand):
    """Generate the README facts block and verify documentation claims and links."""

    @property
    def name(self) -> str:
        return "docs"

    @property
    def help(self) -> str:
        return "Generate documented counts and verify docs claims and links"

    @property
    def aliases(self) -> List[str]:
        return []

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        actions = parser.add_subparsers(dest="docs_action", help="facts, generate or verify")
        for action, text in (
            ("facts", "Print the facts derived from source artefacts"),
            ("generate", "Regenerate docs/TENETS.md and the facts block in README.md"),
            ("verify", "Fail if the facts block, count claims or relative links are wrong"),
        ):
            sub = actions.add_parser(action, help=text)
            sub.add_argument("--root", default=".", help="Repository root (default: .)")
        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "docs_action", None) or "verify"
        root = Path(getattr(args, "root", ".")).resolve()
        as_json = getattr(args, "json", False)

        if action in ("facts", "generate"):
            try:
                tenets_changed = write_tenets_doc(root) if action == "generate" else False
                facts = collect_facts(root)
                changed = write_block(root, facts) if action == "generate" else False
            except FactsError as exc:
                print(f"error: {exc}")
                return 1
            if as_json:
                print(json.dumps({"facts": facts.to_dict(), "changed": changed,
                                  "tenets_changed": tenets_changed}, indent=2))
            else:
                for key, value in facts.to_dict().items():
                    print(f"{key}: {value}")
                if action == "generate":
                    print("docs/TENETS.md " + ("regenerated" if tenets_changed else "already current"))
                    print("README.md facts block " + ("updated" if changed else "already current"))
            return 0

        report = verify_docs(root)
        if as_json:
            print(json.dumps({
                "ok": report.ok,
                "facts": report.facts.to_dict() if report.facts else None,
                "problems": report.problems,
            }, indent=2))
        else:
            for problem in report.problems:
                print(f"FAIL {problem}")
            print("docs verify: " + ("PASS" if report.ok else f"FAIL ({len(report.problems)} problems)"))
        return 0 if report.ok else 1
