"""DarkOS Control Layer: per-task REQ test slices and commit trailers for multi-task plans (B3.0/B3.1)."""

import re
from typing import Any, Iterable, List, Optional, Sequence, Tuple

from .red_thread import format_red_thread_trailers

_SAFE_REQ_RE = re.compile(r"[^A-Za-z0-9._:/-]+")


def _task_symbols(task: Any, lock: Any) -> Optional[List[str]]:
    coverage = getattr(lock, "req_coverage", None) or {}
    req_ids = tuple(getattr(task, "req_ids", ()) or ())
    if not req_ids:
        return None
    syms = [s for rid in req_ids for s in (coverage.get(rid) or ())]
    return syms or None


def test_slice_for(task: Any, lock: Any, profile: Any) -> Optional[Tuple[str, ...]]:
    """Test selectors covering ``task``'s REQs, or ``None`` to verify against the whole suite.

    ``None`` when the task has no REQs, no locked test covers them, or the profile cannot express
    the slice as selectors.
    """
    syms = _task_symbols(task, lock)
    if syms is None:
        return None
    slicer = getattr(profile, "slice_selectors", None)
    return slicer(syms) if callable(slicer) else None


def cumulative_slice(tasks: Iterable[Any], lock: Any, profile: Any) -> Optional[Tuple[str, ...]]:
    """Union of the slices of every task merged so far; ``None`` (whole suite) if any task has no slice."""
    syms: List[str] = []
    for task in tasks:
        task_syms = _task_symbols(task, lock)
        if task_syms is None:
            return None
        syms.extend(task_syms)
    slicer = getattr(profile, "slice_selectors", None)
    return slicer(syms) if syms and callable(slicer) else None


def _safe_req_ids(req_ids: Sequence[str]) -> List[str]:
    return [s for s in (_SAFE_REQ_RE.sub("-", str(r)).strip("-") for r in req_ids) if s]


def commit_trailers(req_ids: Sequence[str], plan_rev: int, align: Any = None) -> str:
    """Trailer block for worker and merge commits: always REQs and plan revision, plus the red thread when anchored."""
    reqs = _safe_req_ids(req_ids)
    base = [f"DarkOS-Reqs: {','.join(reqs) or 'none'}", f"DarkOS-Plan-Rev: {int(plan_rev)}"]
    if align is None:
        return "\n".join(base)
    try:
        red = format_red_thread_trailers(
            align.anchor.anchor_id, align.anchor.spec_hash, reqs, align.verdict, align.ledger.tip_sha256(),
        )
    except (AttributeError, ValueError):
        return "\n".join(base)
    return red + f"\nDarkOS-Plan-Rev: {int(plan_rev)}"


def commit_message(subject: str, req_ids: Sequence[str], plan_rev: int, align: Any = None) -> str:
    return f"{subject}\n\n{commit_trailers(req_ids, plan_rev, align)}"
