"""
DarkOS Control Layer: Role Definitions
Powered by LangGraph for multi-agent state management.
"""

import operator
from pathlib import Path
from typing import Annotated, Any, Dict, List, NotRequired, Optional, TypedDict

from .executor import BaseExecutor, ExecutorFactory
from .safety import SafetyOfficer
from .synthesizer import CodeSynthesizer
from .verification import evaluate_verification, parse_pytest_summary
from .toolchain import PythonToolchain


# State defined for the LangGraph execution
class FactoryState(TypedDict):
    milestone: str
    active_phase: str
    target_dir: str
    instruction: str
    code_diff: str
    command_to_run: str
    test_results: dict
    security_score: int
    security_verdict: str  # "pending", "approved", "rejected"
    security_violations: List[str]
    errors: Annotated[List[str], operator.add]
    iteration_count: int
    max_iterations: int
    status: str  # "running", "phase_complete", "shipped", "halted"
    history: Annotated[List[str], operator.add]
    spec_hash: NotRequired[Optional[str]]
    task_dag: NotRequired[Optional[Dict[str, Any]]]
    test_lock_hashes: NotRequired[Optional[Dict[str, str]]]
    worktree_results: NotRequired[Optional[List[Dict[str, Any]]]]
    test_timeout: NotRequired[Optional[float]]
    anchor_id: NotRequired[Optional[str]]
    alignment_verdict: NotRequired[Optional[str]]
    drift_score: NotRequired[Optional[float]]
    ledger_tip: NotRequired[Optional[str]]


def factory_manager_node(state: FactoryState) -> Dict[str, Any]:
    """
    Factory Manager: Coordinates overall milestone execution, delegates to supervisors,
    handles high-level throttling (anti-spinning), and shipping.
    """
    iter_count = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 5)
    status = state.get("status", "running")

    # If phase is complete, transition milestone to shipped
    if status == "phase_complete":
        return {
            "status": "shipped",
            "history": ["Factory Manager: Phase verification complete -> Shipped milestone release."],
        }

    # Anti-spinning invariant check
    if iter_count >= max_iters:
        return {
            "status": "halted",
            "errors": [f"Anti-spinning triggered: reached max iterations ({max_iters}) without completion."],
            "history": [f"Factory Manager: Anti-spinning triggered at iteration {iter_count} -> Halted."],
        }

    if status == "halted":
        return {
            "status": "halted",
            "history": ["Factory Manager: Execution halted due to security violation or error."],
        }

    return {
        "status": "running",
        "history": [f"Factory Manager: Delegating milestone {state.get('milestone', '')} to Supervisor."],
    }


def supervisor_node(state: FactoryState) -> Dict[str, Any]:
    """
    Supervisor: Manages a specific phase. Assures spec alignment and triggers Line Leads.
    """
    test_results = state.get("test_results", {})
    iter_count = state.get("iteration_count", 0)
    max_iters = state.get("max_iterations", 5)

    if test_results.get("passed", False):
        return {
            "status": "phase_complete",
            "history": [f"Supervisor: Verification tests passed for {state.get('active_phase', '')}."],
        }

    if iter_count >= max_iters:
        return {
            "status": "halted",
            "errors": [f"Anti-spinning triggered: supervisor reached max iterations ({max_iters})."],
            "history": [f"Supervisor: Max iterations ({max_iters}) reached without passing tests."],
        }

    return {
        "status": "running",
        "history": [f"Supervisor: Assigning phase task ({state.get('active_phase', '')}) to Line Lead."],
    }


