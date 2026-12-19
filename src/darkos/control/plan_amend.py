"""DarkOS Control Layer: mid-run plan amendment from worker dependency discoveries (B3.2).

A worker never edits the plan. It reports a ``DependencyDiscovered``; the orchestrator turns it into a
``PlanPatch`` (an edge to the task that owns the need, or a new REQ-traced task), validates the
amended DAG against ``AmendBounds`` and either accepts plan rev N+1 or walks the breach ladder:
reject -> collapse the offending subgraph into one task -> halt with the unmet REQs.
"""

from dataclasses import dataclass, field, replace
import hashlib
import json
import math
import re
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .planner_dag import MAX_MODULE_LOC, TaskDAG, TaskNode
from .synthesizer import is_protected_test_path


@dataclass(frozen=True)
class DependencyDiscovered:
    """A worker's report that it needs a file its task does not own."""

    from_task: str
    need_paths: Tuple[str, ...]  # candidate repo-relative paths, most likely first
    evidence: str = ""
    suggested_req: Optional[str] = None


@dataclass(frozen=True)
class PlanPatch:
    kind: str  # "edge" | "new_task" | "collapse" | "split"
    reason: str
    add_edges: Tuple[Tuple[str, str], ...] = ()  # (provider, consumer)
    add_tasks: Tuple[TaskNode, ...] = ()
    collapse: Tuple[str, ...] = ()
    split: Tuple[str, Tuple[TaskNode, ...]] = ("", ())  # (task replaced, its chain of subtasks)


@dataclass(frozen=True)
class AmendBounds:
    max_tasks: int = 12
    max_width: int = 4
    max_depth: int = 5
    edge_factor: int = 3
    max_replans: int = 5
    max_stall: int = 2
    max_churn: int = 6
    max_attempts: int = 3
    max_tasks_per_req: int = 4
    max_decomp_depth: int = 2


@dataclass
class AmendOutcome:
    accepted: bool
    dag: TaskDAG
    patches: List[PlanPatch] = field(default_factory=list)
    invalidated: Tuple[str, ...] = ()
    errors: List[str] = field(default_factory=list)
    unmet_req_ids: Tuple[str, ...] = ()


class _Rejected(Exception):
    def __init__(self, reason: str, offending: Sequence[str] = ()) -> None:
        super().__init__(reason)
        self.reason, self.offending = reason, tuple(offending)


def input_hash(task: TaskNode) -> str:
    """Hash of everything a task's work depends on in the plan; a change means its result is stale."""
    body = {
        "owned": sorted(task.owned_files), "read_only": sorted(task.read_only_files),
        "depends_on": sorted(task.depends_on), "req_ids": list(task.req_ids),
    }
    if task.constraints:
        body["constraints"] = list(task.constraints)
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def dag_sha256(dag: TaskDAG) -> str:
    body = {tid: input_hash(n) for tid, n in sorted(dag.nodes.items())}
    return hashlib.sha256(json.dumps({"spec": dag.spec_hash, "nodes": body}, sort_keys=True).encode()).hexdigest()


def ready_tasks(dag: TaskDAG, done: Set[str]) -> List[TaskNode]:
    """Unfinished tasks whose dependencies are all done, in task-id order (one Kahn level)."""
    return [n for tid, n in sorted(dag.nodes.items()) if tid not in done and all(d in done for d in n.depends_on)]


def _shape(dag: TaskDAG) -> Dict[str, int]:
    waves = dag.topological_waves()
    edges = sum(len(n.depends_on) for n in dag.nodes.values())
    return {"tasks": len(dag.nodes), "width": max((len(w) for w in waves), default=0), "depth": len(waves), "edges": edges}


def _ancestors(dag: TaskDAG, tid: str) -> Set[str]:
    seen: Set[str] = set()
    stack = list(dag.nodes[tid].depends_on)
    while stack:
        cur = stack.pop()
        if cur in seen or cur not in dag.nodes:
            continue
        seen.add(cur)
        stack.extend(dag.nodes[cur].depends_on)
    return seen


def _owner(dag: TaskDAG, path: str) -> Optional[str]:
    return next((tid for tid, n in sorted(dag.nodes.items()) if path in n.owned_files), None)


Feasibility = Callable[[TaskDAG, Set[str]], Optional[str]]


def critical_path_tasks(dag: TaskDAG, done: Set[str]) -> int:
    """Number of unfinished tasks on the longest dependency path."""
    memo: Dict[str, int] = {}

    def depth(tid: str) -> int:
        if tid not in memo:
            own = 0 if tid in done else 1
            memo[tid] = own + max((depth(d) for d in dag.nodes[tid].depends_on if d in dag.nodes), default=0)
        return memo[tid]

    return max((depth(t) for t in dag.nodes), default=0)


