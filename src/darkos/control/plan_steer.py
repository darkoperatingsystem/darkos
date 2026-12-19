"""DarkOS Control Layer: operator steering of the plan (B3.4).

``darkos steer --req REQ-002 "<text>"`` records a constraint. Between waves the pipeline folds the
constraints that arrived since the last wave into plan rev N+1: every unfinished task carrying that
REQ gets the text, and its worker prompt lists it. Merged tasks are never touched (there is no
un-merge). A constraint naming an unknown REQ, or a REQ with no unfinished task, is rejected and
reported; the plan stays as it was.
"""

from dataclasses import replace
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from .plan_amend import complexity, dag_sha256
from .planner_dag import TaskDAG, TaskNode

MAX_CONSTRAINTS_PER_TASK = 8
MAX_CONSTRAINT_CHARS = 500

ConstraintSource = Callable[[], Sequence[Mapping[str, Any]]]
Emit = Callable[[str, Dict[str, Any]], None]


def _with(task: TaskNode, texts: Iterable[str]) -> TaskNode:
    merged = tuple(dict.fromkeys((*task.constraints, *texts)))
    return task if merged == task.constraints else replace(task, constraints=merged)


class PlanSteering:
    """Turns operator constraints into REQ-traced plan revisions across one run."""

    def __init__(self, source: Optional[ConstraintSource], spec_req_ids: Iterable[str]) -> None:
        self.source = source
        self.spec_req_ids: FrozenSet[str] = frozenset(r.upper() for r in spec_req_ids)
        self.seen: Set[str] = set()
        self.by_req: Dict[str, List[str]] = {}

    def _reject(self, dag: TaskDAG, done: Set[str], rid: str, text: str) -> str:
        if not text:
            return "empty constraint"
        if rid not in self.spec_req_ids:
            return f"{rid or '(none)'} is not a requirement of this spec"
        carriers = [tid for tid, n in dag.nodes.items() if rid in n.req_ids]
        if not carriers:
            return f"no task carries {rid}"
        pending = [t for t in carriers if t not in done]
        if not pending:
            return f"every task for {rid} is already merged ({', '.join(sorted(carriers))}); no un-merge"
        full = [t for t in pending if len(dag.nodes[t].constraints) >= MAX_CONSTRAINTS_PER_TASK]
        if full:
            return f"bound constraints_per_task={MAX_CONSTRAINTS_PER_TASK} reached for {', '.join(sorted(full))}"
        return ""

    def poll(self, dag: TaskDAG, done: Set[str], emit: Emit) -> Optional[TaskDAG]:
        """Fold new constraints into rev N+1; ``None`` when none arrived or all were rejected."""
        if self.source is None:
            return None
        nodes = dict(dag.nodes)
        accepted: List[Tuple[str, str, List[str]]] = []
        for rec in self.source():
            sid = str(rec.get("id", ""))
            if not sid or sid in self.seen:
                continue
            self.seen.add(sid)
            rid = str(rec.get("req", "")).strip().upper()
            text = " ".join(str(rec.get("message", "")).split())[:MAX_CONSTRAINT_CHARS]
            cur = TaskDAG(spec_hash=dag.spec_hash, nodes=nodes)
            if why := self._reject(cur, done, rid, text):
                emit("steer_rejected", {"id": sid, "req": rid, "reason": why, "plan_rev": dag.plan_rev})
                continue
            self.by_req.setdefault(rid, []).append(text)
            targets = sorted(t for t, n in nodes.items() if t not in done and rid in n.req_ids)
            for t in targets:
                nodes[t] = _with(nodes[t], [text])
            accepted.append((sid, rid, targets))
        if not accepted:
            return None
        reason = "; ".join(f"steer {sid}: {rid} constraint" for sid, rid, _ in accepted)[:300]
        new = TaskDAG(spec_hash=dag.spec_hash, nodes=nodes, plan_rev=dag.plan_rev + 1, parent_rev=dag.plan_rev, reason=reason)
        reqs = sorted({rid for _, rid, _ in accepted})
        skipped = sorted(t for t, n in dag.nodes.items() if t in done and set(n.req_ids) & set(reqs))
        emit("plan_amend", {
            "status": "reconciled", "accepted": True, "plan_rev": new.plan_rev, "parent_rev": dag.plan_rev,
            "kinds": ["constrain"], "reason": reason, "errors": [], "steer_ids": [sid for sid, _, _ in accepted],
            "constrained_tasks": sorted({t for _, _, ts in accepted for t in ts}), "skipped_merged": skipped,
            "parent_sha256": dag_sha256(dag), "plan_sha256": dag_sha256(new), "tasks": len(new.nodes),
            "complexity": complexity(new), "req_ids": reqs,
        })
        return new

    def stamp(self, dag: TaskDAG, done: Set[str]) -> TaskDAG:
        """Give unfinished tasks added by a later amendment (split, collapse, new task) the constraints of their REQs."""
        if not self.by_req:
            return dag
        nodes = {
            t: n if t in done else _with(n, [c for r in n.req_ids for c in self.by_req.get(r, ())])
            for t, n in dag.nodes.items()
        }
        if all(nodes[t] is dag.nodes[t] for t in nodes):
            return dag
        return replace(dag, nodes=nodes)


def plan_snapshot(dag: TaskDAG, done: Set[str]) -> Dict[str, Any]:
    """The plan graph for ``darkos watch --plan`` (one ``plan_graph`` event per adopted rev)."""
    waves = {n.task_id: i for i, w in enumerate(dag.topological_waves()) for n in w}
    return {
        "plan_rev": dag.plan_rev, "parent_rev": dag.parent_rev, "reason": dag.reason,
        "done": sorted(done & set(dag.nodes)),
        "nodes": [
            {"id": t, "title": n.title[:120], "wave": waves.get(t, -1), "depends_on": sorted(n.depends_on),
             "req_ids": list(n.req_ids), "owned_files": sorted(n.owned_files), "constraints": list(n.constraints)}
            for t, n in sorted(dag.nodes.items())
        ],
    }
