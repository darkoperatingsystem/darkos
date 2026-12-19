"""Unit tests for Phase 68.1: TelemetryMiner and PolicyAdapter."""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import logging
from pathlib import Path
from typing import Set

import pytest

from darkos.evolve.models import AdaptivePolicy, RunTelemetryRecord, TelemetrySummary
from darkos.evolve.policy_adapter import (
    ADAPTIVE_POLICY_REL, MAX_AMBIGUITY_THRESHOLD, MAX_BREAKER_THRESHOLD, MAX_RETRIES, MAX_TARGET_LOC,
    MAX_WAVE_CONCURRENCY, MIN_AMBIGUITY_THRESHOLD, MIN_BREAKER_THRESHOLD, MIN_RETRIES, MIN_TARGET_LOC,
    MIN_WAVE_CONCURRENCY, PolicyAdapter,
)
from darkos.evolve.telemetry_miner import TELEMETRY_LOG_REL, TelemetryMiner


@dataclass
class _StubTask:
    task_id: str
    owned_files: Set[str] = field(default_factory=set)


def _write_journal(repo: Path, name: str, body: str) -> Path:
    jdir = repo / "journal"
    jdir.mkdir(parents=True, exist_ok=True)
    path = jdir / name
    path.write_text(body, encoding="utf-8")
    return path


def test_mine_journals_parses_metadata_keywords_and_skips_readme(tmp_path: Path) -> None:
    _write_journal(tmp_path, "README.md", "# Journal Index\n**Date:** 2026-01-01\n")
    _write_journal(
        tmp_path,
        "2026-11-01-pass.md",
        "# Journal\n**Date:** 2026-11-01T10:00:00Z\n**Milestone:** M68\n**Active Phase:** 68.1\n"
        "**Verification Verdict:** PASSED (Exit Code: 0, Duration: 12.50s, Engine: pytest)\n"
        "All checks green. ambiguity_score=0.12\n",
    )
    _write_journal(
        tmp_path,
        "2026-11-02-fail.md",
        "# Journal\n**Date:** 2026-11-02T11:00:00Z\n**Milestone:** M68\n**Active Phase:** 68.1\n"
        "**Verification Verdict:** FAILED (Exit Code: 1, Duration: 4.25s, Engine: pytest)\n"
        "BudgetExceededError: Budget exceeded: max_tokens (limit 1000, used 1200)\n"
        "Merge conflict in `src/darkos/evolve/models.py` and spec_ambiguous triggered.\n",
    )

    records = TelemetryMiner.mine_journals(tmp_path)
    assert len(records) == 2
    rec_pass, rec_fail = records
    assert (rec_pass.source, rec_pass.passed, rec_pass.exit_code, rec_pass.duration_seconds) == (
        "journal/2026-11-01-pass.md", True, 0, 12.5,
    )
    assert (rec_pass.milestone, rec_pass.phase, rec_pass.ambiguity_score) == ("M68", "68.1", 0.12)
    assert rec_pass.failure_reasons == []

    assert (rec_fail.passed, rec_fail.exit_code, rec_fail.duration_seconds) == (False, 1, 4.25)
    assert rec_fail.budget_exceeded == "max_tokens"
    assert "src/darkos/evolve/models.py" in rec_fail.conflict_files
    assert {"budget_exceeded", "merge_conflict", "spec_ambiguous"} <= set(rec_fail.failure_reasons)


