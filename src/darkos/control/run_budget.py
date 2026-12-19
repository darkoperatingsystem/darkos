"""Per-run shared budget with hierarchical children (B1: run budget).

One RunBudget root per darkos make/build run.  Phase children created with
reserve()/child() share the same wall-clock deadline and counters so that
all phases collectively cannot exceed the global ceiling.
"""

from __future__ import annotations

import os
import threading
import time
from typing import Mapping, Optional

from .budget import BudgetExceededError


# ---------------------------------------------------------------------------
# Parse helpers
# ---------------------------------------------------------------------------

def parse_budget_time(s: str) -> float:
    """Parse '90', '90s', '5m', '1.5h' -> seconds."""
    s = s.strip().lower()
    if s.endswith("h"):
        return float(s[:-1]) * 3600.0
    if s.endswith("m"):
        return float(s[:-1]) * 60.0
    if s.endswith("s"):
        return float(s[:-1])
    return float(s)


def parse_budget_tokens(s: str) -> int:
    """Parse '100', '3k', '3K', '2M', '2m' -> int tokens."""
    s = s.strip()
    suffix = s[-1].upper() if s and s[-1].upper() in ("K", "M") else ""
    base = s[:-1] if suffix else s
    val = float(base)
    if suffix == "K":
        val *= 1_000.0
    elif suffix == "M":
        val *= 1_000_000.0
    return int(val)


# ---------------------------------------------------------------------------
# Internal shared state
# ---------------------------------------------------------------------------

class _Root:
    """Shared mutable state owned by the root RunBudget."""

    __slots__ = ("start", "tokens_used", "calls", "cost_usd", "has_measured",
                 "_lock", "_warned_estimated")

    def __init__(self) -> None:
        self.start: float = time.monotonic()
        self.tokens_used: int = 0
        self.calls: int = 0
        self.cost_usd: float = 0.0
        self.has_measured: bool = False
        self._lock: threading.Lock = threading.Lock()
        self._warned_estimated: bool = False


# ---------------------------------------------------------------------------
# RunBudget
# ---------------------------------------------------------------------------

