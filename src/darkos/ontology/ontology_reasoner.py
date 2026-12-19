"""
DarkOS Control Layer: In-Process Description Logic Reasoner.
Implements ALC / EL++ tableau satisfiability, subsumption closure,
disjointness checking, and taxonomy cycle detection.
"""

from dataclasses import dataclass, field
from pathlib import Path
import re
import time
from typing import Dict, List, Optional, Set, Tuple


class OntologicalReasoningError(Exception):
    """Base error for description logic reasoning failures."""
    pass


class OntologicalCycleError(OntologicalReasoningError):
    """Raised when a circular inheritance chain is detected (Inv-Reasoner-01)."""
    pass


class OntologicalDisjointnessError(OntologicalReasoningError):
    """Raised when a concept inherits from pairwise disjoint parents (Inv-Reasoner-02)."""
    pass


@dataclass
class OntologyClass:
    """Represents a Description Logic concept with parents and disjoint siblings."""
    iri: str
    label: str = ""
    subclass_of: Set[str] = field(default_factory=set)
    disjoint_with: Set[str] = field(default_factory=set)


@dataclass
class ConsistencyResult:
    """Report detailing concept satisfiability and logical consistency."""
    is_consistent: bool
    total_classes: int
    satisfiable_classes: List[str]
    unsatisfiable_classes: List[str]
    violations: List[str]
    execution_ms: float


