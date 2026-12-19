"""
DarkOS CLI: Ontological Semantic Firewall Command Handler.
Implements 'darkos ontology firewall' actions (validate, repair).
"""

import argparse
import json
import sys

from ..ontology.ontology import OntoFireBridge


def handle_firewall_command(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology firewall' actions."""
    target = getattr(args, "target", "planning/factory.config.json")
    shape = getattr(args, "shape", None)
    ontology = getattr(args, "ontology", None)
    repair_mode = getattr(args, "repair", False)
    in_place = getattr(args, "in_place", False)
    fail_on_warning = getattr(args, "fail_on_warning", False)
    json_mode = getattr(args, "json", False)

    if repair_mode:
        res = OntoFireBridge.repair_payload(
            payload_path=target,
            in_place=in_place,
            shape_path=shape,
            ontology_path=ontology,
        )
        if json_mode:
            print(json.dumps(res, indent=2))
            return 0 if res.get("success", False) else 1

        if res.get("success", False):
            print(f"🔧 [DarkOS Firewall] Auto-repair completed for: {target}")
            if res.get("output"):
                print(res["output"])
            return 0
        else:
            print(f"❌ [DarkOS Firewall] Repair failed for: {target}", file=sys.stderr)
            if res.get("error"):
                print(f"   {res['error']}", file=sys.stderr)
            return 1

    report = OntoFireBridge.validate_payload(
        payload_or_path=target,
        shape_path=shape,
        ontology_path=ontology,
        fail_on_warning=fail_on_warning,
    )

    if json_mode:
        print(json.dumps(report, indent=2))
        return 0 if report.get("is_valid", False) else 1

    print("🛡️  [DarkOS] Ontological Semantic Firewall Gate")
    print(f"  • Target               : {target}")
    if shape:
        print(f"  • Custom Shape         : {shape}")
    if ontology:
        print(f"  • Custom Ontology      : {ontology}")
    is_valid = report.get("is_valid", False)
    vio_count = report.get("violations_count", 0)
    dur = report.get("duration_ms", 0.0)

    if is_valid:
        print(f"  • Status               : ✅ CONFORMS (0 violations, {dur:.2f}ms)")
        return 0
    else:
        print(f"  • Status               : ❌ REJECTED ({vio_count} violation(s), {dur:.2f}ms)", file=sys.stderr)
        for v in report.get("violations", []):
            claim = v.get("claim", "Semantic violation")
            rule = v.get("failed_rule", "SHACL")
            print(f"    - [{rule}] {claim}", file=sys.stderr)
        return 1
