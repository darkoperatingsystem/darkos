"""
DarkOS Control Layer: Phase 2 Planner Node & Disjoint File-Scoped Task DAG.
Decomposes a SpecDocument into a DAG of disjoint, file-scoped TaskNode items
enforcing Standard 31 (<= 250 LOC/module) and test immutability boundaries.
"""

from dataclasses import dataclass, field
import hashlib
import json
import os
import re
from typing import Any, Dict, List, Optional, Set, Tuple

from .llm import extract_balanced_json
from .synthesizer import is_protected_test_path

MAX_MODULE_LOC = 250
_REQ_PREFIX_RE = re.compile(r"^(?:\[?(REQ-\d+)\]?[:\s-]+)(.+)$", re.IGNORECASE)
_REQ_ID_RE = re.compile(r"^REQ-\d+$", re.IGNORECASE)


def _norm_rel(path: str) -> str:
    """Normalizes a relative path using forward slashes for disjointness checks."""
    return os.path.normpath(path.strip()).replace("\\", "/")


def _req_entries(spec: Any) -> List[Tuple[str, str]]:
    """Extracts deterministic (REQ-NNN, text) pairs from SpecDocument criteria."""
    raw = getattr(spec, "acceptance_criteria", None) or getattr(spec, "requirements", None) or []
    entries: List[Tuple[str, str]] = []
    for idx, item in enumerate(raw, start=1):
        rid = item.get("req_id") if isinstance(item, dict) else getattr(item, "req_id", None)
        txt = str(item.get("text", "") if isinstance(item, dict) else getattr(item, "text", item)).strip()
        m = None if rid else _REQ_PREFIX_RE.match(txt)
        entries.append((str(rid).strip().upper() if rid else (m.group(1).upper() if m else f"REQ-{idx:03d}"), m.group(2).strip() if m else txt))
    return entries


@dataclass(frozen=True)
class TaskNode:
    """Single unit of work scoped to disjoint owned files."""

    task_id: str
    title: str
    acceptance_criteria_refs: List[int] = field(default_factory=list)
    owned_files: Set[str] = field(default_factory=set)
    read_only_files: Set[str] = field(default_factory=set)
    depends_on: List[str] = field(default_factory=list)
    estimated_loc: int = 120
    req_ids: Tuple[str, ...] = ()
    decomp_depth: int = 0  # times this task's lineage was split after a worker failure (B3.3)
    constraints: Tuple[str, ...] = ()  # operator steering texts bound to this task's REQs (B3.4)


@dataclass
class TaskDAG:
    """Directed acyclic graph of TaskNodes scheduled in topological waves."""

    spec_hash: str
    nodes: Dict[str, TaskNode] = field(default_factory=dict)
    plan_rev: int = 1
    parent_rev: Optional[int] = None  # rev this one amends; None for the planner's original
    reason: str = ""

    def _compute_waves(self) -> Tuple[List[List[TaskNode]], List[str]]:
        """Computes topological waves via Kahn's algorithm and collects graph errors."""
        errors: List[str] = []
        in_degree: Dict[str, int] = {tid: 0 for tid in self.nodes}
        dependents: Dict[str, List[str]] = {tid: [] for tid in self.nodes}

        for tid, node in self.nodes.items():
            for dep in node.depends_on:
                if dep not in self.nodes:
                    errors.append(f"Task '{tid}' depends on unknown task '{dep}'.")
                    continue
                if dep == tid:
                    errors.append(f"Task '{tid}' cannot depend on itself.")
                    continue
                in_degree[tid] += 1
                dependents[dep].append(tid)

        ready = sorted(tid for tid, deg in in_degree.items() if deg == 0)
        waves: List[List[TaskNode]] = []
        visited = 0

        while ready:
            wave_nodes = [self.nodes[tid] for tid in ready]
            waves.append(wave_nodes)
            visited += len(ready)
            next_ready: List[str] = []
            for tid in ready:
                for dep_tid in dependents[tid]:
                    in_degree[dep_tid] -= 1
                    if in_degree[dep_tid] == 0:
                        next_ready.append(dep_tid)
            ready = sorted(next_ready)

        if visited < len(self.nodes):
            cyclic = sorted(tid for tid, deg in in_degree.items() if deg > 0)
            errors.append(f"Cycle detected in TaskDAG involving tasks: {', '.join(cyclic)}.")

        return waves, errors

    def topological_waves(self) -> List[List[TaskNode]]:
        """Returns tasks grouped into parallelizable topological execution waves."""
        waves, errors = self._compute_waves()
        if errors:
            raise ValueError("; ".join(errors))
        return waves

    def validate_disjoint_waves(self) -> List[str]:
        """
        Validates all DAG invariants:
        (a) Acyclic via Kahn's algorithm,
        (b) Same-wave owned_files disjointness,
        (c) No owned_files matching is_protected_test_path,
        (d) estimated_loc <= 250 per module (Standard 31).
        """
        waves, errors = self._compute_waves()

        for tid, node in sorted(self.nodes.items()):
            if node.estimated_loc > MAX_MODULE_LOC:
                errors.append(f"Task '{tid}' estimated_loc={node.estimated_loc} exceeds Standard 31 limit ({MAX_MODULE_LOC}).")
            for path in sorted(node.owned_files):
                if is_protected_test_path(path):
                    errors.append(f"Task '{tid}' owns protected test path '{path}'.")

        for wave_idx, wave in enumerate(waves):
            seen_owners: Dict[str, str] = {}
            for node in wave:
                for raw_path in sorted(node.owned_files):
                    norm_path = _norm_rel(raw_path)
                    if norm_path in seen_owners:
                        other_tid = seen_owners[norm_path]
                        errors.append(f"Wave {wave_idx} file overlap on '{norm_path}' between '{other_tid}' and '{node.task_id}'.")
                    else:
                        seen_owners[norm_path] = node.task_id

        return errors