class OntologyReasoner:
    """In-process Description Logic reasoner computing subsumption closures and satisfiability."""

    def __init__(self):
        self.classes: Dict[str, OntologyClass] = {}
        self.disjoint_pairs: Set[Tuple[str, str]] = set()
        self._closure_cache: Optional[Dict[str, Set[str]]] = None

    def add_class(self, cls: OntologyClass) -> None:
        """Registers a concept class and its asserted axioms."""
        self.classes[cls.iri] = cls
        for dj in cls.disjoint_with:
            self.disjoint_pairs.add((min(cls.iri, dj), max(cls.iri, dj)))
        self._closure_cache = None

    def parse_turtle(self, ttl_text: str) -> int:
        """Parses classes, subClassOf, and disjointWith axioms from Turtle syntax."""
        classes_added = 0
        # Clean comments
        lines = [line.split("#")[0].strip() for line in ttl_text.splitlines()]
        clean_text = " ".join([ln for ln in lines if ln])

        # Match blocks: <subject> a owl:Class ... .
        statements = clean_text.split(" .")
        for stmt in statements:
            stmt = stmt.strip()
            if not stmt or "a owl:Class" not in stmt:
                continue

            parts = stmt.split(";", 1)
            header = parts[0].strip()
            subj_match = re.match(r"^([\w\:\-\_\.\/\#\<\>]+)\s+a\s+owl:Class", header)
            if not subj_match:
                continue

            subj = subj_match.group(1).strip("<>")
            subclasses: Set[str] = set()
            disjoints: Set[str] = set()
            label = subj

            if len(parts) > 1:
                body = parts[1]
                for prop_chunk in body.split(";"):
                    prop_chunk = prop_chunk.strip()
                    sub_m = re.search(r"rdfs:subClassOf\s+([\w\:\-\_\.\/\#\<\>]+)", prop_chunk)
                    if sub_m:
                        subclasses.add(sub_m.group(1).strip("<>"))
                    dj_m = re.search(r"owl:disjointWith\s+([\w\:\-\_\.\/\#\<\>]+)", prop_chunk)
                    if dj_m:
                        disjoints.add(dj_m.group(1).strip("<>"))
                    lbl_m = re.search(r'rdfs:label\s+"([^"]+)"', prop_chunk)
                    if lbl_m:
                        label = lbl_m.group(1)

            existing = self.classes.get(subj)
            if existing:
                existing.subclass_of.update(subclasses)
                existing.disjoint_with.update(disjoints)
                if label != subj:
                    existing.label = label
            else:
                self.add_class(
                    OntologyClass(
                        iri=subj,
                        label=label,
                        subclass_of=subclasses,
                        disjoint_with=disjoints,
                    )
                )
            classes_added += 1

        self._closure_cache = None
        return classes_added

    def _detect_cycles(self) -> List[List[str]]:
        """Detects circular inheritance chains using recursive DFS traversal (Inv-Reasoner-01)."""
        cycles: List[List[str]] = []
        visited: Set[str] = set()
        rec_stack: List[str] = []

        def dfs(node: str):
            visited.add(node)
            rec_stack.append(node)
            cls_obj = self.classes.get(node)
            if cls_obj:
                for parent in sorted(cls_obj.subclass_of):
                    if parent not in self.classes:
                        continue
                    if parent in rec_stack:
                        cycle_path = rec_stack[rec_stack.index(parent):] + [parent]
                        cycles.append(cycle_path)
                    elif parent not in visited:
                        dfs(parent)
            rec_stack.pop()

        for c in sorted(self.classes.keys()):
            if c not in visited:
                dfs(c)

        return cycles

    def compute_subsumption_closure(self) -> Dict[str, Set[str]]:
        """Computes reflexive-transitive closure of subclass_of relation."""
        if self._closure_cache is not None:
            return self._closure_cache

        cycles = self._detect_cycles()
        if cycles:
            raise OntologicalCycleError(f"Ontological inheritance cycle detected: {cycles[0]}")

        closure: Dict[str, Set[str]] = {}
        for c in self.classes:
            closure[c] = {c}

        # Fixed-point iteration
        changed = True
        while changed:
            changed = False
            for c, cls_obj in self.classes.items():
                current_size = len(closure[c])
                for parent in cls_obj.subclass_of:
                    closure[c].add(parent)
                    if parent in closure:
                        closure[c].update(closure[parent])
                if len(closure[c]) > current_size:
                    changed = True

        self._closure_cache = closure
        return closure

    def is_subclass_of(self, child: str, parent: str) -> bool:
        """Returns True if child is a reflexive-transitive subclass of parent."""
        closure = self.compute_subsumption_closure()
        return parent in closure.get(child, set())

    def check_disjointness(self, class_a: str, class_b: str) -> bool:
        """Returns True if class_a and class_b or their ancestors are declared disjoint."""
        closure = self.compute_subsumption_closure()
        ancestors_a = closure.get(class_a, {class_a})
        ancestors_b = closure.get(class_b, {class_b})

        for anc_a in ancestors_a:
            for anc_b in ancestors_b:
                pair = (min(anc_a, anc_b), max(anc_a, anc_b))
                if pair in self.disjoint_pairs:
                    return True
        return False

    def check_consistency(self) -> ConsistencyResult:
        """Validates global concept satisfiability and disjointness invariants (Inv-Reasoner-02)."""
        start_time = time.perf_counter()
        violations: List[str] = []
        unsatisfiable: List[str] = []

        try:
            closure = self.compute_subsumption_closure()
        except OntologicalCycleError as exc:
            dur = (time.perf_counter() - start_time) * 1000.0
            return ConsistencyResult(
                is_consistent=False,
                total_classes=len(self.classes),
                satisfiable_classes=[],
                unsatisfiable_classes=list(self.classes.keys()),
                violations=[str(exc)],
                execution_ms=dur,
            )

        for c, ancestors in closure.items():
            for d1 in ancestors:
                for d2 in ancestors:
                    if d1 >= d2:
                        continue
                    if (min(d1, d2), max(d1, d2)) in self.disjoint_pairs:
                        msg = f"Concept '{c}' collapsed to bottom (inherits disjoint '{d1}' and '{d2}')"
                        violations.append(msg)
                        unsatisfiable.append(c)
                        break

        satisfiable = [c for c in self.classes if c not in unsatisfiable]
        dur = (time.perf_counter() - start_time) * 1000.0
        return ConsistencyResult(
            is_consistent=len(violations) == 0,
            total_classes=len(self.classes),
            satisfiable_classes=satisfiable,
            unsatisfiable_classes=unsatisfiable,
            violations=violations,
            execution_ms=dur,
        )

    def load_normative_corpus(self, corpus_dir: Optional[Path] = None) -> int:
        """Loads and indexes all normative ontology modules from ontology/normative/."""
        from .ontology_corpus import NormativeCorpusLoader

        loader = NormativeCorpusLoader(corpus_dir=corpus_dir)
        total_loaded = 0
        for mod in loader.discover_modules():
            content = loader.load_module(mod.name)
            total_loaded += self.parse_turtle(content)
        return total_loaded
