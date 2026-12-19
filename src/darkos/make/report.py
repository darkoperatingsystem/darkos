"""Step 7: plain-language run report written under .darkos/runs/<id>/REPORT.md."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

EXIT_SHIPPED, EXIT_FAILED, EXIT_USAGE, EXIT_ABORTED, EXIT_BUDGET_EXCEEDED = 0, 1, 2, 130, 3


@dataclass
class ReportData:
    project: Path
    status: str                      # shipped | spec_ambiguous | env_error | preflight_failed | gate_lock_violation | halted | failed | aborted
    state: Dict[str, Any] = field(default_factory=dict)
    error: str = ""
    tokens: int = 0
    calls: int = 0
    seconds: float = 0.0
    steering: List[Tuple[str, str]] = field(default_factory=list)
    phase: str = ""
    budget: str = ""                 # effective ceilings with their source, from budget_summary()
    measured_tokens: Optional[bool] = None  # True=real API counts, False=estimated, None=unknown


_ENV_VERIFIER = re.compile(r"darklang verifier not found|darklang_bin", re.IGNORECASE)
_ENV_RUNTIME = re.compile(r"(docker|podman|cvm)\b.*(not found|not reachable|cannot connect|unavailable|no such file)|"
                          r"(not found|cannot connect|unavailable).*\b(docker|podman|cvm)\b", re.IGNORECASE | re.DOTALL)


def classify_status(status: str, errors: List[str]) -> str:
    """Re-label halts caused by the environment (missing tools) so they are not read as bad specs."""
    if status not in ("halted", "spec_ambiguous"):
        return status
    blob = " ".join(errors)
    if _ENV_VERIFIER.search(blob):
        return "env_error"
    if _ENV_RUNTIME.search(blob):
        return "preflight_failed"
    return status


_NOISE = {"llm_call_start", "llm_call_end", "llm_call_progress", "steer", "paused", "resumed", "run_finished"}


def _events(run_path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    try:
        text = (Path(run_path) / "events.jsonl").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return rows
    for line in text.splitlines():
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            rows.append(obj)
    return rows


def derive_progress(events: List[Dict[str, Any]]) -> Tuple[Optional[str], Optional[float]]:
    """(last pipeline phase, latest ambiguity score) from run events."""
    phase: Optional[str] = None
    score: Optional[float] = None
    for ev in events:
        kind, pl = str(ev.get("kind", "")), ev.get("payload") or {}
        if kind not in _NOISE:
            phase = kind
        if isinstance(pl, dict):
            for key in ("ambiguity_score", "score"):
                if isinstance(pl.get(key), (int, float)):
                    score = float(pl[key])
                    break
    return phase, score


def final_state(status: str) -> str:
    """Map a pipeline status to a steering RunDir final state."""
    return {"shipped": "shipped", "aborted": "aborted", "failed": "failed"}.get(status, "halted")


def exit_code(status: str) -> int:
    return {"shipped": EXIT_SHIPPED, "aborted": EXIT_ABORTED, "budget_exceeded": EXIT_BUDGET_EXCEEDED}.get(status, EXIT_FAILED)


def explain(status: str, errors: List[str]) -> str:
    blob = " ".join(errors).lower()
    if status == "shipped":
        return "The run completed successfully and the changes were shipped to a release branch."
    if status == "env_error":
        return ("The build environment is missing a required tool, so the run could not verify the spec. This is not a "
                "problem with your intent. Build the DarkLang verifier with `darkos bootstrap --apply --build-darklang` "
                "(or set DARKLANG_BIN), or pass --allow-mock-smt to skip real SMT verification, then rebuild.")
    if status == "preflight_failed":
        return ("The environment failed a pre-flight check (a required tool or runtime is missing or unreachable). "
                "Your intent is fine. Fix the item named in the errors below, run `darkos make --check`, then rebuild.")
    if status == "spec_ambiguous":
        return "The spec gate found the intent too ambiguous to build. Edit planning/INTENT.md (measurable criteria, backticked paths, non-goals), then rebuild."
    if status == "gate_lock_violation":
        return "A worker tried to change a locked test or protected gate file. Nothing was merged. Narrow the intent or add non-goals, then rebuild."
    if status == "budget_exceeded":
        return ("The run was stopped because the wall-clock or token budget was exhausted. "
                "Some phases may have completed; see the phase and spend summary above. "
                "Raise --max-seconds/--budget-time, --max-tokens/--budget-tokens, or --max-llm-calls and rebuild.")
    if "budget" in blob and "exceed" in blob:
        return "The token/time/call budget ran out. Raise --max-tokens/--max-seconds/--max-llm-calls and rebuild."
    if status == "aborted":
        return "The run was halted by steering. Nothing was shipped; the project is intact."
    if status == "failed":
        return "The run crashed before the pipeline could finish; see the error below."
    return "A worker's tests failed or a pipeline phase halted. Review the errors below, adjust planning/INTENT.md if needed, and rebuild."


def next_commands(data: ReportData) -> List[str]:
    cmds = [f"darkos approve --latest --repo {data.project}"] if data.status == "shipped" else []
    return cmds + [f"darkos build {data.project}", "darkos watch"]


def render_report(data: ReportData, events: Optional[List[Dict[str, Any]]] = None) -> str:
    st = data.state
    ev_phase, ev_score = derive_progress(events or [])
    phase = data.phase or ev_phase or st.get("active_phase") or ("none (stopped before any pipeline phase)" if events is not None else "not recorded")
    score = st.get("ambiguity_score", ev_score)
    score_txt = f"{score}" if score is not None else "not computed (stopped before the spec gate)"
    errors = [str(e) for e in st.get("errors", [])] + ([data.error] if data.error else [])
    lines = ["# darkos run report", "", f"- Project: {data.project}", f"- Status: {data.status}",
             f"- Phase reached: {phase}",
             f"- Ambiguity: {score_txt}",
             f"- Budget in effect: {data.budget or 'not recorded'}",
             f"- LLM use: {data.tokens} tokens"
             + (" (measured)" if data.measured_tokens is True else " (estimated)" if data.measured_tokens is False else "")
             + f", {data.calls} calls, {data.seconds:.0f}s"]
    if data.status == "shipped":
        lines += [f"- Branch: {st.get('branch')}", f"- Commit: {st.get('commit_sha')}"]
    lines += ["", "## What happened", explain(data.status, errors), ""]
    if errors:
        lines += ["## Errors", *[f"- {e}" for e in errors], ""]
    lines += ["## Steering messages received"]
    lines += [f"- {a}: {m}" for a, m in data.steering] or ["- none"]
    lines += ["", "## Next commands", *[f"    {c}" for c in next_commands(data)], ""]
    return "\n".join(lines)


def write_report(run_path: Path, data: ReportData) -> Path:
    path = Path(run_path) / "REPORT.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_report(data, _events(run_path)), encoding="utf-8")
    return path
