"""
DarkOS CLI Command: Unified Ecosystem Refresh & Multi-Plane Synchronization.
Coordinates two-phase transactional synchronization across fleet, capabilities, skills, and hooks.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.refresh import EcosystemRefresher


class RefreshCommand(BaseCommand):
    """Orchestrates two-phase transactional ecosystem synchronization across all factory planes."""

    @property
    def name(self) -> str:
        return "refresh"

    @property
    def help(self) -> str:
        return "Execute two-phase transactional ecosystem refresh and synchronization"

    @property
    def aliases(self) -> List[str]:
        return ["sync-all", "ref"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )
        p.add_argument(
            "--root", "-r",
            type=Path,
            action="append",
            default=None,
            help="Root directory or directories to synchronize",
        )
        p.add_argument(
            "--plane", "-p",
            choices=["fleet", "capabilities", "skills", "hookback", "all"],
            default="all",
            help="Target specific operational plane to refresh (default: all)",
        )
        p.add_argument(
            "--dry-run",
            action="store_true",
            help="Simulate full ecosystem refresh without writing any files",
        )
        p.add_argument(
            "--skip-dirty",
            action="store_true",
            default=True,
            help="Skip repositories with uncommitted changes (default: True)",
        )
        p.add_argument(
            "--force-dirty", "--no-skip-dirty",
            dest="skip_dirty",
            action="store_false",
            help="Force synchronization on dirty repositories",
        )
        p.add_argument(
            "--require-clean",
            action="store_true",
            help="Abort entire refresh if any target repository is dirty",
        )
        p.add_argument(
            "--no-locks",
            dest="use_locks",
            action="store_false",
            default=True,
            help="Disable per-node file locking during refresh",
        )
        p.add_argument(
            "--lock-timeout",
            type=float,
            default=5.0,
            help="Lock acquisition timeout in seconds (default: 5.0)",
        )
        p.add_argument(
            "--json",
            action="store_true",
            help="Output raw JSON refresh telemetry",
        )
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        roots = getattr(args, "root", None)
        plane = getattr(args, "plane", "all")
        dry_run = getattr(args, "dry_run", False)
        skip_dirty = getattr(args, "skip_dirty", True)
        require_clean = getattr(args, "require_clean", False)
        use_locks = getattr(args, "use_locks", True)
        lock_timeout = getattr(args, "lock_timeout", 5.0)
        is_json = getattr(args, "json", False)

        report = EcosystemRefresher.refresh(
            roots=roots,
            dry_run=dry_run,
            skip_dirty=skip_dirty,
            require_clean=require_clean,
            use_locks=use_locks,
            lock_timeout=lock_timeout,
            plane=plane,
        )

        if is_json:
            print(json.dumps(report.to_dict(), indent=2))
            return 0 if report.success else 1

        mode_str = "(DRY-RUN)" if dry_run else "(LIVE REFRESH)"
        print("⚡" * 40)
        print(f"🔄 [DARKOS REFRESH] {mode_str} Multi-Plane Ecosystem Synchronization")
        print("⚡" * 40)
        print(f"Phases Run : {', '.join(report.phases_executed)}")
        print(f"Dry Run    : {report.dry_run}")
        print(f"Success    : {'✅ YES' if report.success else '❌ FAILED'}")

        if report.fleet_result:
            print("\n📦 [Plane 1: Fleet Synchronization]")
            fl = report.fleet_result
            print(f"  • Nodes Synced      : {fl.get('nodes_synced', 0)}")
            print(f"  • Scripts Updated   : {fl.get('scripts_updated', 0)}")
            print(f"  • Standards Updated : {fl.get('standards_updated', 0)}")
            print(f"  • Anchors Injected  : {fl.get('anchors_injected', 0)}")
            if fl.get("skipped_dirty"):
                print(f"  • Dirty Skipped     : {len(fl['skipped_dirty'])} nodes")

        if report.capabilities_result:
            print("\n🧩 [Plane 2: Capabilities Reconciliation]")
            cap = report.capabilities_result
            print(f"  • Total Repos       : {cap.get('total_repositories', 0)}")
            print(f"  • Reconciled/Sync'd : {cap.get('reconciled_count', 0)}")

        if report.skills_result:
            print("\n🌐 [Plane 3: Agent Skills Harvesting]")
            sk = report.skills_result
            print(f"  • Central Vault     : {sk.get('target_dir', 'N/A')}")
            print(f"  • Harvest Status    : {'✅ Complete' if sk.get('success') else '❌ Failed'}")

        if report.hookback_result:
            print("\n🔗 [Plane 4: Closed-Loop Hookback]")
            hk = report.hookback_result
            print(f"  • Mode              : {hk.get('mode', 'N/A')}")
            print(f"  • Hookback Status   : {'✅ Synchronized' if hk.get('success') else '❌ Failed'}")

        if report.errors:
            print("\n⚠️  [Encountered Warnings / Errors]")
            for err in report.errors:
                print(f"  • {err}")

        print("\n" + "⚡" * 40)
        return 0 if report.success else 1
