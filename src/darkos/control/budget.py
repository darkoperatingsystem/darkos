"""LLM run budgets (G6): token, wall-clock and call-count ceilings shared by all clients of a run."""

import math
import os
import threading
import time
from typing import Mapping, Optional


class BudgetExceededError(RuntimeError):
    """Raised by the next LLM call after a budget ceiling has been reached."""

    def __init__(self, budget: str, limit: float, used: float):
        self.budget = budget
        self.limit = limit
        self.used = used
        super().__init__(f"Budget exceeded: {budget} (limit {limit:g}, used {used:g})")


def _env_number(env: Mapping[str, str], name: str, cast: type) -> Optional[float]:
    raw = (env.get(name) or "").strip()
    if not raw:
        return None
    try:
        value = cast(raw)
    except ValueError as exc:
        raise ValueError(f"{name} must be a number, got {raw!r}") from exc
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite, got {raw!r}")
    return value if value > 0 else None


def _env_int(env: Mapping[str, str], name: str) -> Optional[int]:
    value = _env_number(env, name, int)
    return None if value is None else int(value)


class BudgetTracker:
    """Counts tokens, calls and elapsed seconds; `before_call()` enforces the ceilings."""

    def __init__(
        self,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[float] = None,
        max_calls: Optional[int] = None,
    ):
        self.max_tokens = max_tokens
        self.max_seconds = max_seconds
        self.max_calls = max_calls
        self.tokens_used = 0
        self.calls = 0
        self._start = time.monotonic()
        self._lock = threading.Lock()

    @classmethod
    def from_env(
        cls,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[float] = None,
        max_calls: Optional[int] = None,
        env: Optional[Mapping[str, str]] = None,
    ) -> "BudgetTracker":
        """Explicit values win over DARKOS_MAX_TOKENS / DARKOS_MAX_SECONDS / DARKOS_MAX_LLM_CALLS."""
        e = os.environ if env is None else env
        return cls(
            max_tokens=max_tokens if max_tokens is not None else _env_int(e, "DARKOS_MAX_TOKENS"),
            max_seconds=max_seconds if max_seconds is not None else _env_number(e, "DARKOS_MAX_SECONDS", float),
            max_calls=max_calls if max_calls is not None else _env_int(e, "DARKOS_MAX_LLM_CALLS"),
        )

    @property
    def enabled(self) -> bool:
        return any(v is not None for v in (self.max_tokens, self.max_seconds, self.max_calls))

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._start

    def remaining_seconds(self) -> float:
        """Seconds until the wall-clock ceiling; inf if no time budget is set."""
        if self.max_seconds is None:
            return float("inf")
        return max(0.0, self.max_seconds - self.elapsed)

    def check(self) -> None:
        """Raise BudgetExceededError if any ceiling is reached (does not count a call)."""
        with self._lock:
            if self.max_tokens is not None and self.tokens_used >= self.max_tokens:
                raise BudgetExceededError("max_tokens", self.max_tokens, self.tokens_used)
            if self.max_seconds is not None and self.elapsed >= self.max_seconds:
                raise BudgetExceededError("max_seconds", self.max_seconds, self.elapsed)
            if self.max_calls is not None and self.calls >= self.max_calls:
                raise BudgetExceededError("max_llm_calls", self.max_calls, self.calls)

    def before_call(self) -> None:
        """Raise BudgetExceededError if any ceiling is reached; otherwise count this call."""
        self.check()
        with self._lock:
            self.calls += 1

    def record_tokens(self, tokens: int, **_kw: object) -> None:
        with self._lock:
            self.tokens_used += max(0, int(tokens))
