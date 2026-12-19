"""Seed collective intelligence command utilizing in-process darkos.seed engine."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class SeedCommand(BaseCommand):
    """Injects collective synergy anchors using native in-process engine."""

    @property
    def name(self) -> str:
        return "seed"

    @property
    def help(self) -> str:
        return "Inject collective synergy anchors via native seed engine"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        p.add_argument("path", nargs="?", type=Path, default=None, help="Target repository (optional)")
        p.add_argument("--block-id", "-b", help="Specific anchor block ID to inject")
        p.add_argument("--verify", "-v", action="store_true", help="Verify anchor consistency across markdown files")
        p.add_argument("--index", action="store_true", help="Seed master collective index into docs/COLLECTIVE_INDEX.md")
        p.add_argument("--json", action="store_true", help="Output results formatted as JSON")
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        target = (args.path or args.target_dir or Path.cwd()).resolve()

        from ..seed.synchronizer import CollectiveSyncEngine

        try:
            engine = CollectiveSyncEngine()

            if args.verify:
                ver_results = engine.verify_repository(target)
                if args.json:
                    print(json.dumps([
                        {"file": r.target_file, "valid": r.is_valid, "anchors": r.balanced_anchors_count, "errors": r.errors}
                        for r in ver_results
                    ], indent=2))
                else:
                    invalid = [r for r in ver_results if not r.is_valid]
                    print(f"🔍 Verified {len(ver_results)} files with anchors in {target.name}")
                    if invalid:
                        for inv in invalid:
                            print(f"❌ {inv.target_file}: {'; '.join(inv.errors)}")
                        return 1
                    print("✅ All markdown block anchors balanced and valid.")
                return 0

            if args.index:
                idx_res = engine.seed_master_index(target)
                print(f"✅ Master index [{idx_res.action.value}]: {idx_res.target_file}")
                return 0 if idx_res.success else 1

            results = engine.inject_repository(target, block_id=args.block_id or "ecosystem-synergy")
            if args.json:
                print(json.dumps([
                    {"file": r.target_file, "block_id": r.block_id, "action": r.action.value, "success": r.success}
                    for r in results
                ], indent=2))
            else:
                for res in results:
                    print(f"✅ [{res.action.value}] {res.block_id} -> {res.target_file}")

            return 0 if all(r.success for r in results) else 1
        except Exception as e:
            print(f"❌ Error during collective seeding: {e}", file=sys.stderr)
            return 1
