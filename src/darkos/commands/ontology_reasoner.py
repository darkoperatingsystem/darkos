"""
DarkOS CLI: Description Logic Reasoner Command Handler.
Implements 'darkos ontology reasoner' actions (verify, subsumption, predicates).
"""

import argparse
import json
import sys

from ..ontology.ontology_reasoner import OntologyReasoner
from ..ontology.ontology_smt import OntologySMTBridge


def handle_reasoner_command(args: argparse.Namespace) -> int:
    """Executes 'darkos ontology reasoner [verify|subsumption|predicates]'."""
    action = getattr(args, "reasoner_action", None) or "verify"
    json_mode = getattr(args, "json", False)

    reasoner = OntologyReasoner()
    try:
        loaded = reasoner.load_normative_corpus()
    except Exception as exc:
        print(f"❌ Failed to load normative corpus: {exc}", file=sys.stderr)
        return 1

    if action == "verify":
        res = reasoner.check_consistency()
        smt_report = OntologySMTBridge.evaluate_invariants(reasoner)

        if json_mode:
            data = {
                "is_consistent": res.is_consistent,
                "total_classes": res.total_classes,
                "satisfiable_classes": len(res.satisfiable_classes),
                "unsatisfiable_classes": len(res.unsatisfiable_classes),
                "violations": res.violations,
                "execution_ms": res.execution_ms,
                "smt_invariants": {
                    "all_passed": smt_report.all_passed,
                    "passed": smt_report.passed_invariants,
                    "failed": smt_report.failed_invariants,
                },
            }
            print(json.dumps(data, indent=2))
            return 0 if (res.is_consistent and smt_report.all_passed) else 1

        print("🧠 [DarkOS] Description Logic Reasoner Verification")
        print(f"  • Axioms Ingested    : {loaded} class statements")
        print(f"  • Total Concepts     : {res.total_classes}")
        print(f"  • Satisfiable        : {len(res.satisfiable_classes)} (C !≡ ⊥)")
        print(f"  • Unsatisfiable      : {len(res.unsatisfiable_classes)}")
        print(f"  • Reasoner Latency   : {res.execution_ms:.2f} ms")
        print("  • SMT Invariants     :")
        for p in smt_report.passed_invariants:
            print(f"    ✅ {p}")
        for f in smt_report.failed_invariants:
            print(f"    ❌ [{f['id']}] {f['message']}", file=sys.stderr)

        if res.is_consistent and smt_report.all_passed:
            print("🎉 Full logical consistency & SMT satisfiability verified.")
            return 0
        else:
            return 1

    elif action == "subsumption":
        sub = getattr(args, "child", "")
        sup = getattr(args, "parent", "")
        if not sub or not sup:
            print("❌ Both child and parent concepts are required (e.g. 'cco:AutonomousSoftwareAgent' 'bfo:0000001')", file=sys.stderr)
            return 1

        is_sub = reasoner.is_subclass_of(sub, sup)
        is_dj = reasoner.check_disjointness(sub, sup)

        if json_mode:
            print(json.dumps({
                "child": sub,
                "parent": sup,
                "is_subclass": is_sub,
                "is_disjoint": is_dj,
            }, indent=2))
            return 0

        print(f"🔬 Subsumption Query: '{sub}' ⊑ '{sup}'")
        print(f"  • Subsumed   : {'✅ TRUE' if is_sub else '❌ FALSE'}")
        print(f"  • Disjoint   : {'⚠️  DISJOINT' if is_dj else '✅ COMPATIBLE'}")
        return 0

    elif action == "predicates":
        preds = OntologySMTBridge.generate_smt_predicates(reasoner)
        if json_mode:
            print(json.dumps({"predicates": preds}, indent=2))
            return 0

        for line in preds:
            print(line)
        return 0

    print(f"Unknown reasoner action: {action}", file=sys.stderr)
    return 1
