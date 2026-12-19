"""DarkOS Borg Assimilation Engine."""

from darkos.assimilate.integrator import CollectiveIntegrator, IntegrationReport
from darkos.assimilate.ledger import AssimilationLedger, LedgerEntry
from darkos.assimilate.quarantine import QuarantineAdapter, QuarantineResult
from darkos.assimilate.sensors import LongRangeSensors, RepoDescriptor
from darkos.assimilate.triage import DistinctivenessScanner, TriageReport
from darkos.assimilate.triage_profiler import StaticCodeProfile, profile_source_tree

__all__ = [
    "AssimilationLedger",
    "CollectiveIntegrator",
    "DistinctivenessScanner",
    "IntegrationReport",
    "LedgerEntry",
    "LongRangeSensors",
    "QuarantineAdapter",
    "QuarantineResult",
    "RepoDescriptor",
    "StaticCodeProfile",
    "TriageReport",
    "profile_source_tree",
]
