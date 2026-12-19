"""Text view of a run's plan graph and revisions, rebuilt from its events (``darkos watch --plan``)."""

from __future__ import annotations

from typing import Any, Dict, List, Sequence, Set


def _payload(ev: Dict[str, Any]) -> Dict[str, Any]:
    p = ev.get("payload")
    return p if isinstance(p, dict) else {}


def render_plan(events: Sequence[Dict[str, Any]]) -> str:
    snaps = [_payload(e) for e in events if e.get("kind") == "plan_graph"]
    if not snaps:
        return "No plan recorded yet."
    merged: Set[str] = set()
    for e in events:
        if e.get("kind") == "worktree_swarm":
            merged |= set(_payload(e).get("merged_tasks") or [])
    lines: List[str] = ["Revisions:"]
    for s in snaps:
        parent = s.get("parent_rev")
        origin = f" (from rev {parent})" if parent is not None else ""
        lines.append(f"  rev {s.get('plan_rev', '?')}{origin}: {s.get('reason') or 'planner'}")
    cur = snaps[-1]
    nodes = [n for n in cur.get("nodes") or [] if isinstance(n, dict)]
    merged |= set(cur.get("done") or [])
    lines.append(f"Plan rev {cur.get('plan_rev', '?')}: {len(nodes)} task(s), "
                 f"{sum(1 for n in nodes if n.get('id') in merged)} merged")
    for wave in sorted({int(n.get("wave", -1)) for n in nodes}):
        lines.append(f"  wave {wave}")
        for n in (n for n in nodes if int(n.get("wave", -1)) == wave):
            mark = "x" if n.get("id") in merged else " "
            deps = f"  after {', '.join(n['depends_on'])}" if n.get("depends_on") else ""
            reqs = ",".join(n.get("req_ids") or []) or "-"
            lines.append(f"    [{mark}] {n.get('id')}  {reqs}  {', '.join(n.get('owned_files') or [])}{deps}")
            lines.extend(f"          constraint: {c}" for c in n.get("constraints") or [])
    rejected = [_payload(e) for e in events if e.get("kind") == "steer_rejected"]
    if rejected:
        lines.append("Rejected steering:")
        lines.extend(f"  {r.get('id', '?')} {r.get('req', '')}: {r.get('reason', '')}" for r in rejected)
    return "\n".join(lines)
