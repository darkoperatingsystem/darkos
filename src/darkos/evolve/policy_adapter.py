"""Phase 68.1: Bounded telemetry-driven policy adaptation engine."""

from __future__ import annotations

from dataclasses import replace
import json
import logging
import os
from pathlib import Path
import posixpath
import tempfile
from typing import Any, List, Optional, Sequence, Union

from .models import AdaptivePolicy, TelemetrySummary

logger = logging.getLogger(__name__)

ADAPTIVE_POLICY_REL = Path("planning/adaptive_policy.json")

MIN_AMBIGUITY_THRESHOLD = 0.10
MAX_AMBIGUITY_THRESHOLD = 0.35
MIN_WAVE_CONCURRENCY = 1
MAX_WAVE_CONCURRENCY = 8
MIN_TARGET_LOC = 120
MAX_TARGET_LOC = 250
MIN_RETRIES = 1
MAX_RETRIES = 5
MIN_BREAKER_THRESHOLD = 2
MAX_BREAKER_THRESHOLD = 5
MIN_BUDGET_WARNING_RATIO = 0.50
MAX_BUDGET_WARNING_RATIO = 0.95
VALID_COMPLEXITY_FLOORS = ("low", "medium", "high")


def _norm_rel(path: str) -> str:
    norm = posixpath.normpath(path.strip().replace("\\", "/"))
    return norm[2:] if norm.startswith("./") else norm


def _extract_task_id(task: Any) -> Optional[str]:
    raw = (
        task.get("task_id") or task.get("id")
        if isinstance(task, dict)
        else getattr(task, "task_id", None) or getattr(task, "id", None)
    )
    return str(raw) if raw is not None and str(raw).strip() else None


def _extract_owned_files(task: Any) -> Sequence[str]:
    owned = task.get("owned_files") if isinstance(task, dict) else getattr(task, "owned_files", None)
    return list(owned or [])


