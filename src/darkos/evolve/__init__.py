"""Milestone 68 Meta-Meta Factory Self-Evolution & Governance package."""

from __future__ import annotations

from .gate_lock import (
    GateLockViolationError,
    ImmutableGateLock,
    is_immutable_gate_path,
)
from .models import (
    AdaptivePolicy,
    EvolutionProposal,
    GateLockManifest,
    GateLockViolation,
    RunTelemetryRecord,
    SelfModAuditResult,
    TelemetrySummary,
)
from .ontology_evolver import OntologyEvolver
from .policy_adapter import PolicyAdapter
from .self_mod_guard import SelfModificationGuard
from .standards_evolver import StandardsEvolver
from .telemetry_miner import TelemetryMiner

__all__ = [
    "AdaptivePolicy",
    "EvolutionProposal",
    "GateLockManifest",
    "GateLockViolation",
    "GateLockViolationError",
    "ImmutableGateLock",
    "OntologyEvolver",
    "PolicyAdapter",
    "RunTelemetryRecord",
    "SelfModAuditResult",
    "SelfModificationGuard",
    "StandardsEvolver",
    "TelemetryMiner",
    "TelemetrySummary",
    "is_immutable_gate_path",
]
