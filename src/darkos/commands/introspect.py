"""Self-introspection & complexity forecasting command."""

import argparse
import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class IntrospectCommand(BaseCommand):
    """Measures codebase complexity, forecasts behemoths, and enforces Dual-Gate Introspection."""

    @property
    def name(self) -> str:
        return "introspect"

    @property
    def help(self) -> str:
        return "Inspect codebase complexity, forecast behemoths, and enforce Standard 37 gates"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("path", nargs="?", type=Path, default=None, help="Target directory to introspect (defaults to current dir)")
        p.add_argument("--json", action="store_true", help="Output introspection report as JSON")
        p.add_argument("--max-loc", type=int, default=250, help="Maximum logical LOC budget per file (default: 250)")
        p.add_argument(
            "--gate",
            choices=["planning", "action", "audit"],
            default="audit",
            help="Introspection lifecycle gate per Standard 37 (planning, action, audit)",
        )
        p.add_argument("--draft-adr", type=Path, help="Generate draft ADR for the highest-risk file to specified path")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        from ..introspect import (
            ComplexityAnalyzer,
            ComplexityBudget,
            IntrospectionGate,
            IntrospectionReporter,
        )

        target = args.path or (orch.nodes.target_repo if orch else None) or Path.cwd()
        budget = ComplexityBudget(max_file_loc=args.max_loc)
        analyzer = ComplexityAnalyzer(budget=budget)
        gate = IntrospectionGate(args.gate)

        report = analyzer.analyze_directory(target, gate=gate)

        if args.draft_adr and report.files:
            # Pick highest complexity score file
            highest_risk = max(report.files, key=lambda x: x.complexity_score)
            adr_content = IntrospectionReporter.generate_draft_adr(highest_risk)
            args.draft_adr.parent.mkdir(parents=True, exist_ok=True)
            args.draft_adr.write_text(adr_content, encoding="utf-8")
            print(f"📝 Draft ADR written to {args.draft_adr.resolve()}", file=sys.stderr)

        if args.json:
            print(IntrospectionReporter.to_json(report))
        else:
            print(IntrospectionReporter.to_markdown(report))

        if not report.gate_passed:
            print(f"\n❌ [GATE FAILURE] {report.gate_message}", file=sys.stderr)
            return 1

        return 0