class RunBudget:
    """Single shared budget for a complete darkos make/build run.

    Create one root budget per run; children share the same clock and counters.
    Children created with child()/reserve() have optional soft token ceilings
    but always enforce the root hard ceiling.  Thread-safe.
    """

    def __init__(
        self,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[float] = None,
        max_calls: Optional[int] = None,
        max_cost_usd: Optional[float] = None,
        allow_estimated_tokens: bool = False,
        *,
        _root: Optional[_Root] = None,
        _ceiling_tokens: Optional[int] = None,
    ) -> None:
        if _root is None:
            # Root constructor (public API)
            self._root_data: _Root = _Root()
            self._max_tokens_hard: Optional[int] = max_tokens
            self._max_seconds: Optional[float] = max_seconds
            self._max_calls: Optional[int] = max_calls
            self._max_cost_usd: Optional[float] = max_cost_usd
            self._allow_estimated: bool = allow_estimated_tokens
            self._ceiling_tokens: Optional[int] = None
        else:
            # Child constructor (internal)
            self._root_data = _root
            self._max_tokens_hard = max_tokens
            self._max_seconds = max_seconds
            self._max_calls = max_calls
            self._max_cost_usd = max_cost_usd
            self._allow_estimated = allow_estimated_tokens
            self._ceiling_tokens = _ceiling_tokens
        self._local_tokens: int = 0  # tokens recorded through this node specifically

    # ------------------------------------------------------------------
    # BudgetTracker-compatible properties
    # ------------------------------------------------------------------

    @property
    def max_tokens(self) -> Optional[int]:
        """Effective token ceiling for this budget node (soft child or global hard)."""
        if self._ceiling_tokens is not None and self._max_tokens_hard is not None:
            return min(self._ceiling_tokens, self._max_tokens_hard)
        return self._ceiling_tokens if self._ceiling_tokens is not None else self._max_tokens_hard

    @property
    def max_seconds(self) -> Optional[float]:
        return self._max_seconds

    @property
    def max_calls(self) -> Optional[int]:
        return self._max_calls

    @property
    def tokens_used(self) -> int:
        """Global total tokens used by all budget nodes in this run."""
        return self._root_data.tokens_used

    @property
    def calls(self) -> int:
        """Global total LLM calls made in this run."""
        return self._root_data.calls

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._root_data.start

    @property
    def enabled(self) -> bool:
        return any(v is not None for v in (self._max_tokens_hard, self._max_seconds, self._max_calls))

    @property
    def has_measured_tokens(self) -> bool:
        return self._root_data.has_measured

    @property
    def cost_usd(self) -> float:
        return self._root_data.cost_usd

    @property
    def local_tokens(self) -> int:
        """Tokens recorded specifically through this budget node (per-worker counter)."""
        return self._local_tokens

    # ------------------------------------------------------------------
    # Remaining budget
    # ------------------------------------------------------------------

    def remaining_seconds(self) -> float:
        if self._max_seconds is None:
            return float("inf")
        return max(0.0, self._max_seconds - self.elapsed)

    def remaining_tokens(self) -> int:
        eff = self.max_tokens
        if eff is None:
            return 2**31
        return max(0, eff - self._root_data.tokens_used)

    def subprocess_timeout(self, default: Optional[float] = None) -> Optional[float]:
        """Return min(default, remaining_seconds()); None only if no time budget and default=None."""
        remaining = self.remaining_seconds()
        if remaining == float("inf"):
            return default
        clamped = max(0.5, remaining)  # never give a 0s timeout; keep a floor for cleanup
        return min(clamped, default) if default is not None else clamped

    # ------------------------------------------------------------------
    # Enforcement
    # ------------------------------------------------------------------

    def check(self) -> None:
        """Raise BudgetExceededError if any ceiling is reached (does not count a call)."""
        rd = self._root_data
        with rd._lock:
            elapsed = time.monotonic() - rd.start
            if self._max_seconds is not None and elapsed >= self._max_seconds:
                raise BudgetExceededError("max_seconds", self._max_seconds, elapsed)
            # The token ceiling is always enforced, on measured or estimated counts: it is a
            # safety limit, and estimates (prompt length / 4) are the conservative fallback.
            eff = self.max_tokens
            if eff is not None and rd.tokens_used >= eff:
                raise BudgetExceededError("max_tokens", eff, rd.tokens_used)
            if self._max_calls is not None and rd.calls >= self._max_calls:
                raise BudgetExceededError("max_llm_calls", self._max_calls, rd.calls)

    def before_call(self) -> None:
        """BudgetTracker-compatible: raise if any ceiling is reached, then count this call."""
        self.check()
        with self._root_data._lock:
            self._root_data.calls += 1

    def record_tokens(
        self,
        tokens: int,
        measured: bool = False,
        cost_usd: Optional[float] = None,
        **_kw: object,
    ) -> None:
        """Record token usage.  measured=True when taken from real API response."""
        t = max(0, int(tokens))
        rd = self._root_data
        with rd._lock:
            rd.tokens_used += t
            if measured:
                rd.has_measured = True
            if cost_usd is not None:
                rd.cost_usd += float(cost_usd)
        self._local_tokens += t

    # ------------------------------------------------------------------
    # Hierarchy
    # ------------------------------------------------------------------

    def reserve(self, name: str, share: float) -> "RunBudget":
        """Reserve a named fraction of remaining tokens as a soft ceiling for a phase."""
        return self.child(share)

    def child(self, share: float) -> "RunBudget":
        """Create a child sharing this budget's root; optional soft token ceiling = share * remaining."""
        rd = self._root_data
        ceiling: Optional[int] = None
        if self._max_tokens_hard is not None:
            with rd._lock:
                remaining = max(0, self._max_tokens_hard - rd.tokens_used)
            ceiling = rd.tokens_used + int(remaining * min(1.0, max(0.0, share)))
        return RunBudget(
            max_tokens=self._max_tokens_hard,
            max_seconds=self._max_seconds,
            max_calls=self._max_calls,
            max_cost_usd=self._max_cost_usd,
            allow_estimated_tokens=self._allow_estimated,
            _root=rd,
            _ceiling_tokens=ceiling,
        )

    # ------------------------------------------------------------------
    # Factory
    # ------------------------------------------------------------------

    @classmethod
    def from_env(
        cls,
        max_tokens: Optional[int] = None,
        max_seconds: Optional[float] = None,
        max_calls: Optional[int] = None,
        env: Optional[Mapping[str, str]] = None,
    ) -> "RunBudget":
        """Like BudgetTracker.from_env: explicit values override DARKOS_MAX_* env vars."""
        from .budget import _env_int, _env_number
        e = os.environ if env is None else env
        return cls(
            max_tokens=max_tokens if max_tokens is not None else _env_int(e, "DARKOS_MAX_TOKENS"),
            max_seconds=max_seconds if max_seconds is not None else _env_number(e, "DARKOS_MAX_SECONDS", float),
            max_calls=max_calls if max_calls is not None else _env_int(e, "DARKOS_MAX_LLM_CALLS"),
        )
