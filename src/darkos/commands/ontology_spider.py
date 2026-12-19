"""
DarkOS CLI: Ontology Spider & Status Handlers.
Implements 'darkos ontology status' and 'darkos ontology spider'.
"""

import argparse
import json
from pathlib import Path
from typing import Any

from ..ontology.ontology import OntologySpider, OntoFireBridge


def handle_status_action(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology status'."""
    root = Path.cwd()
    onto_dir = root / "ontology"

    files_found = [f.name for f in sorted(onto_dir.iterdir()) if f.is_file()] if onto_dir.is_dir() else []
    normative_dir = onto_dir / "normative"
    normative_count = len(list(normative_dir.glob("*.ttl"))) if normative_dir.is_dir() else 0

    compiler_bin = OntologySpider.get_ontologic_binary()
    ontofire_bin = OntoFireBridge.get_ontofire_binary()
    shapes_dir = OntoFireBridge.get_shapes_dir()
    telemetry = {
        "ontology_directory": str(onto_dir),
        "directory_exists": onto_dir.is_dir(),
        "files_count": len(files_found),
        "normative_modules_count": normative_count,
        "files": files_found,
        "ontologic_compiler": str(compiler_bin) if compiler_bin else "not found",
        "ontofire_engine": str(ontofire_bin) if ontofire_bin else "not found",
        "shapes_directory": str(shapes_dir) if shapes_dir else "not found",
        "tiers": {
            "tier1_bfo": (onto_dir / "tier1_bfo_2020.ttl").is_file() and (onto_dir / "bfo_2020.logic").is_file(),
            "tier2_cco": (onto_dir / "tier2_cco_midlevel.ttl").is_file() and (onto_dir / "cco_core.logic").is_file(),
            "tier3_dsf": (onto_dir / "tier3_factory_domain.ttl").is_file() and (onto_dir / "factory_domain.logic").is_file(),
            "normative_corpus": normative_count >= 12,
        },
    }

    if getattr(args, "json", False):
        print(json.dumps(telemetry, indent=2))
        return 0

    print("🏛️  [DarkOS] 4-Tier Realist Ontological Framework Status")
    print(f"  • Ontology Directory   : {telemetry['ontology_directory']}")
    print(f"  • Core Files           : {telemetry['files_count']}")
    print(f"  • Normative Modules    : {telemetry['normative_modules_count']}")
    print(f"  • OntoLogic Compiler   : {telemetry['ontologic_compiler']}")
    print(f"  • Ontological Firewall : {telemetry['ontofire_engine']}")
    print("  • Tier Verification:")
    for tier_name, status in telemetry["tiers"].items():
        mark = "✅" if status else "❌"
        print(f"    - {tier_name:<18} : {mark} {'READY' if status else 'MISSING'}")
    return 0


def handle_spider_action(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology spider'."""
    roots = getattr(args, "root", None)
    max_depth = getattr(args, "max_depth", 3)
    dry_run = getattr(args, "dry_run", False)

    res = OntologySpider.spider_fleet(roots=roots, max_depth=max_depth, dry_run=dry_run)

    if getattr(args, "json", False):
        print(json.dumps({
            "nodes_discovered": res.nodes_discovered,
            "nodes_spidered": res.nodes_spidered,
            "schemas_generated": res.schemas_generated,
            "errors": res.errors,
            "records": res.spider_records,
            "dry_run": res.dry_run,
        }, indent=2))
        return 0 if not res.errors else 1

    print("🕷️  [DarkOS] Component Fleet Ontology Spider Report")
    print(f"  • Mode                 : {'[DRY-RUN]' if res.dry_run else '[APPLIED]'}")
    print(f"  • Nodes Discovered     : {res.nodes_discovered}")
    print(f"  • Nodes Spidered       : {res.nodes_spidered}")
    print(f"  • Schemas Generated    : {res.schemas_generated}")
    if res.errors:
        print(f"  • Errors ({len(res.errors)}):")
        for err in res.errors:
            print(f"    ⚠️  {err}")
    else:
        print("  • Status               : ✅ Complete convergence across component fleet.")
    return 0 if not res.errors else 1
