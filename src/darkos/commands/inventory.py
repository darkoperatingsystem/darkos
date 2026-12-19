"""
DarkOS CLI Command: Unified Ecosystem Inventory & Version Check.
Provides read-only multi-plane inspection across fleet, capabilities, skills, and compliance.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.inventory import InventoryScanner


class InventoryCommand(BaseCommand):
    """Orchestrates zero-write ecosystem asset discovery, inventory, and version checking."""

    @property
    def name(self) -> str:
        return "inventory"

    @property
    def help(self) -> str:
        return "Scan ecosystem, inventory assets, and verify versions (check-only, zero writes)"

    @property
    def aliases(self) -> List[str]:
        return ["scan", "inv", "check"]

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
            help="Root directory or directories to scan",
        )
        p.add_argument(
            "--plane", "-p",
            choices=["fleet", "capabilities", "skills", "hookback", "ontology", "all"],
            default="all",
            help="Filter audit to specific operational plane (default: all)",
        )
        p.add_argument(
            "--strict",
            action="store_true",
            help="Exit with non-zero code if any drift, corruption, or missing compliance is detected",
        )
        p.add_argument(
            "--no-anchors",
            action="store_true",
            help="Skip markdown anchor balance audit in fleet plane",
        )
        p.add_argument(
            "--json",
            action="store_true",
            help="Output raw JSON inventory telemetry",
        )
        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        roots = getattr(args, "root", None)
        plane = getattr(args, "plane", "all")
        check_anchors = not getattr(args, "no_anchors", False)
        is_json = getattr(args, "json", False)
        is_strict = getattr(args, "strict", False)

        report = InventoryScanner.scan(roots=roots, check_anchors=check_anchors, plane=plane)

        if is_json:
            print(json.dumps(report.to_dict(), indent=2))
            if is_strict and (report.has_drift or report.has_errors):
                return 1
            return 0

        # Formatted Tabular Cockpit
        print("⚡" * 40)
        print("🌐 [DARKOS INVENTORY] Multi-Plane Ecosystem Inventory & Version Check")
        print("⚡" * 40)
        print(f"Timestamp: {report.scan_timestamp}")
        print(f"Roots    : {', '.join(report.root_paths)}")
        print("-" * 80)
        print(f"{'Operational Plane':<20} | {'Status':<10} | {'Items':<6} | {'Drift/Issues':<12} | {'Summary'}")
        print("-" * 80)

        plane_labels = {
            "fleet": "Fleet Topology",
            "capabilities": "Capabilities AST",
            "skills": "Agent Skills Vault",
            "hookback": "Hookback Harmony",
            "ontology": "4-Tier Ontology",
        }

        for p_id, p_rep in report.planes.items():
            label = plane_labels.get(p_id, p_id.capitalize())
            badge = "✅ PASS" if p_rep.status in ("PASS", "UP-TO-DATE") else (
                "⚠️ DRIFT" if p_rep.status == "DRIFT" else f"❌ {p_rep.status}"
            )
            summary_txt = ""
            if p_id == "fleet":
                summary_txt = f"{p_rep.items_scanned} nodes classified, {p_rep.drift_count} bad anchors"
            elif p_id == "capabilities":
                summary_txt = f"{p_rep.items_scanned} repos audited, {p_rep.drift_count} drifted"
            elif p_id == "skills":
                summary_txt = f"{p_rep.items_scanned} skills found, {p_rep.details.get('central_vault_count', 0)} in vault"
            elif p_id == "hookback":
                summary_txt = f"{p_rep.items_scanned} ecosystem nodes verified"
            elif p_id == "ontology":
                comp_txt = "compiler ready" if p_rep.details.get("compiler_available") else "compiler offline"
                summary_txt = f"{p_rep.items_scanned} core schemas verified ({comp_txt})"

            print(f"{label:<20} | {badge:<10} | {p_rep.items_scanned:<6} | {p_rep.drift_count:<12} | {summary_txt}")

        print("-" * 80)
        overall_status = "✅ HEALTHY" if report.is_healthy else (
            "⚠️ DRIFT DETECTED" if report.has_drift and not report.has_errors else "❌ ERRORS DETECTED"
        )
        print(f"Overall Ecosystem State: {overall_status}")
        print("⚡" * 40)

        if is_strict and (report.has_drift or report.has_errors):
            return 1
        return 0
