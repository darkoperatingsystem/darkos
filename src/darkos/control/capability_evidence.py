"""Evidence grades for capability claims (uplift PLAN 0.3, Tenet 7).

Grades: E0 claimed only; E1 built and its tests pass; E2 exercised at least once
on real work with a record; E3 operated repeatedly with rates. A capability may
be OPERATIONAL only at E2 or better, with an ``evidence_ref`` naming a record
that exists in the repository. Checked when the manifest declares
``capability_schema_version >= 3`` (older subordinate manifests are unchanged).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Iterable, List, Set

GRADES = ("E0", "E1", "E2", "E3")
STATUSES = ("OPERATIONAL", "MECHANISM_VERIFIED", "SIMULATION", "PROTOTYPE", "PLANNED", "WITHDRAWN")
REQUIREMENTS = ("native", "network")
_MIN_GRADE = {"OPERATIONAL": "E2", "MECHANISM_VERIFIED": "E1"}


def schema_version(data: Dict[str, Any]) -> int:
    try:
        return int(data.get("capability_schema_version", 2))
    except (TypeError, ValueError):
        return 2


def _ref_path(ref: str) -> str:
    return ref.split("#", 1)[0].strip()


def verify_evidence(root: Path, data: Dict[str, Any], caps: Iterable[Dict[str, Any]]) -> List[str]:
    """Return evidence-grade violations; empty for manifests older than schema v3."""
    if schema_version(data) < 3:
        return []
    errors: List[str] = []
    for c in caps:
        cid = c.get("id", "?")
        status = c.get("status")
        grade = c.get("evidence_grade")
        ref = str(c.get("evidence_ref") or "")
        if status not in STATUSES:
            errors.append(f"{cid}: status {status!r} not in {STATUSES}")
        if grade not in GRADES:
            errors.append(f"{cid}: evidence_grade {grade!r} not in {GRADES}")
            continue
        minimum = _MIN_GRADE.get(str(status))
        if minimum and GRADES.index(grade) < GRADES.index(minimum):
            errors.append(f"{cid}: status {status} needs evidence {minimum} or better, has {grade}")
        if grade in ("E2", "E3"):
            path = _ref_path(ref)
            if not path or not (root / path).is_file():
                errors.append(f"{cid}: {grade} evidence_ref {ref!r} is not a file in the repository")
        unknown = [r for r in c.get("requires") or [] if r not in REQUIREMENTS]
        if unknown:
            errors.append(f"{cid}: requires {unknown} not in {REQUIREMENTS}")
    return errors


def runnable(cap: Dict[str, Any], allow_requires: Set[str]) -> bool:
    """True if every requirement of the capability's proof command is allowed here."""
    return set(cap.get("requires") or []) <= allow_requires
