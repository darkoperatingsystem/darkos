"""CLI subparser and handler for 'darkos fleet converge' (Milestone 61)."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Any

from ..fleet.converge import FleetConvergenceRunner
from ..fleet.models import FleetConvergenceConfig


def register_fleet_converge_subparser(sub: Any) -> Any:
    """Registers the 'converge' subcommand parser under 'darkos fleet'."""
    p = sub.add_parser(
        "converge",
        help="Execute end-to-end admitted fleet ingestion & knowledge convergence",
    )
    p.add_argument(
        "--source",
        "-s",
        type=Path,
        default=None,
        help="Source quarantine directory with candidate repositories",
    )
    p.add_argument(
        "--admitted-dir",
        "-a",
        type=Path,
        default=None,
        help="Target quarantine admission directory for domain partitions",
    )
    p.add_argument(
        "--manifest",
        "-m",
        type=Path,
        default=None,
        help="Path for generated admitted fleet manifest",
    )
    p.add_argument(
        "--db",
        type=Path,
        default=None,
        help="Target sensory graph SQLite database destination",
    )
    p.add_argument(
        "--vault-dir",
        "-v",
        type=Path,
        default=None,
        help="Canonical skills vault directory destination",
    )
    p.add_argument(
        "--report",
        "-r",
        type=Path,
        default=Path("docs/reports/FLEET_CONVERGENCE_REPORT.md"),
        help="Path to emit the Markdown convergence dossier",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview convergence lifecycle without disk or database mutations",
    )
    p.add_argument(
        "--json",
        action="store_true",
        help="Output convergence telemetry in JSON format",
    )
    return p


def execute_fleet_converge(args: argparse.Namespace) -> int:
    """Executes the closed-loop fleet convergence pipeline."""
    home = Path.home()
    source_dir = getattr(args, "source", None) or (home / ".cache/darkos/quarantine/bsommers")
    admitted_dir = getattr(args, "admitted_dir", None) or (home / ".cache/darkos/quarantine/admitted")
    manifest_path = getattr(args, "manifest", None) or (admitted_dir / "admitted_fleet.json")
    db_path = getattr(args, "db", None) or (home / ".cache/darkos/feed/sensory_graph.db")
    vault_dir = getattr(args, "vault_dir", None) or (Path.cwd().parent / "central_skills/skills")
    report_path = getattr(args, "report", None)
    dry_run = getattr(args, "dry_run", False)

    config = FleetConvergenceConfig(
        source_dir=Path(source_dir).resolve(),
        admitted_dir=Path(admitted_dir).resolve(),
        manifest_path=Path(manifest_path).resolve(),
        db_path=Path(db_path).resolve(),
        vault_dir=Path(vault_dir).resolve(),
        report_path=Path(report_path).resolve() if report_path else None,
        dry_run=dry_run,
    )

    try:
        runner = FleetConvergenceRunner(config)
        if not getattr(args, "json", False):
            print("🚀 Launching DarkOS Fleet Convergence Pipeline...")
            print(f"   Source:      {config.source_dir}")
            print(f"   Admitted:    {config.admitted_dir}")
            print(f"   Manifest:    {config.manifest_path}")
            print(f"   Sensory DB:  {config.db_path}")
            print(f"   Skills Vault:{config.vault_dir} {'(DRY RUN)' if dry_run else ''}")

        report = runner.run()

        if getattr(args, "json", False):
            print(report.to_json(indent=2))
        else:
            print("✨ Fleet Convergence Complete:")
            print(f"   Total Repos:     {report.total_admitted}")
            print(f"   Domains:         {len(report.domain_distribution)}")
            print(f"   Symbols:         {report.total_symbols_indexed}")
            print(f"   Graph Nodes:     {report.graph_nodes_count}")
            print(f"   Graph Edges:     {report.graph_edges_count}")
            print(f"   Skills Found:    {report.skills_discovered}")
            print(f"   Skills Vaulted:  {report.skills_harmonized}")
            print(f"   Duration:        {report.duration_seconds:.2f}s")
            if config.report_path and not dry_run:
                print(f"   Dossier:         {config.report_path}")

        return 0
    except Exception as e:
        print(f"❌ Error during fleet convergence: {e}", file=sys.stderr)
        return 1