def collapse_dag(dag: TaskDAG, max_tasks: int) -> TaskDAG:
    """Merge a plan into at most ``max_tasks`` independent tasks (operator fallback, not the default).

    Workers verify against their task's REQ test slice, so a multi-task plan can go green wave by
    wave. Collapsing is kept for operators who pass ``--max-tasks`` (or set
    ``DARKOS_PLAN_MAX_TASKS``), e.g. when a spec's tests do not carry REQ names and every worker
    falls back to the whole suite. Tasks are dealt out round-robin in topological order; with
    max_tasks=1 the result is a single task owning every file.
    """
    if len(dag.nodes) <= max_tasks:
        return dag
    ordered = [n for wave in dag.topological_waves() for n in wave]
    groups: List[List[TaskNode]] = [[] for _ in range(max_tasks)]
    for i, node in enumerate(ordered):
        groups[i % max_tasks].append(node)
    nodes: Dict[str, TaskNode] = {}
    for i, grp in enumerate(g for g in groups if g):
        owned = set().union(*(n.owned_files for n in grp))
        tid = "task_all" if max_tasks == 1 else f"task_{i + 1}"
        nodes[tid] = TaskNode(
            task_id=tid, title="; ".join(n.title for n in grp)[:200],
            acceptance_criteria_refs=sorted({r for n in grp for r in n.acceptance_criteria_refs}),
            owned_files=owned,
            read_only_files=set().union(*(n.read_only_files for n in grp)) - owned,
            depends_on=[], estimated_loc=min(250, sum(n.estimated_loc for n in grp)),  # operator-chosen collapse; Standard 31 cap
            req_ids=tuple(dict.fromkeys(r for n in grp for r in n.req_ids)),
        )
    return TaskDAG(spec_hash=dag.spec_hash, nodes=nodes, plan_rev=dag.plan_rev)


