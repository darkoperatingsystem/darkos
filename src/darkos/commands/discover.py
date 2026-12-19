"""System discovery & assimilation planning command."""

import argparse
import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class DiscoverCommand(BaseCommand):
    """Scans and catalogs projects across systems for assimilation and ingestion."""

    @property
    def name(self) -> str:
        return "discover"

    @property
    def help(self) -> str:
        return "Scan and catalog projects across systems for assimilation"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        disc_parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        disc_parser.add_argument("root_path", nargs="?", type=Path, default=None, help="Root directory to scan (defaults to current dir)")
        disc_parser.add_argument("--max-depth", "-d", type=int, default=5, help="Maximum traversal depth (default: 5)")
        disc_parser.add_argument("--output", "-o", type=Path, help="Path to write JSON catalog")
        disc_parser.add_argument("--report", "-r", type=Path, help="Path to write Markdown assimilation report")
        disc_parser.add_argument("--json", action="store_true", help="Print catalog as JSON to stdout")
        disc_parser.add_argument("--no-non-git", action="store_true", help="Exclude non-git code projects")
        disc_parser.add_argument("--exclude", "-e", nargs="*", default=[], help="Additional directories to exclude")
        return disc_parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        from ..discover import DiscoveryReporter, SystemScanner

        scan_root = args.root_path or (orch.nodes.target_repo if orch else None) or args.target_dir or Path.cwd()
        scanner = SystemScanner(
            max_depth=args.max_depth,
            exclude_dirs=args.exclude,
            include_non_git=not args.no_non_git,
        )
        print(f"🧭 Scanning {scan_root} (depth: {args.max_depth})...", file=sys.stderr)
        report = scanner.scan(scan_root)

        if args.output:
            json_data = DiscoveryReporter.to_json(report)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json_data, encoding="utf-8")
            print(f"✅ Wrote JSON catalog to {args.output}", file=sys.stderr)

        if args.report:
            md_data = DiscoveryReporter.to_markdown(report)
            args.report.parent.mkdir(parents=True, exist_ok=True)
            args.report.write_text(md_data, encoding="utf-8")
            print(f"✅ Wrote Markdown report to {args.report}", file=sys.stderr)

        if args.json:
            print(DiscoveryReporter.to_json(report))
        elif not args.output and not args.report:
            print(DiscoveryReporter.to_markdown(report))
        return 0
