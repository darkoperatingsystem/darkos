"""Step 3: compact human review of the drafted intent, and the confirmation gate."""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List, Optional

from ..control.anchored_spec import ingest_anchored_spec, read_intent_text
from ..control.budget import BudgetTracker
from ..control.planner_dag import PlannerNode
from ..control.spec_gate import SpecGate
from .preflight import budget_summary


@dataclass
class ReviewInfo:
    score: float
    criteria: List[str] = field(default_factory=list)
    assumptions: List[str] = field(default_factory=list)
    non_goals: List[str] = field(default_factory=list)
    paths: List[str] = field(default_factory=list)
    tasks: Optional[int] = None
    budget: str = ""
    runtime: str = ""
    intent_path: str = ""
    lang: str = "python"


def describe_runtime(args: Any) -> str:
    if getattr(args, "mock", False):
        return "mock (offline, deterministic; cannot write real code)"
    cvm = getattr(args, "llm_cvm", None)
    if cvm:
        agent = cvm if isinstance(cvm, str) else getattr(args, "llm_cli", None) or "claude"
        return (f"agent={agent} in cvm sandbox, backend={getattr(args, 'cvm_backend', None) or 'auto'}, "
                f"network={getattr(args, 'cvm_network', None) or 'default'}, auth={getattr(args, 'auth', None) or 'subscription'}")
    cli = getattr(args, "llm_cli", None)
    return f"agent={cli} via host CLI, auth=subscription login" if cli else "no LLM configured"


def describe_budget(args: Any) -> str:
    b = BudgetTracker.from_env(getattr(args, "max_tokens", None), getattr(args, "max_seconds", None),
                               getattr(args, "max_llm_calls", None))
    if not b.enabled:
        return "n/a (mock)" if getattr(args, "mock", False) else "UNBOUNDED"
    return budget_summary(args)


def build_review(project: Path, args: Any, threshold: float = 0.25) -> ReviewInfo:
    text = read_intent_text(project)
    spec = ingest_anchored_spec(SpecGate(ambiguity_threshold=threshold, allow_mock_smt=True), project, text)[0]
    try:
        tasks: Optional[int] = len(PlannerNode().plan(spec).nodes)
    except Exception:
        tasks = None
    return ReviewInfo(
        score=spec.ambiguity_score, criteria=list(spec.acceptance_criteria),
        assumptions=[ln.strip("- ").strip() for ln in text.splitlines() if "ASSUMPTION:" in ln],
        non_goals=list(spec.non_goals), paths=list(spec.target_paths), tasks=tasks,
        budget=describe_budget(args), runtime=describe_runtime(args),
        lang=getattr(args, "lang", None) or "python",  # resolved earlier in make/build flow
        intent_path=str(Path(project) / "planning" / "INTENT.md"))


def render_review(info: ReviewInfo) -> str:
    def block(title: str, items: List[str]) -> List[str]:
        return [f"{title} ({len(items)})", *[f"  - {i}" for i in items]] if items else [f"{title}: none"]
    lines = ["=== INTENT REVIEW ===", f"Ambiguity score : {info.score:.2f}",
             f"Planned tasks   : {info.tasks if info.tasks is not None else 'n/a'}",
             f"Language        : {info.lang}",
             f"Agent / sandbox : {info.runtime}", f"Budget          : {info.budget}"]
    for title, items in (("Requirements", info.criteria), ("Assumptions", info.assumptions),
                         ("Non-goals", info.non_goals), ("File layout", info.paths)):
        lines += block(title, items)
    lines += [f"Edit the intent at {info.intent_path}; `darkos build <project>` re-runs from the edited file."]
    return "\n".join(lines)


def confirm(yes: bool, question: str) -> Optional[bool]:
    """True = go, False = declined, None = cannot ask (non-TTY without --yes)."""
    if yes:
        return True
    if not sys.stdin.isatty():
        return None
    return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
