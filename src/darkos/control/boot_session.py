"""Boot-session logic for `darkos boot`: intent derivation and event/report formatting."""

import inspect
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .run_budget import RunBudget
from .intent import IntentContext, IntentIngestor

DEFAULT_MILESTONE = "M28"
DEFAULT_PHASE = "Phase 28"
DEFAULT_INSTRUCTION = "Execute autonomous TDD repair and verification loop"
_RULE = "------------------------------------------------------------"


def init_alignment_state(state: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Return state with red-thread alignment keys initialized (existing values preserved)."""
    out: Dict[str, Any] = dict(state or {})
    for key, default in (("anchor_id", None), ("alignment_verdict", "aligned"), ("drift_score", 0.0), ("ledger_tip", None)):
        out.setdefault(key, default)
    return out


def resolve_intent(
    target_dir: Path, milestone: str, phase: str, instruction: str
) -> Tuple[str, str, str, IntentContext]:
    """Replace default CLI values with the active planning intent, when present."""
    has_planning = any(
        (target_dir / d / f).is_file()
        for d in ("planning", ".planning")
        for f in ("STATE.md", "INTENT.md")
    )
    ctx = IntentIngestor.extract_active_intent(target_dir) if has_planning else IntentContext()
    if has_planning:
        if milestone == DEFAULT_MILESTONE and ctx.milestone and ctx.milestone != "M1":
            milestone = ctx.milestone
        if phase == DEFAULT_PHASE and ctx.active_phase and ctx.active_phase != "Phase 1":
            phase = ctx.active_phase
        if instruction == DEFAULT_INSTRUCTION and ctx.instruction:
            instruction = ctx.instruction
    return milestone, phase, instruction, ctx


def build_boot_llm_client(args: Any) -> Any:
    """Return an LLM client for boot, or None to keep the runtime default.

    `--mock` yields a deterministic zero-network client; budget flags/env yield a
    GenericLLMClient wired to a shared RunBudget.
    """
    budget: Any = RunBudget.from_env(
        max_tokens=getattr(args, "max_tokens", None),
        max_seconds=getattr(args, "max_seconds", None),
        max_calls=getattr(args, "max_llm_calls", None),
    )
    if getattr(args, "mock", False):
        from .llm_mock import MockLLMClient

        return MockLLMClient(budget=budget)
    cvm_agent = getattr(args, "llm_cvm", None)
    if not cvm_agent and (os.environ.get("DARKOS_LLM_PROVIDER") or "").strip().lower() == "cvm":
        cvm_agent = os.environ.get("DARKOS_CVM_AGENT") or "claude"
    if cvm_agent:
        from ..agents import CvmAgentClient

        return CvmAgentClient(
            agent=cvm_agent,
            model=getattr(args, "model", None),
            backend=getattr(args, "cvm_backend", None) or "auto",
            network=getattr(args, "cvm_network", None) or "allow-agent-only",
            auth=getattr(args, "auth", None) or "auto",
            budget=budget,
        )
    cli_agent = getattr(args, "llm_cli", None)
    if not cli_agent and (os.environ.get("DARKOS_LLM_PROVIDER") or "").strip().lower() == "cli":
        cli_agent = os.environ.get("DARKOS_CLI_AGENT") or "claude"
    if cli_agent:
        from .llm_cli import CliAgentClient

        return CliAgentClient(agent=cli_agent, budget=budget)
    if budget.enabled:
        from .llm import GenericLLMClient

        return GenericLLMClient(budget=budget)
    return None


def format_event(
    node: str, update: Dict[str, Any], milestone: str, phase: str, executor: str
) -> List[str]:
    """Return stdout lines for one phase-transition event."""
    lines: List[str] = []
    if node == "manager":
        status = update.get("status", "")
        if status == "shipped":
            lines.append("🏭 [FACTORY MANAGER] Milestone release shipped successfully.")
        elif status == "halted":
            lines.append("🛑 [FACTORY MANAGER] Status: HALTED | Execution throttled or halted.")
        else:
            lines.append(f"🏭 [FACTORY MANAGER] Status: {status.upper()} | Coordinating milestone {milestone}")
    elif node == "supervisor":
        status = update.get("status", "")
        if status == "phase_complete":
            lines.append(f"📋 [SUPERVISOR] Phase complete: {phase} verification verified.")
        elif status == "halted":
            lines.append("📋 [SUPERVISOR] Status: HALTED | Anti-spinning limit reached.")
        else:
            lines.append(f"📋 [SUPERVISOR] Delegating task for phase: {phase}")
    elif node == "line_lead":
        n = update.get("iteration_count", 0)
        cmd = update.get("command_to_run", "")
        lines.append(f"🔧 [LINE LEAD] Iteration {n}: Proposing verification command: '{cmd}'")
    elif node == "safety_officer":
        score = update.get("security_score", 100)
        verdict = update.get("security_verdict", "pending")
        violations = update.get("security_violations", [])
        results = update.get("test_results", {})
        if verdict == "approved":
            lines.append(f"🛡️  [SAFETY OFFICER] APPROVED (CVSS Score: {score}/100) - Verification command cleared.")
        elif verdict == "rejected":
            lines.append(f"🚨 [SAFETY OFFICER] REJECTED (CVSS Score: {score}/100) - Violations: {violations}")
        if results:
            badge = "PASSED" if results.get("passed", False) else "FAILED"
            tag = results.get("executor", executor)
            lines.append(
                f"🧪 [TEST EXECUTOR] Result: {badge} (Exit Code: {results.get('exit_code', -1)}, "
                f"Duration: {results.get('duration_seconds', 0.0):.2f}s, Sandbox: {tag.upper()})"
            )
    elif node == "spec_gate":
        lines.append(
            f"📐 [SPEC GATE] Ambiguity: {update.get('ambiguity_score', 0.0):.2f} | "
            f"Findings: {update.get('findings', 0)}"
        )
    elif node == "planner_dag":
        lines.append(
            f"🗺️  [PLANNER DAG] Planned {update.get('tasks', 0)} disjoint task(s) "
            f"(spec: {str(update.get('spec_hash', ''))[:8]})"
        )
    elif node == "test_synth":
        lines.append(
            f"🔒 [TEST SYNTH] Locked {update.get('locked_files', 0)} test file(s) "
            f"(Red baseline: {update.get('red_failed', 0)} failed)"
        )
    elif node == "worktree_swarm":
        lines.append(
            f"🐝 [WORKTREE SWARM] Wave {update.get('wave', 0)}: "
            f"{update.get('workers', 0)} worker(s) executed (merged: {update.get('merged', False)})"
        )
    elif node == "release_packager":
        lines.append(
            f"📦 [RELEASE PACKAGER] Branch: {update.get('branch', '')} | "
            f"SHA: {update.get('commit_sha') or 'none'}"
        )
    return lines


def format_banner(target_dir: Path, milestone: str, phase: str, instruction: str,
                  ctx: IntentContext, args: Any) -> List[str]:
    lines = [
        "⚡ [DARK FACTORY] Booting Autonomous Execution Loop ⚡",
        f"  Target Repository : {target_dir}",
        f"  Milestone / Phase : {milestone} / {phase}",
    ]
    if ctx.problem_statement:
        lines.append(f"  Active Intent     : {ctx.problem_statement.splitlines()[0][:80]}")
    if getattr(args, "spec_to_ship", False):
        lines.append(
            f"  Pipeline Mode     : spec-to-ship (ambiguity threshold: {getattr(args, 'ambiguity_threshold', 0.25)})"
        )
    lines += [
        f"  Max Iterations    : {args.max_iterations}",
        f"  Mock Mode         : {args.mock}" + (" (deterministic offline LLM, no network)" if args.mock else ""),
        f"  Sandbox Engine    : {args.executor} (Image: {args.image}, Memory: {args.memory}, CPUs: {args.cpus}, Offline: {not getattr(args, 'allow_network', False)})",
    ]
    if getattr(args, "llm_cli", None):
        lines.append(f"  LLM Provider      : cli ({args.llm_cli})")
    if getattr(args, "test_cmd", ""):
        lines.append(f"  Test Command      : {args.test_cmd}")
    if getattr(args, "test_timeout", None) is not None:
        lines.append(f"  Test Timeout      : {args.test_timeout}s")
    lines += [
        f"  Instruction       : {instruction}",
        _RULE,
    ]
    return lines


def format_result(final_state: Dict[str, Any]) -> Tuple[List[str], int]:
    """Return (stdout lines, exit code) for the final runtime state."""
    status = final_state.get("status", "")
    lines: List[str] = []
    if status == "shipped":
        sha = final_state.get("commit_sha")
        journal = final_state.get("journal_path")
        branch = final_state.get("branch")
        if sha and branch:
            lines.append(f"📝 [GIT COMMITTER] Atomic commit: {sha} on branch {branch} (Journal: {Path(journal).name if journal else 'none'})")
            lines.append(f"🌿 branch {branch} ready; run darkos approve {branch} to merge")
        elif sha:
            lines.append(f"📝 [GIT COMMITTER] Atomic commit: {sha} (Journal: {Path(journal).name if journal else 'none'})")
        elif journal:
            lines.append(f"📝 [GIT COMMITTER] Journal created: {Path(journal).name}")
        lines += [_RULE, "🎉 [DARK FACTORY] Autonomous loop succeeded: Milestone SHIPPED."]
        return lines, 0
    if final_state.get("rolled_back"):
        lines.append("🔄 [SYNTHESIZER] Workspace rolled back to pre-synthesis baseline (non-convergence protection active).")
    lines += [
        _RULE,
        f"⚠️  [DARK FACTORY] Autonomous loop finished with status '{status}'. Errors: {final_state.get('errors', [])}",
    ]
    return lines, 1


def run_spec_to_ship(
    target_dir: Path,
    milestone: str,
    phase: str,
    instruction: str,
    args: Any,
    on_event: Any = None,
    llm_client: Any = None,
    profile: Any = None,
    steer_source: Any = None,
) -> Dict[str, Any]:
    """Execute the 5-phase Spec-to-Ship pipeline for `darkos boot --spec-to-ship`.

    `llm_client` lets a caller (e.g. `darkos make`) supply an already built/wrapped client.
    `profile` is the selected LanguageProfile; when omitted, resolved from args/project.
    """
    from .ship_pipeline import ShipPipeline

    if llm_client is None:
        llm_client = build_boot_llm_client(args)
    if profile is None:
        from ..langs.registry import resolve_selected_profile
        intent_text = ""
        intent = Path(target_dir) / "planning" / "INTENT.md"
        if intent.is_file():
            try:
                intent_text = intent.read_text(encoding="utf-8")
            except OSError:
                intent_text = ""
        from ..langs.registry import UnknownLanguageError
        try:
            profile = resolve_selected_profile(
                lang=getattr(args, "lang", None),
                project=Path(target_dir),
                intent_text=intent_text,
                require_available=True,
            )
        except UnknownLanguageError:
            raise  # never silently fall back to Python on bad/unavailable --lang
        except OSError:
            from ..langs.registry import get_default_profile
            profile = get_default_profile()
    budget: Any = getattr(llm_client, "budget", None) or RunBudget.from_env(
        max_tokens=getattr(args, "max_tokens", None),
        max_seconds=getattr(args, "max_seconds", None),
        max_calls=getattr(args, "max_llm_calls", None),
    )
    # Prefer an explicit --test-cmd; otherwise use the profile's default.
    test_cmd = getattr(args, "test_cmd", "") or ""
    if not test_cmd and profile is not None:
        test_cmd = profile.test_cmd()
    ship_kwargs: Dict[str, Any] = dict(
        ambiguity_threshold=getattr(args, "ambiguity_threshold", 0.25),
        allow_mock_smt=bool(getattr(args, "mock", False) or getattr(args, "allow_mock_smt", False)),
        llm_client=llm_client,
        executor_kind=getattr(args, "executor", "subprocess"),
        budget=budget,
        on_event=on_event,
    )
    params = inspect.signature(ShipPipeline.__init__).parameters
    accepts_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if accepts_kw or "test_cmd" in params:
        ship_kwargs["test_cmd"] = test_cmd
    if accepts_kw or "test_timeout" in params:
        ship_kwargs["test_timeout"] = getattr(args, "test_timeout", None)
    if accepts_kw or "profile" in params:
        ship_kwargs["profile"] = profile
    if steer_source is not None and (accepts_kw or "steer_source" in params):
        ship_kwargs["steer_source"] = steer_source
    pipeline = ShipPipeline(**ship_kwargs)
    return pipeline.run(target_dir, milestone=milestone, phase=phase, instruction=instruction)