class PolicyAdapter:
    """Clamps, proposes, persists, and queries bounded AdaptivePolicy state."""

    @classmethod
    def clamp_policy(cls, policy: AdaptivePolicy) -> AdaptivePolicy:
        """Enforce all hard safety bounds deterministically."""
        ambiguity = round(max(MIN_AMBIGUITY_THRESHOLD, min(MAX_AMBIGUITY_THRESHOLD, float(policy.ambiguity_threshold))), 4)
        concurrency = max(MIN_WAVE_CONCURRENCY, min(MAX_WAVE_CONCURRENCY, int(policy.max_wave_concurrency)))
        target_loc = max(MIN_TARGET_LOC, min(MAX_TARGET_LOC, int(policy.target_module_loc)))
        retries = max(MIN_RETRIES, min(MAX_RETRIES, int(policy.max_worker_retries)))
        breaker = max(MIN_BREAKER_THRESHOLD, min(MAX_BREAKER_THRESHOLD, int(policy.circuit_breaker_threshold)))
        budget_ratio = round(max(MIN_BUDGET_WARNING_RATIO, min(MAX_BUDGET_WARNING_RATIO, float(policy.budget_warning_ratio))), 4)
        floor = policy.default_complexity_floor if policy.default_complexity_floor in VALID_COMPLEXITY_FLOORS else "low"
        hotspots = sorted({_norm_rel(str(p)) for p in policy.conflict_hotspot_files if str(p).strip()})
        keywords = sorted({str(k).strip() for k in policy.escalate_keywords if str(k).strip()})
        return AdaptivePolicy(
            version=str(policy.version or "1.0"),
            ambiguity_threshold=ambiguity,
            max_wave_concurrency=concurrency,
            target_module_loc=target_loc,
            conflict_hotspot_files=hotspots,
            default_complexity_floor=floor,
            escalate_keywords=keywords,
            max_worker_retries=retries,
            escalate_tier_on_retry=bool(policy.escalate_tier_on_retry),
            circuit_breaker_threshold=breaker,
            budget_warning_ratio=budget_ratio,
            rationale=[str(r) for r in policy.rationale],
        )

    @classmethod
    def propose_policy(
        cls, summary: TelemetrySummary, current: Optional[AdaptivePolicy] = None
    ) -> AdaptivePolicy:
        """Synthesize a bounded AdaptivePolicy from empirical telemetry."""
        base = cls.clamp_policy(current if current is not None else AdaptivePolicy())
        if summary.total_runs == 0:
            return cls.clamp_policy(
                replace(base, rationale=["Retained baseline defaults: total_runs=0 provides no empirical telemetry."])
            )

        ambiguity, concurrency, target_loc = base.ambiguity_threshold, base.max_wave_concurrency, base.target_module_loc
        hotspots, keywords = set(base.conflict_hotspot_files), set(base.escalate_keywords)
        floor, retries = base.default_complexity_floor, base.max_worker_retries
        escalate_on_retry, budget_ratio = base.escalate_tier_on_retry, base.budget_warning_ratio
        rationale: List[str] = []

        # Rule 2: Spec ambiguity threshold tuning
        ambig_fails = summary.recurring_failures.get("spec_ambiguous", 0)
        if summary.pass_rate < 0.70 or ambig_fails >= 2:
            next_amb = round(max(MIN_AMBIGUITY_THRESHOLD, ambiguity - 0.05), 4)
            rationale.append(
                f"Tightened ambiguity_threshold {ambiguity:.2f}->{next_amb:.2f} "
                f"(pass_rate={summary.pass_rate:.4f}, spec_ambiguous={ambig_fails})."
            )
            ambiguity = next_amb
        elif summary.pass_rate >= 0.95 and summary.total_runs >= 5 and ambig_fails == 0:
            next_amb = round(min(MAX_AMBIGUITY_THRESHOLD, ambiguity + 0.02), 4)
            rationale.append(
                f"Relaxed ambiguity_threshold {ambiguity:.2f}->{next_amb:.2f} "
                f"(pass_rate={summary.pass_rate:.4f} over {summary.total_runs} runs, 0 ambiguity failures)."
            )
            ambiguity = next_amb

        # Rule 3: Conflict hotspots, wave concurrency, and module LOC budget
        detected = sorted(_norm_rel(p) for p, cnt in summary.conflict_hotspots.items() if cnt >= 2 and str(p).strip())
        hotspots.update(detected)
        total_conflicts = sum(summary.conflict_hotspots.values())
        if detected or total_conflicts >= 3:
            next_conc = max(MIN_WAVE_CONCURRENCY, concurrency - 1)
            next_loc = max(MIN_TARGET_LOC, min(target_loc, 180))
            rationale.append(
                f"Reduced max_wave_concurrency {concurrency}->{next_conc} and target_module_loc "
                f"{target_loc}->{next_loc} (hotspots={len(detected)}, total_conflicts={total_conflicts})."
            )
            concurrency, target_loc = next_conc, next_loc

        # Rule 4: Budget conservation vs. failure escalation routing
        halt_rate = summary.budget_halts / summary.total_runs
        if summary.budget_halts >= 2 or halt_rate >= 0.25:
            budget_ratio, retries, floor = 0.65, 1, "low"
            rationale.append(
                f"Applied budget conservation (warning_ratio=0.65, retries=1, floor=low) "
                f"for {summary.budget_halts}/{summary.total_runs} budget halts ({halt_rate:.2%})."
            )
        elif summary.pass_rate < 0.65 and summary.budget_halts == 0:
            floor = "medium"
            next_retries = min(MAX_RETRIES, retries + 1)
            escalate_on_retry = True
            new_kw = sorted(k.strip() for k in summary.recurring_failures if str(k).strip())
            keywords.update(new_kw)
            rationale.append(
                f"Escalated routing (floor=medium, retries {retries}->{next_retries}, "
                f"escalate_tier_on_retry=True, keywords={new_kw}) for pass_rate={summary.pass_rate:.4f}."
            )
            retries = next_retries

        if not rationale:
            rationale.append(
                f"Retained current bounded policy: pass_rate={summary.pass_rate:.4f} across {summary.total_runs} runs."
            )

        return cls.clamp_policy(
            replace(
                base,
                ambiguity_threshold=ambiguity,
                max_wave_concurrency=concurrency,
                target_module_loc=target_loc,
                conflict_hotspot_files=sorted(hotspots),
                default_complexity_floor=floor,
                escalate_keywords=sorted(keywords),
                max_worker_retries=retries,
                escalate_tier_on_retry=escalate_on_retry,
                budget_warning_ratio=budget_ratio,
                rationale=rationale,
            )
        )

    @classmethod
    def load_policy(cls, repo_path: Union[Path, str]) -> AdaptivePolicy:
        """Load and clamp planning/adaptive_policy.json, falling back to defaults."""
        policy_path = Path(repo_path) / ADAPTIVE_POLICY_REL
        if not policy_path.is_file():
            return cls.clamp_policy(AdaptivePolicy())
        try:
            payload = json.loads(policy_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            logger.warning("Failed to load adaptive policy %s: %s", policy_path, exc)
            return cls.clamp_policy(AdaptivePolicy())
        if not isinstance(payload, dict):
            logger.warning("Adaptive policy %s is not a JSON object", policy_path)
            return cls.clamp_policy(AdaptivePolicy())
        try:
            return cls.clamp_policy(AdaptivePolicy.from_dict(payload))
        except (TypeError, ValueError, KeyError) as exc:
            logger.warning("Invalid adaptive policy schema in %s: %s", policy_path, exc)
            return cls.clamp_policy(AdaptivePolicy())

    @classmethod
    def save_policy(cls, repo_path: Union[Path, str], policy: AdaptivePolicy) -> Path:
        """Clamp and atomically write sorted-key JSON to planning/adaptive_policy.json."""
        clamped = cls.clamp_policy(policy)
        policy_path = Path(repo_path) / ADAPTIVE_POLICY_REL
        policy_path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(clamped.to_dict(), indent=2, sort_keys=True) + "\n"
        fd, tmp_name = tempfile.mkstemp(dir=policy_path.parent, prefix=".adaptive_policy.", suffix=".tmp")
        tmp_path = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
            os.chmod(tmp_path, 0o644)
            os.replace(tmp_path, policy_path)
        except BaseException:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass
            raise
        return policy_path

    @classmethod
    def serialize_conflict_hotspots(cls, tasks: List[Any], policy: AdaptivePolicy) -> List[str]:
        """Return task IDs whose owned_files overlap policy.conflict_hotspot_files."""
        hotspots = {_norm_rel(str(p)) for p in policy.conflict_hotspot_files if str(p).strip()}
        if not hotspots:
            return []
        flagged, seen = [], set()
        for task in tasks:
            tid = _extract_task_id(task)
            if tid is None or tid in seen:
                continue
            owned = {_norm_rel(str(p)) for p in _extract_owned_files(task) if str(p).strip()}
            if owned & hotspots:
                seen.add(tid)
                flagged.append(tid)
        return flagged
