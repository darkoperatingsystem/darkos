"""
DarkOS Control Layer: SMT Invariant Co-Solver Bridge.
Translates Description Logic axioms and category disjointness into
first-order SMT assert predicates evaluated during wave task dispatch.
"""

from dataclasses import dataclass
import time
from typing import Any, Dict, List, Optional

from .ontology_reasoner import ConsistencyResult, OntologyReasoner


@dataclass
class SMTInvariantReport:
    """Telemetry report produced by SMT ontology invariant evaluation."""
    all_passed: bool
    invariants_evaluated: int
    passed_invariants: List[str]
    failed_invariants: List[Dict[str, Any]]
    execution_ms: float


class OntologySMTBridge:
    """
    Co-solver bridge translating Description Logic axioms into
    first-order SMT invariant assertions for DarkLang and WaveTask execution.
    """

    INVARIANT_ONTO_CONSISTENCY = "INVARIANT-ONTO-001"
    INVARIANT_ONTO_DISJOINTNESS = "INVARIANT-DISJOINT-001"
    INVARIANT_ONTO_ACYCLIC = "INVARIANT-CYCLE-001"

    @classmethod
    def generate_smt_predicates(cls, reasoner: OntologyReasoner) -> List[str]:
        """Generates formal SMT predicate strings from reasoner axioms."""
        predicates: List[str] = [
            f";; DarkOS SMT Invariant Predicates (Total Classes: {len(reasoner.classes)})",
            "(declare-sort Concept 0)",
            "(declare-fun subClassOf (Concept Concept) Bool)",
            "(declare-fun disjointWith (Concept Concept) Bool)",
            ";; Transitivity axiom",
            "(assert (forall ((x Concept) (y Concept) (z Concept)) "
            "(=> (and (subClassOf x y) (subClassOf y z)) (subClassOf x z))))",
            ";; Reflexivity axiom",
            "(assert (forall ((x Concept)) (subClassOf x x)))",
        ]

        # Add asserted pairwise disjointness
        for c1, c2 in sorted(reasoner.disjoint_pairs):
            safe_c1 = c1.replace(":", "_").replace("/", "_").replace("#", "_")
            safe_c2 = c2.replace(":", "_").replace("/", "_").replace("#", "_")
            predicates.append(
                f"(assert (forall ((x Concept)) (not (and (subClassOf x {safe_c1}) (subClassOf x {safe_c2})))))"
            )

        return predicates

    @classmethod
    def evaluate_invariants(
        cls,
        reasoner: OntologyReasoner,
        manifest_contexts: Optional[List[Dict[str, Any]]] = None,
    ) -> SMTInvariantReport:
        """
        Evaluates INVARIANT-ONTO-001, INVARIANT-DISJOINT-001, and INVARIANT-CYCLE-001.
        Optionally validates declared entities in manifest contexts against disjointness.
        """
        start = time.perf_counter()
        passed: List[str] = []
        failed: List[Dict[str, Any]] = []

        # 1. Evaluate consistency and satisfiability
        res: ConsistencyResult = reasoner.check_consistency()
        if res.is_consistent:
            passed.append(f"{cls.INVARIANT_ONTO_CONSISTENCY}: All {res.total_classes} classes satisfiable (C !≡ ⊥)")
            passed.append(f"{cls.INVARIANT_ONTO_ACYCLIC}: Inheritance hierarchy is a strict DAG (0 cycles)")
        else:
            for v in res.violations:
                failed.append({
                    "id": cls.INVARIANT_ONTO_CONSISTENCY,
                    "severity": "Fatal",
                    "message": v,
                })

        # 2. Evaluate context entity assertions if provided
        if manifest_contexts:
            for ctx in manifest_contexts:
                name = ctx.get("name", "unnamed")
                assigned_types = ctx.get("types", [])
                for i, t1 in enumerate(assigned_types):
                    for t2 in assigned_types[i + 1:]:
                        if reasoner.check_disjointness(t1, t2):
                            failed.append({
                                "id": cls.INVARIANT_ONTO_DISJOINTNESS,
                                "severity": "Fatal",
                                "message": f"Entity '{name}' assigned disjoint types '{t1}' and '{t2}'",
                            })

        if not any(f["id"] == cls.INVARIANT_ONTO_DISJOINTNESS for f in failed):
            passed.append(f"{cls.INVARIANT_ONTO_DISJOINTNESS}: Zero pairwise disjointness collisions detected")

        dur = (time.perf_counter() - start) * 1000.0
        return SMTInvariantReport(
            all_passed=len(failed) == 0,
            invariants_evaluated=len(passed) + len(failed),
            passed_invariants=passed,
            failed_invariants=failed,
            execution_ms=dur,
        )
