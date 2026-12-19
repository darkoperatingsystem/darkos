"""Helper utilities extracted from ship_pipeline for coroutine, compatibility, and serialization."""

import asyncio
import concurrent.futures
import inspect
from typing import Any, Dict

from .planner_dag import TaskDAG


def _run_coro(coro: Any) -> Any:
    """Run an async coroutine safely whether or not an event loop is already running."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(asyncio.run, coro).result()


def _invoke_compat(fn: Any, *args: Any, **opt_kwargs: Any) -> Any:
    """Invoke ``fn`` passing only optional kwargs accepted by its signature."""
    params = inspect.signature(fn).parameters
    accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    kw = opt_kwargs if accepts_var_kw else {k: v for k, v in opt_kwargs.items() if k in params}
    return fn(*args, **kw)


def _serialize_dag(dag: TaskDAG) -> Dict[str, Any]:
    """Serialize a TaskDAG into a JSON-compatible dictionary."""
    return {
        "spec_hash": dag.spec_hash,
        "plan_rev": int(getattr(dag, "plan_rev", 1)),
        "parent_rev": getattr(dag, "parent_rev", None),
        "reason": str(getattr(dag, "reason", "") or ""),
        "nodes": {
            tid: {
                "title": n.title,
                "owned_files": sorted(n.owned_files),
                "depends_on": list(n.depends_on),
                "estimated_loc": n.estimated_loc,
                "req_ids": list(getattr(n, "req_ids", ()) or ()),
                **({"constraints": list(n.constraints)} if getattr(n, "constraints", ()) else {}),
            }
            for tid, n in dag.nodes.items()
        },
    }


def _serialize_worker_result(res: Any) -> Dict[str, Any]:
    """Serialize a worker result object or dict into a normalized dictionary."""
    if isinstance(res, dict):
        return dict(res)
    return {
        "task_id": getattr(res, "task_id", ""),
        "worker_id": getattr(res, "worker_id", ""),
        "branch_name": getattr(res, "branch_name", ""),
        "modified_files": list(getattr(res, "modified_files", []) or []),
        "tests_passed": bool(getattr(res, "tests_passed", False)),
        "tokens_used": int(getattr(res, "tokens_used", 0)),
        "duration_seconds": float(getattr(res, "duration_seconds", 0.0)),
        "error": getattr(res, "error", None),
        "req_ids": list(getattr(res, "req_ids", ()) or ()),
        "test_slice": list(ts) if (ts := getattr(res, "test_slice", None)) else None,
        "discovery": (
            {"need_paths": list(d.need_paths), "evidence": d.evidence, "suggested_req": d.suggested_req}
            if (d := getattr(res, "discovery", None)) is not None else None
        ),
    }