class PlannerNode:
    """Decomposes a SpecDocument into a validated, file-disjoint TaskDAG."""

    def __init__(self, profile: Any = None) -> None:
        if profile is None:
            from ..langs.registry import get_default_profile
            profile = get_default_profile()
        self.profile = profile

    @staticmethod
    def compute_spec_hash(spec: Any) -> str:
        """Computes a deterministic SHA-256 digest of the SpecDocument."""
        payload = {
            "milestone": str(getattr(spec, "milestone", "")),
            "phase": str(getattr(spec, "phase", "")),
            "problem_statement": str(getattr(spec, "problem_statement", "")),
            "acceptance_criteria": list(getattr(spec, "acceptance_criteria", []) or []),
            "target_paths": list(getattr(spec, "target_paths", []) or []),
            "non_goals": [str(x) for x in (getattr(spec, "non_goals", []) or [])],
            "darkir_manifest": str(getattr(spec, "darkir_manifest", "") or ""),
        }
        canonical = json.dumps(payload, sort_keys=True, ensure_ascii=True)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def plan(self, spec: Any, llm_client: Any = None) -> TaskDAG:
        dag = self._plan(spec, llm_client)
        limit = os.environ.get("DARKOS_PLAN_MAX_TASKS", "").strip()
        if limit.isdigit() and int(limit) >= 1:
            dag = collapse_dag(dag, int(limit))
        return dag

    def _plan(self, spec: Any, llm_client: Any = None) -> TaskDAG:
        """
        Generates a TaskDAG from a duck-typed SpecDocument.
        Uses llm_client JSON decomposition when available; otherwise uses
        deterministic decomposition from spec.target_paths and acceptance_criteria.
        """
        spec_hash = self.compute_spec_hash(spec)

        if llm_client is not None:
            llm_dag = self._plan_with_llm(spec, spec_hash, llm_client)
            if llm_dag is not None:
                return llm_dag

        return self._plan_deterministic(spec, spec_hash)

    def _plan_with_llm(self, spec: Any, spec_hash: str, llm_client: Any) -> Optional[TaskDAG]:
        # Implementation targets only — never hand the planner locked/acceptance test paths.
        impl_targets = [
            p for p in (list(getattr(spec, "target_paths", []) or []))
            if (n := _norm_rel(str(p))) and not is_protected_test_path(n, profile=self.profile)
        ]
        system_prompt = (
            "Decompose the specification into a JSON object with key 'tasks'. "
            "Each task must have: task_id, title, acceptance_criteria_refs (list[int]), "
            "owned_files (list[str]), read_only_files (list[str]), depends_on (list[str]), "
            "estimated_loc (int <= 250). Never own test files under test/ or tests/ "
            "(acceptance tests are synthesized and locked separately)."
        )
        user_prompt = json.dumps({
            "milestone": getattr(spec, "milestone", ""),
            "phase": getattr(spec, "phase", ""),
            "problem_statement": getattr(spec, "problem_statement", ""),
            "acceptance_criteria": list(getattr(spec, "acceptance_criteria", []) or []),
            "target_paths": impl_targets,
        })
        raw = llm_client.complete(system_prompt, user_prompt, json_output=True)
        data = extract_balanced_json(raw) if isinstance(raw, str) else raw
        if not isinstance(data, dict) or data.get("provider") == "deterministic-offline":
            return None
        tasks_raw = data.get("tasks")
        if not isinstance(tasks_raw, list) or not tasks_raw:
            return None

        reqs = _req_entries(spec)
        nodes: Dict[str, TaskNode] = {}
        for idx, item in enumerate(tasks_raw, start=1):
            tid = str(item.get("task_id") or f"task_{idx}")
            refs = [int(x) for x in item.get("acceptance_criteria_refs", [])]
            owned = {
                p for p in (_norm_rel(str(x)) for x in item.get("owned_files", []))
                if p and not is_protected_test_path(p, profile=self.profile)
            }
            if not owned:
                continue  # drop test-only tasks; Phase 3 owns acceptance tests
            raw_rids = item.get("req_ids")
            rids_src = raw_rids if isinstance(raw_rids, (list, tuple)) else ([raw_rids] if isinstance(raw_rids, str) and _REQ_ID_RE.match(raw_rids.strip()) else ())
            req_ids = tuple(dict.fromkeys(s.upper() if _REQ_ID_RE.match(s) else s for r in rids_src if r is not None and (s := str(r).strip())))
            if not req_ids:
                by_ref = [reqs[r][0] for r in refs if 0 <= r < len(reqs)]
                by_path = [rid for rid, txt in reqs if any(p in txt.replace("\\", "/") for p in owned)]
                req_ids = tuple(dict.fromkeys(by_ref or by_path or [rid for rid, _ in reqs]))
            nodes[tid] = TaskNode(
                task_id=tid, title=str(item.get("title") or tid), acceptance_criteria_refs=refs,
                owned_files=owned, read_only_files={_norm_rel(str(p)) for p in item.get("read_only_files", [])},
                depends_on=[str(d) for d in item.get("depends_on", [])],
                estimated_loc=int(item.get("estimated_loc", 120)), req_ids=req_ids,
            )

        if not nodes:
            return None  # fall back to deterministic plan
        dag = TaskDAG(spec_hash=spec_hash, nodes=nodes)
        errors = dag.validate_disjoint_waves()
        if errors:
            raise ValueError(f"Invalid LLM TaskDAG: {'; '.join(errors)}")
        return dag

    def _plan_deterministic(self, spec: Any, spec_hash: str) -> TaskDAG:
        reqs = _req_entries(spec)
        unique_paths: List[str] = []
        seen: Set[str] = set()
        for raw_p in list(getattr(spec, "target_paths", []) or []):
            norm_p = _norm_rel(str(raw_p))
            if norm_p and not is_protected_test_path(norm_p) and norm_p not in seen:
                seen.add(norm_p)
                unique_paths.append(norm_p)
        if not unique_paths:
            milestone = str(getattr(spec, "milestone", "m1")).strip().replace(" ", "_") or "m1"
            phase = str(getattr(spec, "phase", "p1")).strip().replace(" ", "_") or "p1"
            unique_paths = [self.profile.default_source_path(milestone, phase)]

        general = [i for i, (_, txt) in enumerate(reqs) if not any(p in txt.replace("\\", "/") for p in unique_paths)]
        nodes: Dict[str, TaskNode] = {}
        num_tasks = len(unique_paths)
        for idx, path in enumerate(unique_paths):
            tid = f"task_{idx + 1}"
            matched = [i for i, (_, txt) in enumerate(reqs) if path in txt.replace("\\", "/")]
            refs = sorted(set(matched + [c for pos, c in enumerate(general) if pos % num_tasks == idx]))
            if reqs and not refs:
                refs = [0]
            nodes[tid] = TaskNode(
                task_id=tid, title=f"Implement {path}", acceptance_criteria_refs=refs,
                owned_files={path}, read_only_files={p for p in unique_paths if p != path},
                depends_on=[], estimated_loc=120, req_ids=tuple(reqs[r][0] for r in refs),
            )
        return TaskDAG(spec_hash=spec_hash, nodes=nodes)
