"""Greenfield skeleton: importable stubs so the red baseline fails on tests, not on imports.

The spec-to-ship pipeline requires acceptance tests to collect and fail (exit 1). For a new
project every target module is missing, so the tests die at import (exit 2) and the run halts.
The skeleton step asks the coding agent for minimal stubs with the exact signatures named in
the sealed INTENT.md, each body raising NotImplementedError. Workers later overwrite them.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

from ..langs.registry import get_default_profile
from .project import commit_paths


@dataclass
class SkeletonResult:
    written: List[str] = field(default_factory=list)
    skipped: str = ""
    errors: List[str] = field(default_factory=list)


def target_modules(intent_text: str, profile: Optional[Any] = None) -> List[str]:
    pat = (profile or get_default_profile()).target_path_re
    seen: List[str] = []
    for m in pat.findall(intent_text):
        if m not in seen:
            seen.append(m)
    return seen


def draft_skeleton(project: Path, client: Any, profile: Optional[Any] = None) -> SkeletonResult:
    prof = profile or get_default_profile()
    root = Path(project)
    try:
        intent = (root / "planning" / "INTENT.md").read_text(encoding="utf-8")
    except OSError as exc:
        return SkeletonResult(skipped=f"no INTENT.md ({exc})")
    targets = target_modules(intent, prof)
    if not targets:
        return SkeletonResult(skipped="no src/*.py targets in INTENT.md")
    if any((root / t).is_file() for t in targets):
        return SkeletonResult(skipped="target modules already exist")
    system_prompt, user = prof.skeleton_prompt(targets, intent)
    try:
        resp = client.complete(system_prompt=system_prompt, user_prompt=user, json_output=True)
    except Exception as exc:  # LLM failure is reported, not fatal to make
        return SkeletonResult(errors=[f"skeleton draft failed: {type(exc).__name__}: {exc}"])
    files = resp.get("files", []) if isinstance(resp, dict) else []
    allowed = set(targets)
    result = SkeletonResult()
    for entry in files:
        rel, content = str(entry.get("path", "")).strip(), str(entry.get("content", ""))
        if not prof.safe_skeleton_path(rel, allowed):
            result.errors.append(f"ignored unsafe or unexpected path {rel!r}")
            continue
        err = prof.validate_source(rel, content)
        if err:
            result.errors.append(err)
            continue
        dest = root / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(content, encoding="utf-8")
        result.written.append(rel)
    if result.written:
        commit_paths(root, result.written, "Scaffold importable skeleton")
    return result
