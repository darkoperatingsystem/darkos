"""Shared typed contracts for Milestone 68 Meta-Meta Factory Self-Evolution.

Defines immutable/serializable data models for:
- Phase 68.1: Telemetry-Driven Policy Adaptation
- Phase 68.3: Shared Ontology & Standards Evolution
- Phase 68.4: Safe Self-Modification & Immutable Gate Lock
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


@dataclass(frozen=True)
class RunTelemetryRecord:
    """Single observed factory execution record mined from journals or logs."""

    source: str
    timestamp: str
    milestone: str = ""
    phase: str = ""
    passed: bool = True
    exit_code: int = 0
    duration_seconds: float = 0.0
    tokens_used: int = 0
    llm_calls: int = 0
    budget_exceeded: Optional[str] = None
    ambiguity_score: Optional[float] = None
    conflict_files: List[str] = field(default_factory=list)
    failure_reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "RunTelemetryRecord":
        return cls(
            source=str(data.get("source", "")),
            timestamp=str(data.get("timestamp", "")),
            milestone=str(data.get("milestone", "")),
            phase=str(data.get("phase", "")),
            passed=bool(data.get("passed", True)),
            exit_code=int(data.get("exit_code", 0)),
            duration_seconds=float(data.get("duration_seconds", 0.0)),
            tokens_used=int(data.get("tokens_used", 0)),
            llm_calls=int(data.get("llm_calls", 0)),
            budget_exceeded=data.get("budget_exceeded"),
            ambiguity_score=(
                float(data["ambiguity_score"])
                if data.get("ambiguity_score") is not None
                else None
            ),
            conflict_files=list(data.get("conflict_files", [])),
            failure_reasons=list(data.get("failure_reasons", [])),
        )


@dataclass(frozen=True)
class TelemetrySummary:
    """Aggregated empirical telemetry metrics across factory runs."""

    total_runs: int
    passed_runs: int
    failed_runs: int
    pass_rate: float
    avg_duration_seconds: float
    total_tokens_used: int
    avg_tokens_per_run: float
    total_llm_calls: int
    budget_halts: int
    budget_halt_types: Dict[str, int] = field(default_factory=dict)
    conflict_hotspots: Dict[str, int] = field(default_factory=dict)
    recurring_failures: Dict[str, int] = field(default_factory=dict)
    avg_ambiguity_score: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class AdaptivePolicy:
    """Bounded operational policy synthesized from empirical telemetry."""

    version: str = "1.0"
    ambiguity_threshold: float = 0.25
    max_wave_concurrency: int = 4
    target_module_loc: int = 220
    conflict_hotspot_files: List[str] = field(default_factory=list)
    default_complexity_floor: str = "low"
    escalate_keywords: List[str] = field(default_factory=list)
    max_worker_retries: int = 2
    escalate_tier_on_retry: bool = True
    circuit_breaker_threshold: int = 3
    budget_warning_ratio: float = 0.8
    rationale: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "AdaptivePolicy":
        return cls(
            version=str(data.get("version", "1.0")),
            ambiguity_threshold=float(data.get("ambiguity_threshold", 0.25)),
            max_wave_concurrency=int(data.get("max_wave_concurrency", 4)),
            target_module_loc=int(data.get("target_module_loc", 220)),
            conflict_hotspot_files=list(data.get("conflict_hotspot_files", [])),
            default_complexity_floor=str(data.get("default_complexity_floor", "low")),
            escalate_keywords=list(data.get("escalate_keywords", [])),
            max_worker_retries=int(data.get("max_worker_retries", 2)),
            escalate_tier_on_retry=bool(data.get("escalate_tier_on_retry", True)),
            circuit_breaker_threshold=int(data.get("circuit_breaker_threshold", 3)),
            budget_warning_ratio=float(data.get("budget_warning_ratio", 0.8)),
            rationale=list(data.get("rationale", [])),
        )


@dataclass(frozen=True)
class EvolutionProposal:
    """Reviewable additive proposal for ontology, standards, or skill registry."""

    proposal_id: str
    kind: str  # ontology_class | ontology_property | standard_amendment | skill_seed
    title: str
    target_path: str
    content: str
    rationale: str
    provenance: List[str] = field(default_factory=list)
    status: str = "proposed"  # proposed | validated | applied | rejected
    validation_errors: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "EvolutionProposal":
        return cls(
            proposal_id=str(data.get("proposal_id", "")),
            kind=str(data.get("kind", "")),
            title=str(data.get("title", "")),
            target_path=str(data.get("target_path", "")),
            content=str(data.get("content", "")),
            rationale=str(data.get("rationale", "")),
            provenance=list(data.get("provenance", [])),
            status=str(data.get("status", "proposed")),
            validation_errors=list(data.get("validation_errors", [])),
            metadata=dict(data.get("metadata", {})),
        )


@dataclass(frozen=True)
class GateLockViolation:
    """Single integrity violation detected against an ImmutableGateLock."""

    path: str
    reason: str
    expected_sha256: Optional[str] = None
    actual_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class GateLockManifest:
    """Cryptographically sealed snapshot of immutable verification gate files."""

    version: str
    repo_root: str
    captured_at: str
    hashes: Dict[str, str]
    manifest_sha256: str
    hmac_sha256: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "GateLockManifest":
        raw_hashes = data.get("hashes")
        if not isinstance(raw_hashes, dict) or not all(
            isinstance(k, str) and isinstance(v, str) for k, v in raw_hashes.items()
        ):
            raise ValueError("Invalid hashes map in GateLockManifest")
        raw_hmac = data.get("hmac_sha256")
        if raw_hmac is not None and not isinstance(raw_hmac, str):
            raise ValueError("Invalid hmac_sha256 in GateLockManifest")
        return cls(
            version=str(data.get("version", "1.0")),
            repo_root=str(data.get("repo_root", "")),
            captured_at=str(data.get("captured_at", "")),
            hashes=dict(raw_hashes),
            manifest_sha256=str(data.get("manifest_sha256", "")),
            hmac_sha256=raw_hmac,
        )


@dataclass(frozen=True)
class SelfModAuditResult:
    """Result of auditing a branch diff or plan against immutable gate rules."""

    is_self_target: bool
    allowed: bool
    base_ref: str = ""
    target_ref: str = ""
    changed_files: List[str] = field(default_factory=list)
    violating_paths: List[str] = field(default_factory=list)
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)
