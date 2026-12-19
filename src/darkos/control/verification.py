"""
DarkOS Control Layer: verification verdicts derived from real test counts.

A test run's verdict is never taken from exit status alone when pytest's summary is
present: failed/errored tests or zero collected tests make the run a failure.
"""

from dataclasses import dataclass, field
import re
from typing import Any, Dict, Mapping, Optional

_COUNT_RE = re.compile(r"(\d+) (passed|failed|errors?|skipped|xfailed|xpassed)\b")
_SUMMARY_TAIL_RE = re.compile(r"\bin \d+(?:\.\d+)?s\b")
_NO_TESTS_RE = re.compile(r"\bno tests ran\b")
_COUNT_KEYS = ("passed", "failed", "errors", "skipped", "xfailed", "xpassed")


def parse_pytest_summary(output: Optional[str]) -> Optional[Dict[str, int]]:
    """Parses the final pytest summary line. Returns None when no summary is present."""
    if not output:
        return None
    for line in reversed(output.splitlines()):
        if _NO_TESTS_RE.search(line):
            return {**{k: 0 for k in _COUNT_KEYS}, "collected": 0}
        if not _SUMMARY_TAIL_RE.search(line):
            continue
        counts = {k: 0 for k in _COUNT_KEYS}
        for num, word in _COUNT_RE.findall(line):
            key = "errors" if word.startswith("error") else word
            counts[key] += int(num)
        counts["collected"] = sum(counts[k] for k in ("passed", "failed", "errors", "skipped", "xfailed", "xpassed"))
        return counts
    return None


def describe_counts(counts: Optional[Mapping[str, int]]) -> str:
    """Human-readable counts for journals and commit messages."""
    if counts is None:
        return "no pytest summary parsed"
    if counts.get("collected", 0) == 0:
        return "0 tests collected"
    return (
        f"{counts['passed']} passed, {counts['failed']} failed, "
        f"{counts['errors']} errors, {counts['skipped']} skipped"
    )


@dataclass
class Verification:
    passed: bool
    reason: str
    counts: Optional[Dict[str, int]] = field(default=None)

    def as_dict(self) -> Dict[str, Any]:
        return {"passed": self.passed, "reason": self.reason, "counts": self.counts}


def evaluate_verification(test_results: Mapping[str, Any]) -> Verification:
    """Fail-closed verdict: exit status must pass AND the pytest summary (if any) must be clean."""
    exit_code = int(test_results.get("exit_code", 0) or 0)
    passed = bool(test_results.get("passed", exit_code == 0))
    counts = parse_pytest_summary(str(test_results.get("stdout") or ""))
    reason = f"exit code {exit_code}"
    if counts is not None:
        if counts["collected"] == 0:
            passed, reason = False, "0 tests collected"
        elif counts["failed"] or counts["errors"]:
            passed = False
            reason = f"{counts['failed']} failed, {counts['errors']} errors"
    return Verification(passed=passed, reason=reason, counts=counts)
