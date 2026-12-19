"""DarkOS Control Layer: shared anchored-spec derivation (refiner and ship pipeline hash identical inputs)."""
from __future__ import annotations
from pathlib import Path
import posixpath, re
from typing import Optional, Tuple
from ..evolve.gate_lock import is_immutable_gate_path, normalize_relative_path
from .intent import _read_planning_file, extract_active_intent_entry
from .spec_gate import AmbiguityFinding, SpecDocument, SpecGate, _PATH_RE as _SPEC_PATH_RE

FORBIDDEN_WORKFLOW_PREFIX = ".github/workflows/"
_REGISTER_RE = re.compile(r"^###\s+`?INTENT-[A-Za-z0-9_-]+`?\s*:", re.MULTILINE)


def validate_target_path(raw: str) -> Tuple[Optional[str], Optional[str]]:
    if not isinstance(raw, str) or "\x00" in raw or not (cleaned := raw.strip().strip("`").strip()): return None, f"Rejected invalid target path: {raw!r}"
    wf = posixpath.normpath(re.sub(r"^(?:\./|/)+", "", cleaned.replace("\\", "/"))).lower()
    if wf == ".github/workflows" or wf.startswith(FORBIDDEN_WORKFLOW_PREFIX): return None, f"Rejected forbidden workflow path: {cleaned}"
    norm, is_unsafe = normalize_relative_path(cleaned)
    if is_unsafe or not norm: return None, f"Rejected unsafe target path: {cleaned}"
    if norm.lower() == ".github/workflows" or norm.lower().startswith(FORBIDDEN_WORKFLOW_PREFIX): return None, f"Rejected forbidden workflow path: {norm}"
    return (None, f"Rejected immutable gate path: {norm}") if is_immutable_gate_path(norm) else (norm, None)


def detect_intent_format(text: str) -> str:
    return "register" if _REGISTER_RE.search(text) else "numbered"


def ingest_anchored_spec(gate: SpecGate, repo_root: Path, text: str) -> Tuple[SpecDocument, str, str]:
    """Derive the spec exactly as the refiner seals it; the ship pipeline must use this same path."""
    spec, fmt = gate.ingest_and_score(repo_root), detect_intent_format(text)
    intent_id = spec.intent_name
    if fmt == "register" and (entry := extract_active_intent_entry(text)):
        intent_id, spec.non_goals = entry.intent_id, list(dict.fromkeys([*entry.non_goals, *spec.non_goals]))
        entry_blob = "\n".join([entry.problem_framing, entry.raw_user_spark, *entry.acceptance_criteria])
        spec.target_paths = list(dict.fromkeys(entry.target_paths or _SPEC_PATH_RE.findall(entry_blob)))
    ng_blob = "\n".join(spec.non_goals)
    spec.target_paths = list(dict.fromkeys(norm for p in spec.target_paths if not (p in ng_blob and p not in spec.problem_statement and not any(p in c for c in spec.acceptance_criteria)) and (norm := validate_target_path(p)[0])))
    spec.findings = [f for f in spec.findings if not (spec.non_goals and "non_goals" in f.reason) and not (spec.target_paths and "target_paths" in f.reason)]
    if not spec.target_paths and not any("target_paths" in f.reason for f in spec.findings):
        spec.findings.append(AmbiguityFinding("constraints", "No explicit target_paths referenced.", "warning"))
    spec.ambiguity_score = min(1.0, round(sum(0.35 if f.severity == "blocker" else 0.15 for f in spec.findings), 4))
    return spec, fmt, intent_id


def read_intent_text(repo_root: Path) -> str:
    return _read_planning_file(Path(repo_root), "INTENT.md") or ""
