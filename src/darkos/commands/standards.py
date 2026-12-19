"""Standards registry inspection command."""

import argparse
import json
from typing import Any, Optional

from ..standards_registry import StandardsRegistry
from .base import BaseCommand


class StandardsCommand(BaseCommand):
    """Lists and inspects codified Dark Software Factory standards."""

    @property
    def name(self) -> str:
        return "standards"

    @property
    def help(self) -> str:
        return "List codified Dark Factory standards"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("--json", action="store_true", help="Output standards list as JSON")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        standards_dir = None
        if orch and orch.nodes.factory_instructions:
            standards_dir = orch.nodes.factory_instructions / "standards"
        stds = StandardsRegistry.load_standards(standards_dir)

        if args.json:
            out = [
                {
                    "number": s.number,
                    "title": s.title,
                    "status": s.status,
                    "tier": s.tier,
                    "summary": s.summary,
                }
                for s in stds
            ]
            print(json.dumps(out, indent=2))
            return 0

        print("🏛️ Codified Dark Software Factory Standards:")
        print("──────────────────────────────────────────────────────────────────────────────")
        for s in stds:
            print(f"[{s.number:02d}] {s.title} ({s.tier}) - {s.status}")
            print(f"     \"{s.summary}\"")
        print("──────────────────────────────────────────────────────────────────────────────")
        print(f"Total Standards: {len(stds)}")
        return 0