def line_lead_node(
    state: FactoryState, llm_client: Optional[Any] = None
) -> Dict[str, Any]:
    """
    Line Lead: The primary executor. Runs the tight TDD loop. Writes code, runs local tests.
    """
    iter_count = state.get("iteration_count", 0) + 1
    max_iters = state.get("max_iterations", 5)
    target_dir = Path(state.get("target_dir", ".")).resolve()

    if iter_count > max_iters:
        rollback_info = CodeSynthesizer.rollback_active(target_dir)
        history_entry = f"Line Lead: Iteration {iter_count} exceeded limit {max_iters}."
        if rollback_info and rollback_info.get("rolled_back") and rollback_info.get("restored_count", 0) > 0:
            history_entry += f" Rolled back {rollback_info['restored_count']} file(s) to pre-synthesis baseline."
        return {
            "iteration_count": iter_count,
            "status": "halted",
            "rolled_back": bool(rollback_info and rollback_info.get("rolled_back")),
            "rollback_info": rollback_info,
            "errors": [f"Anti-spinning triggered: Line Lead iteration {iter_count} exceeds limit {max_iters}."],
            "history": [history_entry],
        }

    # Retain configured command if provided, else default to standard pytest
    cmd = state.get("command_to_run")
    if not cmd:
        cmd = " ".join(PythonToolchain.get_test_command(["-v"]))

    diff = state.get("code_diff", "")
    test_results = state.get("test_results", {})
    instruction = state.get("instruction", "Execute autonomous verification and self-repair loop")

    # If previous test results failed, synthesize a code fix via CodeSynthesizer
    if test_results and not test_results.get("passed", False):
        synth_res = CodeSynthesizer.synthesize_and_apply(
            target_dir=target_dir,
            instruction=instruction,
            test_results=test_results,
            llm_client=llm_client,
        )
        if not synth_res.success:
            err_msg = synth_res.error or "Code synthesis failed without specific error."
            is_security_violation = (
                "Security violation" in err_msg
                or "Safety Officer rejected" in err_msg
                or err_msg.startswith("Budget exceeded")
            )
            rollback_info = None
            if is_security_violation:
                rollback_info = CodeSynthesizer.rollback_active(target_dir)
            history_entry = f"Line Lead: Code synthesis failed at iteration {iter_count}: {err_msg}"
            if rollback_info and rollback_info.get("rolled_back") and rollback_info.get("restored_count", 0) > 0:
                history_entry += f" Rolled back {rollback_info['restored_count']} file(s) to pre-synthesis baseline."
            return {
                "iteration_count": iter_count,
                "status": "halted" if is_security_violation else state.get("status", "running"),
                "rolled_back": bool(rollback_info and rollback_info.get("rolled_back")),
                "rollback_info": rollback_info,
                "errors": [err_msg],
                "history": [history_entry],
            }

        # SECURITY: synth_res.proposed_command is LLM output and is never trusted as the
        # verification command; `cmd` stays the trusted config/state/default command.
        diff = f"+ [Synthesized fix for {len(synth_res.patches)} files]\n" + "\n".join(
            f"+ {p.file_path}" for p in synth_res.patches
        )
        return {
            "iteration_count": iter_count,
            "command_to_run": cmd,
            "code_diff": diff,
            "security_verdict": "pending",
            "history": [
                f"Line Lead: Iteration {iter_count} synthesized fix for {len(synth_res.patches)} file(s). Thought: {synth_res.thought}"
            ],
        }

    return {
        "iteration_count": iter_count,
        "command_to_run": cmd,
        "code_diff": diff,
        "security_verdict": "pending",
        "history": [f"Line Lead: Iteration {iter_count} proposed verification command: '{cmd}'."],
    }


def safety_officer_node(
    state: FactoryState, executor: Optional[BaseExecutor] = None
) -> Dict[str, Any]:
    """
    Safety Officer: The dual-gate introspection node.
    Enforces Grade-A security, verifies no shell injections,
    and halts production (throttles) if prohibited patterns are detected.
    """
    cmd = state.get("command_to_run", "")
    diff = state.get("code_diff", "")
    target_dir = state.get("target_dir", ".")

    is_approved, score, violations = SafetyOfficer.audit(command=cmd, code_diff=diff)

    if not is_approved:
        return {
            "security_score": score,
            "security_verdict": "rejected",
            "security_violations": violations,
            "status": "halted",
            "errors": violations,
            "history": [f"Safety Officer: REJECTED execution (Score: {score}/100). Violations: {violations}"],
        }

    # If approved and command exists, execute it via configured executor
    test_results: Dict[str, Any] = {}
    if cmd:
        exec_engine = executor or ExecutorFactory.get_executor(kind="auto")
        timeout = state.get("test_timeout")
        if timeout is not None:
            raw_res = exec_engine.run_command(command=cmd, cwd=Path(target_dir), timeout_seconds=float(timeout))
        else:
            raw_res = exec_engine.run_command(command=cmd, cwd=Path(target_dir))
        test_results = dict(raw_res)
        outcome = evaluate_verification(test_results)
        test_results["passed"] = outcome.passed
        test_results["verification"] = outcome.as_dict()
        previous = state.get("test_results") or {}
        if previous and not evaluate_verification(previous).passed and outcome.counts is not None:
            red = parse_pytest_summary(str(previous.get("stdout") or ""))
            test_results["red_green"] = {
                "red_failed": (red["failed"] + red["errors"]) if red else None,
                "green_passed": outcome.counts["passed"],
                "green_failed": outcome.counts["failed"] + outcome.counts["errors"],
            }

    exec_tag = test_results.get("executor", "subprocess")
    return {
        "security_score": score,
        "security_verdict": "approved",
        "security_violations": [],
        "test_results": test_results,
        "history": [
            f"Safety Officer: APPROVED (Score: {score}/100). Execution passed: {test_results.get('passed', False)} (Executor: {exec_tag})"
        ],
    }
