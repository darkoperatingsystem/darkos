"""
DarkOS CLI: Product Domain Ontology Proposal Handler.
Implements 'darkos ontology propose'.
"""

import argparse
import json
from pathlib import Path
import sys

from ..ontology.product_ontology import propose_product_ontology


def handle_propose_action(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology propose'."""
    target_dir = Path(getattr(args, "target_dir", ".") or ".").resolve()
    if not target_dir.is_dir():
        msg = f"Target directory not found: {target_dir}"
        if getattr(args, "json", False):
            print(json.dumps({"error": msg}, indent=2))
        else:
            print(f"❌ {msg}", file=sys.stderr)
        return 1

    dry_run = bool(getattr(args, "dry_run", False))
    result = propose_product_ontology(target_dir, write=not dry_run)

    consistent = bool(result["consistency"]["is_consistent"])
    lint_res = result.get("ontologic_lint")
    lint_ok = True if lint_res is None else bool(lint_res.get("success", False))
    ok = consistent and lint_ok

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2))
        return 0 if ok else 1

    mode_label = "[DRY-RUN]" if dry_run else "[WRITTEN]"
    print(f"🏛️  [DarkOS] Product Domain Ontology Proposal {mode_label}")
    print(f"  • Product    : {result['product_name']}")
    print(f"  • Repo       : {result['repo']}")
    print(f"  • Classes    : {result['classes_count']}")
    print(f"  • Relations  : {result['relations_count']}")
    print(f"  • Consistent : {'✅ YES' if consistent else '❌ NO'} ({result['consistency']['total_classes']} classes)")
    if result["files_written"]:
        for fpath in result["files_written"]:
            print(f"  • Emitted    : {fpath}")
    if lint_res is not None:
        mark = "✅ PASSED" if lint_ok else "❌ FAILED"
        print(f"  • OntoLogic  : {mark}")
    return 0 if ok else 1