def complexity(dag: TaskDAG) -> float:
    """One admission number for the budget gate: tasks + edges + total estimated LOC / 250."""
    edges = sum(len(n.depends_on) for n in dag.nodes.values())
    return round(len(dag.nodes) + edges + sum(n.estimated_loc for n in dag.nodes.values()) / MAX_MODULE_LOC, 2)


class TimeFeasibility:
    """Rejects plans whose remaining critical path cannot finish in the wall-clock budget left.

    Estimate: ``factor x unfinished tasks on the longest path x mean measured worker seconds``
    (``default_task_seconds`` until a worker has finished). Waves run in parallel, so the longest
    path, not the task count, bounds the time; it ignores waves wider than the worker pool.
    """

    def __init__(self, budget: Any, factor: float = 1.5, default_task_seconds: float = 120.0) -> None:
        self.budget, self.factor, self.default = budget, factor, default_task_seconds
        self.durations: List[float] = []

    def note(self, seconds: Iterable[float]) -> None:
        self.durations.extend(float(s) for s in seconds if s and s > 0)

    def __call__(self, dag: TaskDAG, done: Set[str]) -> Optional[str]:
        remaining = getattr(self.budget, "remaining_seconds", None)
        left = float(remaining()) if callable(remaining) else math.inf
        if math.isinf(left):
            return None
        per = sum(self.durations) / len(self.durations) if self.durations else self.default
        path = critical_path_tasks(dag, done)
        need = self.factor * path * per
        if need <= left:
            return None
        return f"infeasible: {path} task(s) on the critical path x {per:.0f}s x {self.factor} = {need:.0f}s > {left:.0f}s left"


def _paths_in(text: str) -> Set[str]:
    return set(re.findall(r"`([A-Za-z0-9_./-]+\.[A-Za-z0-9]+)`", text or ""))


