"""Deterministic zero-network LLM client for `darkos boot --mock` (G6).

It never proposes a fix: an empty-files patch makes the loop report non-convergence
honestly instead of pretending a repair shipped.
"""

from typing import Any, Dict, Optional

from .budget import BudgetTracker

MOCK_THOUGHT = "Mock LLM (deterministic, offline): no fix proposed."


class MockLLMClient:
    """Drop-in for GenericLLMClient.complete(); performs no network I/O and no local-server probe."""

    provider = "mock"

    def __init__(self, budget: Optional[BudgetTracker] = None):
        self.budget = budget
        self.calls = 0

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_output: bool = True,
        fallback: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if self.budget is not None:
            self.budget.before_call()
        self.calls += 1
        if self.budget is not None:
            self.budget.record_tokens((len(system_prompt) + len(user_prompt)) // 4)
        if json_output:
            return {"thought": MOCK_THOUGHT, "files": [], "test_command": "pytest -v", "provider": "mock"}
        return {"text": MOCK_THOUGHT, "provider": "mock"}
