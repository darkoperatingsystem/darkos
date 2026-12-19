"""DarkOS Control Layer: LLM support primitives (secret masking, balanced JSON parsing, circuit breaker)."""

import json
import re
import time
from typing import Any, Dict, List


SECRET_PATTERNS: List[re.Pattern] = [
    re.compile(r"sk-[A-Za-z0-9_\-]{20,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9_\-\.]{20,}", re.IGNORECASE),
    re.compile(r"gh[pousr]_[A-Za-z0-9_]{20,}", re.IGNORECASE),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9\-]{10,}", re.IGNORECASE),
    re.compile(r"-----BEGIN\s+[A-Z\s]+PRIVATE\s+KEY-----[\s\S]*?-----END\s+[A-Z\s]+PRIVATE\s+KEY-----"),
    re.compile(r"://[^:\s]+:[^@\s]+@"),
    re.compile(r"(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*['\"][^'\"]+['\"]", re.IGNORECASE),
    re.compile(r"(password|passwd|secret|api[_-]?key|token)\s*[:=]\s*[A-Za-z0-9_\-\.]{8,}", re.IGNORECASE),
]

def strip_secrets(text: Any) -> Any:
    """Masks API keys, tokens, and sensitive credentials from logs and state traces."""
    if not isinstance(text, str):
        return text
    sanitized = text
    for pattern in SECRET_PATTERNS:
        sanitized = pattern.sub("[REDACTED_SECRET]", sanitized)
    return sanitized


def extract_balanced_json(text: str) -> Dict[str, Any]:
    """
    Extracts and parses the first valid balanced JSON object from text,
    properly respecting string literal quotation and backslash escapes.
    Handles markdown code fences and extraneous explanatory prose.
    """
    cleaned = text.strip()

    # 1. Check if wrapped in markdown code fence ```json ... ``` or ``` ... ```
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)\s*```", cleaned, re.IGNORECASE)
    if fence_match:
        fenced_content = fence_match.group(1).strip()
        try:
            parsed = json.loads(fenced_content)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # 2. Balanced brace scanner respecting string literal boundaries and backslash escapes
    i = 0
    n = len(cleaned)
    while i < n:
        if cleaned[i] == "{":
            start = i
            depth = 0
            in_string = False
            escape = False
            j = start
            while j < n:
                char = cleaned[j]
                if in_string:
                    if escape:
                        escape = False
                    elif char == "\\":
                        escape = True
                    elif char == '"':
                        in_string = False
                else:
                    if char == '"':
                        in_string = True
                    elif char == "{":
                        depth += 1
                    elif char == "}":
                        depth -= 1
                        if depth == 0:
                            candidate = cleaned[start : j + 1]
                            try:
                                parsed = json.loads(candidate)
                                if isinstance(parsed, dict):
                                    return parsed
                            except json.JSONDecodeError:
                                # Attempt repair of invalid escape sequences common in LLM outputs (e.g. \d, \s, \{)
                                try:
                                    repaired = re.sub(r'\\([^"\\/bfnrtu])', r'\\\\\1', candidate)
                                    parsed = json.loads(repaired)
                                    if isinstance(parsed, dict):
                                        return parsed
                                except json.JSONDecodeError:
                                    break  # not valid json, resume scanning
                j += 1
        i += 1

    # 3. Final fallback: standard json.loads (raises json.JSONDecodeError if invalid)
    return json.loads(cleaned)


class CircuitBreakerOpenError(RuntimeError):
    """Raised when request is rejected because the circuit breaker is in OPEN state."""
    pass


class CircuitBreaker:
    """
    3-State Circuit Breaker (CLOSED -> OPEN -> HALF_OPEN).
    Prevents hammering failing remote endpoints and wasting time/tokens during outages.
    """

    def __init__(
        self,
        failure_threshold: int = 3,
        recovery_timeout: float = 30.0,
        half_open_success_threshold: int = 1,
    ):
        self.failure_threshold = failure_threshold
        self.recovery_timeout = recovery_timeout
        self.half_open_success_threshold = half_open_success_threshold
        self.state = "CLOSED"
        self.failure_count = 0
        self.success_count = 0
        self.last_failure_time = 0.0
        self.last_state_change = time.time()

    def can_execute(self) -> bool:
        """Determines whether a request is allowed through the circuit breaker."""
        now = time.time()
        if self.state == "CLOSED":
            return True
        elif self.state == "OPEN":
            if now - self.last_failure_time >= self.recovery_timeout:
                self.state = "HALF_OPEN"
                self.last_state_change = now
                self.success_count = 0
                return True
            return False
        elif self.state == "HALF_OPEN":
            return True
        return False

    def record_success(self) -> None:
        """Records a successful request, resetting failures or transitioning from HALF_OPEN to CLOSED."""
        if self.state == "HALF_OPEN":
            self.success_count += 1
            if self.success_count >= self.half_open_success_threshold:
                self.state = "CLOSED"
                self.failure_count = 0
                self.last_state_change = time.time()
        elif self.state == "CLOSED":
            self.failure_count = 0

    def record_failure(self) -> None:
        """Records a failed request, incrementing failures and tripping to OPEN if threshold exceeded."""
        self.last_failure_time = time.time()
        if self.state == "HALF_OPEN":
            self.state = "OPEN"
            self.last_state_change = self.last_failure_time
        elif self.state == "CLOSED":
            self.failure_count += 1
            if self.failure_count >= self.failure_threshold:
                self.state = "OPEN"
                self.last_state_change = self.last_failure_time
