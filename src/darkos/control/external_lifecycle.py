"""
DarkOS Control Layer: External Repository Lifecycle Controller.
Validates end-to-end autonomous lifecycle and enforces CRMA sovereign boundary isolation.
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import re
import time
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple, Union

from ..lang.bridge import RustDarkLangBridge
from .command_policy import DEFAULT_ALLOWED_PROGRAMS, parse_command, run_argv
from .executor import BaseExecutor
from ..ontology.ontology_graph import TypedRDFGraph
from ..ontology.ontology_lifting import ASTSemanticLifter
from ..ontology.ontology_sparql import SPARQLEngine


class CRMAIsolationError(Exception):
    """Raised when an operation attempts lateral writes outside sovereign workspace."""


class LifecycleExecutionError(Exception):
    """Raised when external lifecycle execution fails verification gates."""


@dataclass
class ExternalLifecycleReport:
    """Consolidated report of an external repository lifecycle execution."""
    target_dir: str
    assimilation: Dict[str, Any]
    manifest_check: Dict[str, Any]
    wave_execution: Dict[str, Any]
    semantic_triples_count: int
    crma_isolated: bool
    duration_seconds: float
    violations: List[str] = field(default_factory=list)

    def is_success(self) -> bool:
        return (
            self.assimilation.get("status") == "ASSIMILATED" and self.manifest_check.get("is_valid", False)
            and self.wave_execution.get("failed_steps", 0) == 0 and self.semantic_triples_count > 0 and self.crma_isolated
        )



class ExternalLifecycleRunner:
    """Orchestrates end-to-end lifecycle for external sovereign repositories."""

    def __init__(self, bridge: Optional[RustDarkLangBridge] = None, executor: Optional[BaseExecutor] = None,
                 allow_host_execution: bool = False, allowed_programs: Iterable[str] = DEFAULT_ALLOWED_PROGRAMS) -> None:
        self.bridge = bridge or RustDarkLangBridge()
        self.executor = executor
        self.allow_host_execution = allow_host_execution
        self.allowed_programs = frozenset(allowed_programs)

    def assimilate(self, target_dir: Union[str, Path]) -> Dict[str, Any]:
        """Assimilates external repository context in under 30 seconds (Standard 09)."""
        t0 = time.perf_counter()
        target = Path(target_dir).resolve()
        if not target.is_dir():
            raise FileNotFoundError(f"Target directory does not exist: {target}")

        planning_dir = target / ".planning"
        has_planning = planning_dir.is_dir()
        intent_file = planning_dir / "INTENT.md" if has_planning else None
        project_file = planning_dir / "PROJECT.md" if has_planning else None

        source_files = list(target.glob("src/**/*.py"))
        test_files = list(target.glob("tests/**/*.py")) + list(target.glob("test/**/*.py"))
        elapsed = time.perf_counter() - t0

        return {
            "status": "ASSIMILATED",
            "has_planning": has_planning,
            "has_intent": intent_file.is_file() if intent_file else False,
            "has_project": project_file.is_file() if project_file else False,
            "source_files_count": len(source_files),
            "test_files_count": len(test_files),
            "latency_seconds": round(elapsed, 4),
        }

    def compile_and_verify_manifest(
        self, manifest_path: Union[str, Path]
    ) -> Dict[str, Any]:
        """Statically verifies DarkLang manifest invariants via SMT solver (Standard 32)."""
        mp = Path(manifest_path).resolve()
        if not mp.is_file():
            raise FileNotFoundError(f"Manifest file not found: {mp}")

        if not self.bridge.is_available():
            raise LifecycleExecutionError("DarkLang native compiler bridge unavailable.")

        is_valid, report = self.bridge.check(mp, json_mode=True)
        rep_dict = report if isinstance(report, dict) else {"raw": str(report)}
        return {
            "is_valid": is_valid,
            "passed_invariants": rep_dict.get("passed_invariants", []),
            "errors_count": rep_dict.get("errors_count", 0),
            "diagnostics": rep_dict.get("diagnostics", []),
        }

    def execute_waves(
        self,
        target_dir: Union[str, Path],
        manifest_path: Union[str, Path],
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Policy-checks every manifest step, then runs each without a shell (executor or trusted host)."""
        target = Path(target_dir).resolve()
        mp = Path(manifest_path).resolve()
        manifest_text = mp.read_text(encoding="utf-8")
        commands = re.findall(r'(?:exec|run)\s+"([^"]+)"', manifest_text) or ["pytest tests/ -q"]
        argvs = [parse_command(cmd, self.allowed_programs) for cmd in commands]
        if not dry_run and self.executor is None and not self.allow_host_execution:
            raise LifecycleExecutionError(
                "Refusing to run repository-supplied commands on the host: pass executor=<isolated "
                "BaseExecutor> or allow_host_execution=True for trusted repositories."
            )

        step_results = []
        for cmd, argv in zip(commands, argvs):
            if dry_run:
                step_results.append({"command": cmd, "exit_code": 0, "status": "DRY_RUN"})
                continue
            pythonpath = f"{target / 'src'}:{os.environ.get('PYTHONPATH', '')}"
            code, out, err = run_argv(argv, cwd=target, timeout=30.0, executor=self.executor, extra_env={"PYTHONPATH": pythonpath})
            step_results.append({
                "command": cmd, "exit_code": code, "status": "PASSED" if code == 0 else "FAILED",
                "stdout": out[:500], "stderr": err[:500],
            })

        failed = sum(1 for s in step_results if s["exit_code"] != 0)
        return {
            "total_steps": len(step_results),
            "succeeded_steps": len(step_results) - failed,
            "failed_steps": failed,
            "step_results": step_results,
        }

    def lift_and_query_semantics(
        self, target_dir: Union[str, Path]
    ) -> Tuple[TypedRDFGraph, Dict[str, Any]]:
        """Lifts Python ASTs into DSF-O triples and verifies via SPARQL 1.1 (Standard 17)."""
        target = Path(target_dir).resolve()
        src_dir = target / "src"
        if not src_dir.is_dir():
            src_dir = target

        graph = TypedRDFGraph()
        for py_file in src_dir.glob("**/*.py"):
            ASTSemanticLifter.lift_file(py_file, graph=graph, repo_name=target.name)

        # Run SPARQL query to verify extracted entities
        query = """
        SELECT ?s ?p ?o WHERE {
            ?s <http://www.w3.org/1999/02/22-rdf-syntax-ns#type> ?o .
        }
        """
        res = SPARQLEngine.execute_query(graph, query)
        types_count: Dict[str, int] = {}
        for b in res:
            t_val = str(b["o"].value)
            types_count[t_val] = types_count.get(t_val, 0) + 1

        summary = {
            "total_triples": len(graph),
            "type_instances": types_count,
            "distinct_subjects": len({t.s for t in graph}),
        }
        return graph, summary

    def verify_crma_isolation(
        self, target_dir: Union[str, Path], pre_snapshot: Optional[Set[Path]] = None
    ) -> Tuple[bool, List[str]]:
        """Asserts zero mutations occurred outside the target boundary (Standard 29)."""
        target = Path(target_dir).resolve()
        violations: List[str] = []

        if pre_snapshot is not None:
            parent = target.parent
            post_snapshot = set(parent.glob("**/*"))
            created = post_snapshot - pre_snapshot
            for p in created:
                try:
                    p.resolve().relative_to(target)
                except ValueError:
                    violations.append(str(p))

        return len(violations) == 0, violations

    def run_full_lifecycle(
        self,
        target_dir: Union[str, Path],
        manifest_path: Optional[Union[str, Path]] = None,
        dry_run: bool = False,
    ) -> ExternalLifecycleReport:
        """Executes the full 5-stage autonomous lifecycle with CRMA isolation checks."""
        t0 = time.perf_counter()
        target = Path(target_dir).resolve()
        mp = Path(manifest_path).resolve() if manifest_path else target / "darkir.intent"

        parent = target.parent
        pre_snapshot = set(parent.glob("**/*"))

        # Stage 1: Assimilation
        assim_report = self.assimilate(target)

        # Stage 2: SMT Invariant Solving
        check_report = self.compile_and_verify_manifest(mp)
        if not check_report["is_valid"]:
            raise LifecycleExecutionError(
                f"Manifest failed static invariant verification: {check_report.get('diagnostics')}"
            )

        # Stage 3: Poset Wave Execution
        exec_report = self.execute_waves(target, mp, dry_run=dry_run)
        if exec_report["failed_steps"] > 0:
            raise LifecycleExecutionError(
                f"Step execution failed in external repo: {exec_report['step_results']}"
            )

        # Stage 4: Semantic AST-to-RDF Lifting & SPARQL Query
        _, semantic_summary = self.lift_and_query_semantics(target)

        # Stage 5: CRMA Boundary Isolation Verification
        crma_ok, violations = self.verify_crma_isolation(target, pre_snapshot)
        if not crma_ok:
            raise CRMAIsolationError(
                f"CRMA lateral write violation detected: modified outside boundary: {violations}"
            )

        elapsed = time.perf_counter() - t0
        return ExternalLifecycleReport(
            target_dir=str(target),
            assimilation=assim_report,
            manifest_check=check_report,
            wave_execution=exec_report,
            semantic_triples_count=semantic_summary["total_triples"],
            crma_isolated=crma_ok,
            duration_seconds=round(elapsed, 4),
            violations=violations,
        )