def test_record_and_mine_run_logs_handles_malformed_lines(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    r1 = RunTelemetryRecord(
        source="run-1", timestamp="2026-11-03T00:00:00Z", milestone="M68", phase="68.1",
        passed=True, duration_seconds=5.0, tokens_used=500, llm_calls=3, ambiguity_score=0.15,
    )
    log_path = TelemetryMiner.record_run(tmp_path, r1)
    assert log_path == tmp_path / TELEMETRY_LOG_REL
    with log_path.open("a", encoding="utf-8") as fh:
        fh.write("{not valid json\n[1, 2, 3]\n" + json.dumps({"exit_code": "bad"}) + "\n")

    with caplog.at_level(logging.WARNING):
        records = TelemetryMiner.mine_run_logs(tmp_path)
    assert len(records) == 1
    assert records[0].source == "run-1" and records[0].tokens_used == 500
    assert len(caplog.records) == 3


def test_mine_all_and_summarize_aggregates_deterministically(tmp_path: Path) -> None:
    _write_journal(
        tmp_path,
        "2026-11-01-run.md",
        "**Date:** 2026-11-01\n**Verification Verdict:** PASSED (Exit Code: 0, Duration: 10.00s)\n",
    )
    TelemetryMiner.record_run(
        tmp_path,
        RunTelemetryRecord(
            source="log-1", timestamp="2026-11-02", passed=False, duration_seconds=20.0,
            tokens_used=1200, llm_calls=4, budget_exceeded="max_tokens", ambiguity_score=0.30,
            conflict_files=["src/a.py", "src/b.py"], failure_reasons=["spec_ambiguous", "timeout"],
        ),
    )
    TelemetryMiner.record_run(
        tmp_path,
        RunTelemetryRecord(
            source="log-2", timestamp="2026-11-03", passed=False, duration_seconds=30.0,
            tokens_used=600, llm_calls=2, budget_exceeded="max_llm_calls", ambiguity_score=0.20,
            conflict_files=["src/a.py"], failure_reasons=["spec_ambiguous"],
        ),
    )

    summary = TelemetryMiner.summarize(tmp_path)
    assert (summary.total_runs, summary.passed_runs, summary.failed_runs) == (3, 1, 2)
    assert summary.pass_rate == round(1 / 3, 4)
    assert (summary.avg_duration_seconds, summary.total_tokens_used, summary.avg_tokens_per_run) == (20.0, 1800, 600.0)
    assert (summary.total_llm_calls, summary.budget_halts, summary.avg_ambiguity_score) == (6, 2, 0.25)
    assert summary.budget_halt_types == {"max_llm_calls": 1, "max_tokens": 1}
    assert list(summary.conflict_hotspots.items()) == [("src/a.py", 2), ("src/b.py", 1)]
    assert list(summary.recurring_failures.items()) == [("spec_ambiguous", 2), ("timeout", 1)]


def test_clamp_policy_enforces_unweaknable_safety_bounds() -> None:
    clamped_hi = PolicyAdapter.clamp_policy(
        AdaptivePolicy(
            ambiguity_threshold=0.99, max_wave_concurrency=64, target_module_loc=9999,
            default_complexity_floor="ultra", max_worker_retries=50,
            circuit_breaker_threshold=99, budget_warning_ratio=2.5,
        )
    )
    assert clamped_hi.ambiguity_threshold == MAX_AMBIGUITY_THRESHOLD
    assert clamped_hi.max_wave_concurrency == MAX_WAVE_CONCURRENCY
    assert clamped_hi.target_module_loc == MAX_TARGET_LOC <= 250
    assert clamped_hi.max_worker_retries == MAX_RETRIES <= 5
    assert clamped_hi.circuit_breaker_threshold == MAX_BREAKER_THRESHOLD
    assert clamped_hi.default_complexity_floor == "low"
    assert clamped_hi.budget_warning_ratio == 0.95

    clamped_lo = PolicyAdapter.clamp_policy(
        AdaptivePolicy(
            ambiguity_threshold=-1.0, max_wave_concurrency=0, target_module_loc=10,
            max_worker_retries=0, circuit_breaker_threshold=0, budget_warning_ratio=0.05,
        )
    )
    assert clamped_lo.ambiguity_threshold == MIN_AMBIGUITY_THRESHOLD
    assert clamped_lo.max_wave_concurrency == MIN_WAVE_CONCURRENCY
    assert clamped_lo.target_module_loc == MIN_TARGET_LOC
    assert clamped_lo.max_worker_retries == MIN_RETRIES
    assert clamped_lo.circuit_breaker_threshold == MIN_BREAKER_THRESHOLD
    assert clamped_lo.budget_warning_ratio == 0.50


def test_propose_policy_zero_runs_returns_baseline_with_rationale() -> None:
    policy = PolicyAdapter.propose_policy(TelemetrySummary(0, 0, 0, 0.0, 0.0, 0, 0.0, 0, 0))
    assert policy.ambiguity_threshold == 0.25
    assert any("baseline" in r.lower() for r in policy.rationale)


def test_propose_policy_tightens_ambiguity_and_escalates_on_low_pass_no_budget_halts() -> None:
    summary = TelemetrySummary(
        total_runs=6, passed_runs=3, failed_runs=3, pass_rate=0.5, avg_duration_seconds=8.0,
        total_tokens_used=3000, avg_tokens_per_run=500.0, total_llm_calls=12, budget_halts=0,
        recurring_failures={"spec_ambiguous": 2, "import_error": 1},
    )
    policy = PolicyAdapter.propose_policy(summary)
    assert policy.ambiguity_threshold == 0.20
    assert policy.default_complexity_floor == "medium"
    assert policy.max_worker_retries == 3
    assert policy.escalate_tier_on_retry is True
    assert set(policy.escalate_keywords) == {"import_error", "spec_ambiguous"}
    assert len(policy.rationale) >= 2


def test_propose_policy_relaxes_ambiguity_on_high_pass_rate() -> None:
    summary = TelemetrySummary(6, 6, 0, 1.0, 5.0, 1200, 200.0, 6, 0)
    policy = PolicyAdapter.propose_policy(summary)
    assert policy.ambiguity_threshold == 0.27
    assert any("Relaxed ambiguity_threshold" in r for r in policy.rationale)


def test_propose_policy_hotspots_and_budget_conservation() -> None:
    summary = TelemetrySummary(
        total_runs=4, passed_runs=3, failed_runs=1, pass_rate=0.75, avg_duration_seconds=9.0,
        total_tokens_used=9000, avg_tokens_per_run=2250.0, total_llm_calls=20, budget_halts=2,
        budget_halt_types={"max_tokens": 2}, conflict_hotspots={"src/shared.py": 2, "src/once.py": 1},
    )
    policy = PolicyAdapter.propose_policy(summary)
    assert policy.conflict_hotspot_files == ["src/shared.py"]
    assert policy.max_wave_concurrency == 3
    assert policy.target_module_loc == 180
    assert policy.budget_warning_ratio == 0.65
    assert policy.max_worker_retries == 1
    assert policy.default_complexity_floor == "low"


def test_save_load_policy_roundtrip_and_clamping_on_load(tmp_path: Path) -> None:
    assert PolicyAdapter.load_policy(tmp_path) == AdaptivePolicy()

    saved = PolicyAdapter.save_policy(
        tmp_path,
        AdaptivePolicy(target_module_loc=400, max_worker_retries=9, conflict_hotspot_files=["src\\x.py"]),
    )
    assert saved == tmp_path / ADAPTIVE_POLICY_REL
    loaded = PolicyAdapter.load_policy(tmp_path)
    assert (loaded.target_module_loc, loaded.max_worker_retries, loaded.conflict_hotspot_files) == (
        MAX_TARGET_LOC, MAX_RETRIES, ["src/x.py"],
    )

    raw = json.loads(saved.read_text(encoding="utf-8"))
    raw["target_module_loc"] = 999
    raw["ambiguity_threshold"] = 0.99
    saved.write_text(json.dumps(raw), encoding="utf-8")
    reloaded = PolicyAdapter.load_policy(tmp_path)
    assert (reloaded.target_module_loc, reloaded.ambiguity_threshold) == (MAX_TARGET_LOC, MAX_AMBIGUITY_THRESHOLD)


def test_serialize_conflict_hotspots_matches_objects_and_dicts() -> None:
    policy = AdaptivePolicy(conflict_hotspot_files=["src/darkos/core.py"])
    tasks = [
        _StubTask("T1", {"src/darkos/other.py"}),
        _StubTask("T2", {"./src/darkos/core.py"}),
        {"task_id": "T3", "owned_files": ["src/darkos/core.py"]},
        {"id": "T4", "owned_files": ["src/darkos/unrelated.py"]},
    ]
    assert PolicyAdapter.serialize_conflict_hotspots(tasks, policy) == ["T2", "T3"]


def test_passed_journal_prose_does_not_poison_telemetry_or_policy(tmp_path: Path) -> None:
    _write_journal(
        tmp_path, "2026-11-05-pass.md",
        "**Date:** 2026-11-05\n**Verification Verdict:** PASSED (Exit Code: 0, Duration: 6.00s)\n"
        "Merged cleanly with zero merge conflicts in `src/darkos/core.py`, added BudgetExceededError test, "
        "and verified spec_ambiguous guard.\n",
    )
    records = TelemetryMiner.mine_journals(tmp_path)
    assert len(records) == 1
    assert (records[0].passed, records[0].budget_exceeded, records[0].failure_reasons, records[0].conflict_files) == (True, None, [], [])
    summary = TelemetryMiner.summarize(tmp_path, records)
    assert (summary.budget_halts, summary.conflict_hotspots, summary.recurring_failures) == (0, {}, {})
    policy = PolicyAdapter.propose_policy(summary)
    assert (policy.conflict_hotspot_files, policy.max_wave_concurrency, policy.budget_warning_ratio) == ([], 4, 0.8)


def test_failed_journal_and_structured_metadata_record_failures(tmp_path: Path) -> None:
    _write_journal(
        tmp_path, "2026-11-06-fail.md",
        "**Date:** 2026-11-06\n**Verification Verdict:** FAILED (Exit Code: 1, Duration: 3.00s)\n"
        "Raised BudgetExceededError after merge conflict in `src\\darkos\\core.py`.\n",
    )
    _write_journal(
        tmp_path, "2026-11-07-meta.md",
        "**Date:** 2026-11-07\n**Verification Verdict:** PASSED (Exit Code: 0, Duration: 2.00s)\n"
        "**Budget Exceeded:** max_llm_calls\n**Failure Reason:** spec_ambiguous\n",
    )
    rec_fail, rec_meta = TelemetryMiner.mine_journals(tmp_path)
    assert (rec_fail.passed, rec_fail.budget_exceeded, rec_fail.conflict_files) == (False, "budget_exceeded", ["src/darkos/core.py"])
    assert {"budget_exceeded", "merge_conflict"} <= set(rec_fail.failure_reasons)
    assert rec_meta.budget_exceeded == "max_llm_calls"
    assert {"budget_exceeded", "spec_ambiguous"} <= set(rec_meta.failure_reasons)


def test_norm_rel_windows_backslashes_dotfile_paths_and_atomic_save(tmp_path: Path) -> None:
    rec = RunTelemetryRecord(
        source="win", timestamp="2026-11-08",
        conflict_files=[r".\.github\workflows\ci.yml", r"src\a\..\b.py", "./.github/workflows/ci.yml"],
    )
    assert TelemetryMiner.summarize(tmp_path, [rec]).conflict_hotspots == {".github/workflows/ci.yml": 2, "src/b.py": 1}
    clamped = PolicyAdapter.clamp_policy(
        AdaptivePolicy(conflict_hotspot_files=[r".\.github\workflows\ci.yml", r".github\workflows\ci.yml", r"src\a\..\b.py"])
    )
    assert clamped.conflict_hotspot_files == [".github/workflows/ci.yml", "src/b.py"]
    tasks = [_StubTask("T1", {r".github\workflows\ci.yml"}), {"task_id": "T2", "owned_files": ["./src/b.py"]}]
    assert PolicyAdapter.serialize_conflict_hotspots(tasks, clamped) == ["T1", "T2"]
    saved = PolicyAdapter.save_policy(tmp_path, clamped)
    assert (saved.stat().st_mode & 0o777) == 0o644 and list(saved.parent.glob("*.tmp")) == []
