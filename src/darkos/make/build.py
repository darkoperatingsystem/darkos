"""Steps 4 and 6: seal the intent anchor and run the spec-to-ship pipeline with live console output."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from ..control.intent_anchor import load_anchor, resolve_hmac_key, verify_anchor
from ..control.intent_refiner import IntentRefiner
from .project import commit_paths


@dataclass
class SealResult:
    ok: bool
    anchor_id: str = ""
    errors: List[str] = field(default_factory=list)


def anchor_state(project: Path) -> str:
    """'ok' | 'absent' | 'stale' (anchor does not verify against the current INTENT.md)."""
    try:
        anchor = load_anchor(project)
    except ValueError:
        return "stale"
    if anchor is None:
        return "absent"
    intent = Path(project) / "planning" / "INTENT.md"
    try:
        ok, _ = verify_anchor(anchor, hmac_key=resolve_hmac_key(), current_intent_bytes=intent.read_bytes())
    except (OSError, ValueError):
        return "stale"
    return "ok" if ok else "stale"


def scaffold_python_layout(project: Path, profile: Optional[Any] = None) -> List[str]:
    """Make a src-layout Python project importable under pytest (tests do `from pkg import x`).

    Without this the red baseline fails with a collection error (exit 2) instead of a real
    test failure (exit 1) and the run halts. Writes pytest.ini only when no pytest config exists.
    Returns the paths written (relative).
    """
    from ..langs.registry import get_default_profile
    prof = profile or get_default_profile()
    root = Path(project)
    intent = root / "planning" / "INTENT.md"
    try:
        text = intent.read_text(encoding="utf-8")
    except OSError:
        return []
    written = prof.scaffold(root, text)
    if written:
        commit_paths(root, written, "Scaffold pytest config for src layout")
    return written


def seal_intent(
    project: Path,
    threshold: float = 0.25,
    allow_mock_smt: bool = False,
    profile: Optional[Any] = None,
) -> SealResult:
    """`darkos intent refine --headless --seal --accept-generated` via the library, then commit."""
    try:
        result = IntentRefiner(ambiguity_threshold=threshold, max_rounds=1, allow_mock_smt=allow_mock_smt).refine(
            Path(project), seal=True, headless=True, accept_generated=True)
    except ValueError as exc:
        return SealResult(False, errors=[str(exc)])
    if not (result.converged and result.sealed_path and result.anchor):
        return SealResult(False, errors=list(result.errors) or [f"ambiguity {result.spec.ambiguity_score} above threshold"])
    commit_paths(Path(project), ["planning/INTENT.md", "planning/intent_anchor.json"], "Seal intent anchor")
    scaffold_python_layout(Path(project), profile=profile)
    return SealResult(True, anchor_id=result.anchor.anchor_id)


class ConsoleRenderer:
    """One line per pipeline event: elapsed, phase, summary."""

    def __init__(self, out: Callable[[str], None] = print, started: Optional[float] = None) -> None:
        self.out, self.t0 = out, started or time.monotonic()
        self.lines: List[str] = []

    def __call__(self, node: str, payload: Dict[str, Any]) -> None:
        secs = int(time.monotonic() - self.t0)
        summary = " ".join(f"{k}={_short(v)}" for k, v in (payload or {}).items())
        line = f"[{secs // 60:02d}:{secs % 60:02d}] {node:<16} {summary}".rstrip()
        self.lines.append(line)
        self.out(line)


def _short(v: Any) -> str:
    s = str(v)
    return s if len(s) <= 60 else s[:57] + "..."


def run_pipeline(
    project: Path,
    args: Any,
    client: Any,
    on_event: Callable[[str, Dict[str, Any]], None],
    profile: Optional[Any] = None,
    steer_source: Optional[Callable[[], Any]] = None,
) -> Dict[str, Any]:
    from ..control.boot_session import run_spec_to_ship
    return run_spec_to_ship(
        Path(project), "M1", "Phase 1", "", args,
        on_event=on_event, llm_client=client, profile=profile, steer_source=steer_source,
    )
