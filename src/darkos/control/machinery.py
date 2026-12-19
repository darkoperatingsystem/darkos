"""
DarkOS Control Layer: Machinery & Automation Loops
Defines the LangGraph StateGraph to drive automation, run loops, and measure production.
"""

from typing import Any, Dict, Optional

try:
    from langgraph.graph import StateGraph, END
except ImportError:
    from .graph import StateGraph, END

from . import roles
from .executor import BaseExecutor
from .roles import FactoryState


def build_factory_machinery(
    checkpointer: Optional[Any] = None,
    executor: Optional[BaseExecutor] = None,
    llm_client: Optional[Any] = None,
) -> Any:
    """
    Constructs the LangGraph machinery for autonomous lights-out factory operations.
    """
    workflow = StateGraph(FactoryState)

    # Add Nodes with dynamic delegation and executor/llm injection
    def _invoke_line_lead(state: FactoryState) -> Dict[str, Any]:
        try:
            return roles.line_lead_node(state, llm_client=llm_client)
        except TypeError:
            return roles.line_lead_node(state)

    def _invoke_safety_officer(state: FactoryState) -> Dict[str, Any]:
        try:
            return roles.safety_officer_node(state, executor=executor)
        except TypeError:
            return roles.safety_officer_node(state)

    def _manager(state: FactoryState) -> Dict[str, Any]:
        if state.get("alignment_verdict") == "off_course":
            return {
                "status": "halted",
                "alignment_verdict": "off_course",
                "history": ["Factory Manager: Red-thread alignment off_course -> Halted."],
            }
        return roles.factory_manager_node(state)

    workflow.add_node("manager", _manager)
    workflow.add_node("supervisor", lambda state: roles.supervisor_node(state))
    workflow.add_node("line_lead", _invoke_line_lead)
    workflow.add_node("safety_officer", _invoke_safety_officer)

    # Define Entry Point
    workflow.set_entry_point("manager")

    # Manager decides whether to route to supervisor or terminate (if shipped/halted)
    def manager_gate(state: FactoryState) -> str:
        if state.get("status") in ("shipped", "halted") or state.get("alignment_verdict") == "off_course":
            return END
        return "supervisor"

    workflow.add_conditional_edges(
        "manager",
        manager_gate,
        {
            "supervisor": "supervisor",
            END: END,
        },
    )

    # Supervisor decides if phase is complete, iteration limit breached, or delegates to Line Lead
    def phase_gate(state: FactoryState) -> str:
        if state.get("status") in ("phase_complete", "shipped", "halted") or (
            state.get("iteration_count", 0) >= state.get("max_iterations", 5)
        ):
            return "manager"
        return "line_lead"

    workflow.add_conditional_edges(
        "supervisor",
        phase_gate,
        {
            "manager": "manager",
            "line_lead": "line_lead",
        },
    )

    # Line Lead sends proposed code/command to Safety Officer
    workflow.add_edge("line_lead", "safety_officer")

    # Safety Officer decides if we escalate to manager (on rejection/halt) or return to supervisor
    def safety_gate(state: FactoryState) -> str:
        if state.get("status") == "halted" or state.get("security_verdict") == "rejected":
            return "manager"
        return "supervisor"

    workflow.add_conditional_edges(
        "safety_officer",
        safety_gate,
        {
            "manager": "manager",
            "supervisor": "supervisor",
        },
    )

    if checkpointer is not None:
        return workflow.compile(checkpointer=checkpointer)
    return workflow.compile()
