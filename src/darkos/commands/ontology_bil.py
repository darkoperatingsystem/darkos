"""
DarkOS CLI Handler: Tier 20 Bounded Invariant Logic (bil) & Common Logic (clif2OntoLogic).
"""

import argparse
import json
import sys
from typing import Any

from ..control.bil_bridge import BilLogicBridge


def register_bil_subparser(sub_actions: Any) -> None:
    """Registers the `darkos ontology bil` subcommand parser."""
    bil_p = sub_actions.add_parser(
        "bil",
        help="Bounded Invariant Logic (bil/bilz) verification and CLIF-to-OntoLogic translation",
    )
    bil_sub = bil_p.add_subparsers(dest="bil_action", help="BIL action (status, check, translate)")

    st_p = bil_sub.add_parser("status", help="Display Tier 20 bil and clif2OntoLogic substrate status")
    st_p.add_argument("--json", action="store_true", help="Output status as JSON")

    chk_p = bil_sub.add_parser("check", help="Verify a Bounded Invariant Logic specification")
    chk_p.add_argument("spec", help="Path to BIL file or inline BIL formula")
    chk_p.add_argument("--bound", type=int, default=16, help="Maximum domain bound (default: 16)")
    chk_p.add_argument("--json", action="store_true", help="Output verification result as JSON")

    tr_p = bil_sub.add_parser("translate", help="Translate Common Logic (.clif) into OntoLogic (.logic)")
    tr_p.add_argument("clif_input", help="Path to .clif file or inline CLIF expression")
    tr_p.add_argument("--output", "-o", default=None, help="Optional output .logic file path")
    tr_p.add_argument("--json", action="store_true", help="Output translation result as JSON")


def handle_bil_command(args: argparse.Namespace) -> int:
    """Executes `darkos ontology bil [status|check|translate]`."""
    action = getattr(args, "bil_action", None) or "status"

    if action == "status":
        status = BilLogicBridge.get_status()
        if getattr(args, "json", False):
            print(json.dumps(status, indent=2))
            return 0
        print("🧮 [DarkOS] Tier 20 Bounded Invariant Logic & CLIF Translator Status")
        print(f"  • Verifier Role IRI      : {status.get('verifier_role_iri', 'N/A')}")
        print(f"  • Active Verifier        : {status.get('active_verifier') or 'None'}")
        print(f"  • Translator Role IRI    : {status.get('translator_role_iri', 'N/A')}")
        print(f"  • Active Translator      : {status.get('active_translator') or 'None'}")
        print(f"  • bil Checkout           : {'✅ PRESENT' if status['bil_checkout_present'] else '⚠️ MISSING'} ({status['bil_path']})")
        print(f"  • clif2OntoLogic Checkout: {'✅ PRESENT' if status['clif2ontologic_present'] else '⚠️ MISSING'} ({status['clif2ontologic_path']})")
        return 0

    if action == "check":
        res = BilLogicBridge.check_invariants(args.spec, max_bound=getattr(args, "bound", 16))
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["valid"] else 1
        if res["valid"]:
            print(f"✅ [BIL] Specification verified (bound={res['max_bound']}, invariants={res['invariants_count']})")
            return 0
        print(f"❌ [BIL] Specification failed verification: {res['errors']}", file=sys.stderr)
        return 1

    if action == "translate":
        res = BilLogicBridge.translate_clif_to_ontologic(
            args.clif_input,
            output_path=getattr(args, "output", None),
        )
        if getattr(args, "json", False):
            print(json.dumps(res, indent=2))
            return 0 if res["success"] else 1
        if res["success"]:
            print(res["logic_output"].rstrip())
            return 0
        print(f"❌ [clif2OntoLogic] Translation failed: {res.get('error')}", file=sys.stderr)
        return 1

    print(f"Unknown bil action: {action}", file=sys.stderr)
    return 1
