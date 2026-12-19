"""Phase 68.1: Empirical telemetry miner for Standard 13 journals and run logs."""

from __future__ import annotations

from collections import Counter
import json
import logging
from pathlib import Path
import posixpath
import re
from typing import Dict, List, Optional, Union

from .models import RunTelemetryRecord, TelemetrySummary

logger = logging.getLogger(__name__)

TELEMETRY_LOG_REL = Path("planning/telemetry_runs.jsonl")

_DATE_RE = re.compile(r"^\*\*Date:\*\*\s*(.+?)\s*$", re.MULTILINE)
_MILESTONE_RE = re.compile(r"^\*\*Milestone:\*\*\s*(.+?)\s*$", re.MULTILINE)
_PHASE_RE = re.compile(r"^\*\*Active Phase:\*\*\s*(.+?)\s*$", re.MULTILINE)
_VERDICT_RE = re.compile(
    r"^\*\*Verification Verdict:\*\*\s*(PASSED|FAILED)(?:\s*\(([^)]*)\))?",
    re.MULTILINE | re.IGNORECASE,
)
_EXIT_CODE_RE = re.compile(r"Exit\s+Code:\s*(-?\d+)", re.IGNORECASE)
_DURATION_RE = re.compile(r"Duration:\s*([0-9]+(?:\.[0-9]+)?)s", re.IGNORECASE)
_BUDGET_TYPE_RE = re.compile(r"budget\s+exceeded:\s*([a-zA-Z0-9_-]+)", re.IGNORECASE)
_BUDGET_KW_RE = re.compile(r"BudgetExceededError|budget[\s_]+exceeded", re.IGNORECASE)
_CONFLICT_KW_RE = re.compile(r"(?:merge_conflict|\bconflict(?:s|ed)?\b)", re.IGNORECASE)
_CONFLICT_FILE_RE = re.compile(r"conflict[^\n`]*?`([^`\s]+[/\\][^`\s]+)`", re.IGNORECASE)
_AMBIGUOUS_KW_RE = re.compile(r"\bspec_ambiguous\b", re.IGNORECASE)
_AMBIGUITY_SCORE_RE = re.compile(
    r"ambiguity(?:_score|\s+score)?\s*[:=]\s*([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE
)
_STRUCT_BUDGET_RE = re.compile(r"^\*\*Budget\s+Exceeded:\*\*\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
_STRUCT_FAILURE_RE = re.compile(r"^\*\*Failure\s+Reasons?:\*\*\s*(.+?)\s*$", re.MULTILINE | re.IGNORECASE)
_EMPTY_META_VALS = frozenset({"", "none", "n/a", "na", "false", "0", "-"})


def _norm_rel(path: str) -> str:
    norm = posixpath.normpath(path.strip().replace("\\", "/"))
    return norm[2:] if norm.startswith("./") else norm


def _sorted_counts(counter: Counter[str]) -> Dict[str, int]:
    return dict(sorted(counter.items(), key=lambda kv: (-kv[1], kv[0])))


def _parse_journal_markdown(path: Path, repo_root: Path) -> Optional[RunTelemetryRecord]:
    """Parse one Standard 13 process journal into a RunTelemetryRecord."""
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Failed to read journal %s: %s", path, exc)
        return None

    date_m, mile_m, phase_m = _DATE_RE.search(text), _MILESTONE_RE.search(text), _PHASE_RE.search(text)
    verdict_m = _VERDICT_RE.search(text)
    passed, exit_code, duration_seconds = True, 0, 0.0
    if verdict_m:
        passed = verdict_m.group(1).upper() == "PASSED"
        details = verdict_m.group(2) or ""
        ec_m, dur_m = _EXIT_CODE_RE.search(details), _DURATION_RE.search(details)
        if ec_m:
            exit_code = int(ec_m.group(1))
        if dur_m:
            duration_seconds = float(dur_m.group(1))

    failure_reasons: List[str] = []
    budget_exceeded: Optional[str] = None
    conflict_files: List[str] = []
    seen_cf: set[str] = set()

    def _add_reason(reason: str) -> None:
        if reason and reason not in failure_reasons:
            failure_reasons.append(reason)

    def _scan_failure_text(fragment: str) -> bool:
        nonlocal budget_exceeded
        matched = False
        btype_m = _BUDGET_TYPE_RE.search(fragment)
        if btype_m or _BUDGET_KW_RE.search(fragment):
            budget_exceeded = budget_exceeded or (btype_m.group(1).strip() if btype_m else "budget_exceeded")
            _add_reason("budget_exceeded")
            matched = True
        if _CONFLICT_KW_RE.search(fragment):
            _add_reason("merge_conflict")
            matched = True
            for cf_m in _CONFLICT_FILE_RE.finditer(fragment):
                norm = _norm_rel(cf_m.group(1))
                if norm not in seen_cf:
                    seen_cf.add(norm)
                    conflict_files.append(norm)
        if _AMBIGUOUS_KW_RE.search(fragment):
            _add_reason("spec_ambiguous")
            matched = True
        return matched

    sb_m = _STRUCT_BUDGET_RE.search(text)
    if sb_m and sb_m.group(1).strip().lower() not in _EMPTY_META_VALS:
        budget_exceeded = sb_m.group(1).strip()
        _add_reason("budget_exceeded")
    for sf_m in _STRUCT_FAILURE_RE.finditer(text):
        raw_val = sf_m.group(1).strip()
        if raw_val.lower() not in _EMPTY_META_VALS and not _scan_failure_text(raw_val):
            _add_reason(raw_val)
    if not passed:
        _scan_failure_text(text)

    ambiguity_score: Optional[float] = None
    amb_m = _AMBIGUITY_SCORE_RE.search(text)
    if amb_m:
        try:
            ambiguity_score = float(amb_m.group(1))
        except ValueError as exc:
            logger.warning("Invalid ambiguity score in %s: %s", path, exc)

    if not passed and not failure_reasons:
        failure_reasons.append("verification_failed")

    return RunTelemetryRecord(
        source=path.relative_to(repo_root).as_posix(),
        timestamp=date_m.group(1).strip() if date_m else "",
        milestone=mile_m.group(1).strip() if mile_m else "",
        phase=phase_m.group(1).strip() if phase_m else "",
        passed=passed,
        exit_code=exit_code,
        duration_seconds=duration_seconds,
        budget_exceeded=budget_exceeded,
        ambiguity_score=ambiguity_score,
        conflict_files=conflict_files,
        failure_reasons=failure_reasons,
    )


class TelemetryMiner:
    """Mines factory execution telemetry from journals and JSONL run logs."""

    @classmethod
    def mine_journals(cls, repo_path: Union[Path, str]) -> List[RunTelemetryRecord]:
        """Parse Standard 13 metadata and failure signals from journal/*.md."""
        root = Path(repo_path)
        journal_dir = root / "journal"
        if not journal_dir.is_dir():
            return []
        records: List[RunTelemetryRecord] = []
        for entry in sorted(journal_dir.glob("*.md")):
            if entry.name.lower() == "readme.md" or not entry.is_file():
                continue
            record = _parse_journal_markdown(entry, root)
            if record is not None:
                records.append(record)
        return records

    @classmethod
    def mine_run_logs(cls, repo_path: Union[Path, str]) -> List[RunTelemetryRecord]:
        """Load RunTelemetryRecord entries from planning/telemetry_runs.jsonl."""
        log_path = Path(repo_path) / TELEMETRY_LOG_REL
        if not log_path.is_file():
            return []
        try:
            raw_lines = log_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Failed to read telemetry log %s: %s", log_path, exc)
            return []

        records: List[RunTelemetryRecord] = []
        for lineno, line in enumerate(raw_lines, start=1):
            stripped = line.strip()
            if not stripped:
                continue
            try:
                payload = json.loads(stripped)
            except json.JSONDecodeError as exc:
                logger.warning("Malformed JSONL at %s:%d: %s", log_path, lineno, exc)
                continue
            if not isinstance(payload, dict):
                logger.warning("Non-object JSONL record at %s:%d", log_path, lineno)
                continue
            try:
                records.append(RunTelemetryRecord.from_dict(payload))
            except (TypeError, ValueError, KeyError) as exc:
                logger.warning("Invalid telemetry record at %s:%d: %s", log_path, lineno, exc)
        return records

    @classmethod
    def record_run(cls, repo_path: Union[Path, str], record: RunTelemetryRecord) -> Path:
        """Append one compact JSON line to planning/telemetry_runs.jsonl."""
        log_path = Path(repo_path) / TELEMETRY_LOG_REL
        log_path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(record.to_dict(), sort_keys=True, separators=(",", ":"))
        with log_path.open("a", encoding="utf-8") as handle:
            handle.write(line + "\n")
        return log_path

    @classmethod
    def mine_all(cls, repo_path: Union[Path, str]) -> List[RunTelemetryRecord]:
        """Combine mined journal records with structured JSONL run log records."""
        return cls.mine_journals(repo_path) + cls.mine_run_logs(repo_path)

    @classmethod
    def summarize(
        cls, repo_path: Union[Path, str], records: Optional[List[RunTelemetryRecord]] = None
    ) -> TelemetrySummary:
        """Aggregate empirical metrics across mined or supplied run records."""
        items = cls.mine_all(repo_path) if records is None else list(records)
        total_runs = len(items)
        if total_runs == 0:
            return TelemetrySummary(0, 0, 0, 0.0, 0.0, 0, 0.0, 0, 0)

        passed_runs = sum(1 for r in items if r.passed)
        total_tokens = sum(r.tokens_used for r in items)
        budget_counts: Counter[str] = Counter()
        conflict_counts: Counter[str] = Counter()
        failure_counts: Counter[str] = Counter()
        ambiguity_scores: List[float] = []

        for rec in items:
            if rec.budget_exceeded:
                budget_counts[str(rec.budget_exceeded)] += 1
            for cf in rec.conflict_files:
                if str(cf).strip():
                    conflict_counts[_norm_rel(str(cf))] += 1
            for reason in rec.failure_reasons:
                if str(reason).strip():
                    failure_counts[str(reason).strip()] += 1
            if rec.ambiguity_score is not None:
                ambiguity_scores.append(float(rec.ambiguity_score))

        avg_amb = round(sum(ambiguity_scores) / len(ambiguity_scores), 4) if ambiguity_scores else None
        return TelemetrySummary(
            total_runs=total_runs,
            passed_runs=passed_runs,
            failed_runs=total_runs - passed_runs,
            pass_rate=round(passed_runs / total_runs, 4),
            avg_duration_seconds=round(sum(r.duration_seconds for r in items) / total_runs, 4),
            total_tokens_used=total_tokens,
            avg_tokens_per_run=round(total_tokens / total_runs, 2),
            total_llm_calls=sum(r.llm_calls for r in items),
            budget_halts=sum(budget_counts.values()),
            budget_halt_types=_sorted_counts(budget_counts),
            conflict_hotspots=_sorted_counts(conflict_counts),
            recurring_failures=_sorted_counts(failure_counts),
            avg_ambiguity_score=avg_amb,
        )