class PlanAmender:
    """Classifies discoveries, applies patches and enforces bounds across one run."""

    def __init__(
        self, req_ids: Iterable[str], bounds: Optional[AmendBounds] = None,
        req_texts: Optional[Mapping[str, str]] = None, feasibility: Optional[Feasibility] = None,
    ) -> None:
        self.spec_req_ids: FrozenSet[str] = frozenset(req_ids)
        self.bounds = bounds or AmendBounds()
        self.req_paths: Dict[str, Set[str]] = {r: _paths_in(t) for r, t in (req_texts or {}).items()}
        self.feasibility = feasibility
        self.replans = 0
        self.stall = 0
        self.attempts: Dict[str, int] = {}

    def note_progress(self, merged_count: int) -> None:
        """Call after each wave merge; accepted work resets the stall counter."""
        if merged_count:
            self.stall = 0

    def classify(self, dag: TaskDAG, disc: DependencyDiscovered, done: Set[str]) -> PlanPatch:
        consumer = disc.from_task
        if consumer not in dag.nodes:
            raise _Rejected(f"unknown task {consumer!r}")
        for path in disc.need_paths:
            owner = _owner(dag, path)
            if owner == consumer:
                continue
            if owner is not None:
                if owner in dag.nodes[consumer].depends_on:
                    raise _Rejected(f"{consumer} already depends on {owner}; failure is not a missing dependency")
                if consumer in _ancestors(dag, owner):
                    raise _Rejected(f"edge {owner}->{consumer} would create a cycle", offending=(owner, consumer))
                return PlanPatch("edge", f"{consumer} needs {path} owned by {owner}", add_edges=((owner, consumer),))
        path = next(iter(disc.need_paths), "")
        if not path or is_protected_test_path(path):
            raise _Rejected(f"{consumer}: no plannable path in discovery")
        rid = (disc.suggested_req or "").strip().upper()
        if not rid:
            rid = next(iter(dag.nodes[consumer].req_ids), "")
        if rid not in self.spec_req_ids:
            raise _Rejected(f"{consumer} needs unowned {path} not traceable to a spec requirement")
        new_id = "dep_" + "".join(c if c.isalnum() else "_" for c in path).strip("_")[:40]
        if new_id in dag.nodes:
            raise _Rejected(f"task {new_id} already exists")
        task = TaskNode(task_id=new_id, title=f"Provide {path}", owned_files={path}, req_ids=(rid,), estimated_loc=120)
        return PlanPatch("new_task", f"{consumer} needs unowned {path} ({rid})", add_edges=((new_id, consumer),), add_tasks=(task,))

    def split_patch(self, dag: TaskDAG, tid: str, why: str) -> PlanPatch:
        """ADaPT: replace a failed task by a chain of one subtask per owned file.

        A REQ goes to the subtask whose file its text names (latest such subtask), else to the last
        one; a subtask left without a REQ is folded into the next. Later subtasks see earlier files.
        """
        task = dag.nodes.get(tid)
        if task is None:
            raise _Rejected(f"unknown task {tid!r}")
        if task.decomp_depth >= self.bounds.max_decomp_depth:
            raise _Rejected(f"bound decomp_depth: {tid} already split {task.decomp_depth} time(s)")
        files = sorted(task.owned_files)
        if len(files) < 2:
            raise _Rejected(f"{tid} owns one file; nothing to split ({why})")
        reqs: List[List[str]] = [[] for _ in files]
        for rid in task.req_ids:
            hits = [i for i, f in enumerate(files) if f in self.req_paths.get(rid, set())]
            reqs[hits[-1] if hits else len(files) - 1].append(rid)
        groups: List[Tuple[List[str], List[str]]] = []
        pending: List[str] = []
        for f, r in zip(files, reqs, strict=True):
            pending.append(f)
            if r:
                groups.append((pending, r))
                pending = []
        if pending:
            groups[-1] = (groups[-1][0] + pending, groups[-1][1]) if groups else (pending, list(task.req_ids))
        if len(groups) < 2:
            raise _Rejected(f"{tid}: requirements do not partition its files; nothing to split ({why})")
        subs: List[TaskNode] = []
        for i, (owned, rids) in enumerate(groups, start=1):
            prev = subs[-1] if subs else None
            subs.append(TaskNode(
                task_id=f"{tid}.{i}", title=f"{task.title} [{i}/{len(groups)}]",
                owned_files=set(owned),
                read_only_files=(set(task.read_only_files) | (prev.owned_files | prev.read_only_files if prev else set())) - set(owned),
                depends_on=list(task.depends_on) if prev is None else [prev.task_id],
                estimated_loc=max(1, task.estimated_loc * len(owned) // len(files)),
                req_ids=tuple(rids), decomp_depth=task.decomp_depth + 1,
            ))
        return PlanPatch("split", f"split {tid} into {len(subs)} after {why}", split=(tid, tuple(subs)))

    def can_split(self, dag: TaskDAG, tid: str) -> bool:
        try:
            self.split_patch(dag, tid, "probe")
        except _Rejected:
            return False
        return True

    @staticmethod
    def apply(dag: TaskDAG, patches: Sequence[PlanPatch]) -> TaskDAG:
        nodes = dict(dag.nodes)
        for patch in patches:
            for task in patch.add_tasks:
                nodes[task.task_id] = task
            for provider, consumer in patch.add_edges:
                c = nodes[consumer]
                nodes[consumer] = replace(
                    c, depends_on=sorted(set(c.depends_on) | {provider}),
                    read_only_files=set(c.read_only_files) | (set(nodes[provider].owned_files) - set(c.owned_files)),
                )
            if patch.collapse:
                nodes = _collapse(nodes, patch.collapse)
            if patch.split[0]:
                nodes = _split(nodes, patch.split[0], patch.split[1])
        reason = "; ".join(p.reason for p in patches)[:300]
        return TaskDAG(spec_hash=dag.spec_hash, nodes=nodes, plan_rev=dag.plan_rev + 1, parent_rev=dag.plan_rev, reason=reason)

    def _validate(self, old: TaskDAG, new: TaskDAG, done: Set[str], churn_cap: bool = True) -> Tuple[str, ...]:
        errors = new.validate_disjoint_waves()
        if errors:
            raise _Rejected("; ".join(errors))
        b, before, after = self.bounds, _shape(old), _shape(new)
        limits = {"tasks": b.max_tasks, "width": b.max_width, "depth": b.max_depth, "edges": b.edge_factor * after["tasks"]}
        for key, limit in limits.items():
            if after[key] > max(limit, before[key]):
                raise _Rejected(f"bound {key}={after[key]} exceeds {limit}")
        per_req: Dict[str, int] = {}
        for n in new.nodes.values():
            if not n.req_ids or not set(n.req_ids) <= self.spec_req_ids | set().union(*(o.req_ids for o in old.nodes.values())):
                raise _Rejected(f"task {n.task_id} is not traced to a spec requirement")
            for r in n.req_ids:
                per_req[r] = per_req.get(r, 0) + 1
        crowded = sorted(r for r, c in per_req.items() if c > b.max_tasks_per_req)
        if crowded:
            raise _Rejected(f"bound tasks_per_req exceeded for {', '.join(crowded)}")
        lost = set().union(*(n.req_ids for n in old.nodes.values())) - set().union(*(n.req_ids for n in new.nodes.values()))
        if lost:
            raise _Rejected(f"amendment drops requirements {sorted(lost)}")
        old_h = {tid: input_hash(n) for tid, n in old.nodes.items()}
        invalid = tuple(sorted(tid for tid in old.nodes if tid not in new.nodes or input_hash(new.nodes[tid]) != old_h[tid]))
        merged_hit = sorted(set(invalid) & done)
        if merged_hit:
            raise _Rejected(f"amendment invalidates merged task(s) {merged_hit}")
        churn = len(set(new.nodes) ^ set(old.nodes)) + len(invalid)
        if churn_cap and churn > b.max_churn:
            raise _Rejected(f"bound churn={churn} exceeds {b.max_churn}")
        if self.feasibility is not None and (why := self.feasibility(new, done)):
            raise _Rejected(why)
        return invalid

    def amend(
        self, dag: TaskDAG, discoveries: Sequence[DependencyDiscovered], done: Set[str],
        splits: Sequence[Tuple[str, str]] = (),
    ) -> AmendOutcome:
        """Return plan rev N+1, or ``accepted=False`` with errors and the REQs the run leaves unmet."""
        b = self.bounds
        unmet = tuple(sorted({r for tid, n in dag.nodes.items() if tid not in done for r in n.req_ids}))
        self.replans += 1
        self.stall += 1
        for t in [d.from_task for d in discoveries] + [t for t, _ in splits]:
            self.attempts[t] = self.attempts.get(t, 0) + 1
        over = [f"bound replans={self.replans} exceeds {b.max_replans}"] if self.replans > b.max_replans else []
        over += [f"bound stall={self.stall} exceeds {b.max_stall}"] if self.stall > b.max_stall else []
        over += [f"bound attempts[{t}]={a} exceeds {b.max_attempts}" for t, a in sorted(self.attempts.items()) if a > b.max_attempts]
        if over:
            return AmendOutcome(False, dag, errors=over, unmet_req_ids=unmet)
        patches: List[PlanPatch] = []
        errors: List[str] = []
        offending: List[str] = []
        for disc in discoveries:
            try:
                patches.append(self.classify(self.apply(dag, patches) if patches else dag, disc, done))
            except _Rejected as rej:
                errors.append(rej.reason)
                offending.extend(rej.offending)  # only cycles name a subgraph worth collapsing
        for tid, why in splits:
            try:
                patches.append(self.split_patch(self.apply(dag, patches) if patches else dag, tid, why))
            except _Rejected as rej:
                errors.append(rej.reason)
        if not errors:
            try:
                new = self.apply(dag, patches)
                return AmendOutcome(True, new, patches, self._validate(dag, new, done))
            except _Rejected as rej:
                errors.append(rej.reason)
                offending.extend(t for p in patches for e in p.add_edges for t in e if t in dag.nodes)
        return self._collapse_fallback(dag, offending, done, errors, unmet)

    def _collapse_fallback(
        self, dag: TaskDAG, offending: Sequence[str], done: Set[str], errors: List[str], unmet: Tuple[str, ...]
    ) -> AmendOutcome:
        group = _closure(dag, set(offending))
        if len(group) < 2 or group & done:
            why = "merged task in offending subgraph" if group & done else "nothing to collapse"
            return AmendOutcome(False, dag, errors=errors + [f"collapse fallback unavailable: {why}"], unmet_req_ids=unmet)
        patch = PlanPatch("collapse", f"collapse {'+'.join(sorted(group))}: {errors[0]}", collapse=tuple(sorted(group)))
        new = self.apply(dag, [patch])
        try:
            invalid = self._validate(dag, new, done, churn_cap=False)  # churn bounds replans, not the fallback
        except _Rejected as rej:
            return AmendOutcome(False, dag, errors=errors + [f"collapse fallback rejected: {rej.reason}"], unmet_req_ids=unmet)
        return AmendOutcome(True, new, [patch], invalid, errors=errors)


def _closure(dag: TaskDAG, group: Set[str]) -> Set[str]:
    """Group plus every task on a dependency path between two members (keeps the collapsed DAG acyclic)."""
    group = {g for g in group if g in dag.nodes}
    anc = {t: _ancestors(dag, t) for t in dag.nodes}
    between = {t for t in dag.nodes if anc[t] & group and any(t in anc[g] for g in group)}
    return group | between


def _collapse(nodes: Dict[str, TaskNode], members: Sequence[str]) -> Dict[str, TaskNode]:
    grp = [nodes[m] for m in sorted(members)]
    new_id = "merged_" + "_".join(sorted(members))[:60]
    owned = set().union(*(n.owned_files for n in grp))
    merged = TaskNode(
        task_id=new_id, title="; ".join(n.title for n in grp)[:200],
        acceptance_criteria_refs=sorted({r for n in grp for r in n.acceptance_criteria_refs}),
        owned_files=owned, read_only_files=set().union(*(n.read_only_files for n in grp)) - owned,
        depends_on=sorted({d for n in grp for d in n.depends_on} - set(members)),
        estimated_loc=min(250, sum(n.estimated_loc for n in grp)),
        req_ids=tuple(dict.fromkeys(r for n in grp for r in n.req_ids)),
    )
    out = {tid: n for tid, n in nodes.items() if tid not in members}
    for tid, n in list(out.items()):
        if set(n.depends_on) & set(members):
            out[tid] = replace(n, depends_on=sorted((set(n.depends_on) - set(members)) | {new_id}))
    out[new_id] = merged
    return out


def spec_req_texts(profile: Any, spec: Any) -> Dict[str, str]:
    entries = profile.extract_req_entries(spec) if hasattr(profile, "extract_req_entries") else []
    return {rid: text for rid, text in entries}


def spec_req_ids(profile: Any, spec: Any, dag: TaskDAG) -> List[str]:
    entries = profile.extract_req_entries(spec) if hasattr(profile, "extract_req_entries") else []
    return sorted({rid for rid, _ in entries} | {r for n in dag.nodes.values() for r in n.req_ids})


_NOT_SPLITTABLE = ("gate lock", "immutable gate", "budget")


def amend_from_results(
    amender: PlanAmender, dag: TaskDAG, failed: Sequence[Any], done: Set[str], emit: Any,
) -> Tuple[Optional[TaskDAG], List[str]]:
    """Amend ``dag`` from failed workers: discoveries become edges/tasks, other failures split the task.

    Returns ``(None, [])`` when some failure is not actionable (no discovery and the task cannot be
    split, or a gate/budget error; the caller halts as before), ``(None, errors)`` when the
    amendment is refused, else ``(new_dag, notes)``.
    """
    discs: List[DependencyDiscovered] = []
    splits: List[Tuple[str, str]] = []
    for r in failed:
        d = getattr(r, "discovery", None)
        if isinstance(d, DependencyDiscovered):
            discs.append(d)
            continue
        tid, err = str(getattr(r, "task_id", "")), str(getattr(r, "error", None) or "tests failed")
        if any(k in err.lower() for k in _NOT_SPLITTABLE) or not amender.can_split(dag, tid):
            return None, []
        splits.append((tid, err[:120]))
    if not discs and not splits:
        return None, []
    for d in discs:
        node = dag.nodes.get(d.from_task)
        emit("dependency_discovered", {
            "status": "drifting", "task_id": d.from_task, "need_paths": list(d.need_paths), "evidence": d.evidence,
            "suggested_req": d.suggested_req, "req_ids": list(node.req_ids) if node else [],
        })
    out = amender.amend(dag, discs, done, splits=splits)
    emit("plan_amend", {
        "status": "reconciled" if out.accepted else "escalated", "accepted": out.accepted,
        "plan_rev": out.dag.plan_rev, "parent_rev": dag.plan_rev, "kinds": [p.kind for p in out.patches],
        "reason": out.dag.reason if out.accepted else "", "errors": out.errors,
        "parent_sha256": dag_sha256(dag), "plan_sha256": dag_sha256(out.dag), "tasks": len(out.dag.nodes),
        "complexity": complexity(out.dag),
        "req_ids": sorted({r for n in out.dag.nodes.values() for r in n.req_ids}) if out.accepted else list(out.unmet_req_ids),
    })
    for tid in out.invalidated:
        node = dag.nodes[tid]
        emit("task_invalidated", {"status": "drifting", "task_id": tid, "plan_rev": out.dag.plan_rev, "req_ids": list(node.req_ids)})
    if not out.accepted:
        unmet = ", ".join(out.unmet_req_ids) or "none"
        return None, out.errors + [f"plan amendment refused; unmet requirements: {unmet}"]
    return out.dag, out.errors


def _split(nodes: Dict[str, TaskNode], tid: str, subs: Sequence[TaskNode]) -> Dict[str, TaskNode]:
    out = {k: n for k, n in nodes.items() if k != tid}
    last = subs[-1].task_id
    for k, n in list(out.items()):
        if tid in n.depends_on:
            out[k] = replace(n, depends_on=sorted((set(n.depends_on) - {tid}) | {last}))
    out.update({s.task_id: s for s in subs})
    return out
