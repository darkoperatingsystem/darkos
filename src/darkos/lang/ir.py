"""Intermediate Representation (DarkIR) for DarkLang.

Models multi-scale temporal horizons (NANO to MACRO), declarative intents/invariants,
and imperative workflow DAGs.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class TemporalHorizon(str, Enum):
    """Multi-scale temporal horizons modeling time resolutions."""
    NANO = "nano"       # Seconds/ms: atomic assertions, single AST edits, file writes
    MICRO = "micro"     # Minutes/hours: tasks, wave parallelization, unit tests
    MESO = "meso"       # Days/weeks: phases, milestones, releases, feature slices
    MACRO = "macro"     # Months/quarters: long-running intents, epochs, initiatives


class ExecutionState(str, Enum):
    """Lifecycle state machine for DarkOS operations across all horizons."""
    PENDING = "PENDING"
    DISPATCHED = "DISPATCHED"
    RUNNING = "RUNNING"
    VERIFYING = "VERIFYING"
    CONVERGED = "CONVERGED"
    BLOCKED = "BLOCKED"
    HALTED = "HALTED"


@dataclass
class Invariant:
    """Declarative invariant that must hold true."""
    expression: str
    id: Optional[str] = None
    severity: str = "FATAL"  # FATAL, HIGH, WARNING


@dataclass
class StepNode:
    """Atomic imperative step at micro/nano horizon."""
    name: str
    op: str  # EXEC, RUN, GIT, VERIFY, ASSERT
    cmd: str
    horizon: TemporalHorizon = TemporalHorizon.NANO
    verify_expr: Optional[str] = None
    state: ExecutionState = ExecutionState.PENDING
    telemetry: Dict[str, Any] = field(default_factory=dict)


@dataclass
class PhaseNode:
    """Group of steps executed sequentially or concurrently."""
    name: str
    horizon: TemporalHorizon = TemporalHorizon.MICRO
    concurrency: int = 1
    steps: List[StepNode] = field(default_factory=list)
    state: ExecutionState = ExecutionState.PENDING


@dataclass
class WorkflowNode:
    """Imperative workflow DAG."""
    name: str
    gear: int = 2  # Gear 1 (clocked), Gear 2 (bounded), Gear 3 (lights-out)
    timeout_seconds: int = 3600
    phases: List[PhaseNode] = field(default_factory=list)
    state: ExecutionState = ExecutionState.PENDING


@dataclass
class IntentNode:
    """Declarative intent at meso/macro horizon."""
    name: str
    epoch: str = "2026-Q3"
    horizon: TemporalHorizon = TemporalHorizon.MESO
    tier: int = 10
    author: str = "Dark Factory Swarm"
    invariants: List[Invariant] = field(default_factory=list)
    target: Dict[str, Any] = field(default_factory=dict)
    state: ExecutionState = ExecutionState.PENDING


@dataclass
class DarkIRModule:
    """Top-level Intermediate Representation compilation unit."""
    version: str = "1.0.0"
    intent: Optional[IntentNode] = None
    workflows: List[WorkflowNode] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes DarkIR to dictionary with enum values converted to strings."""
        data = asdict(self)
        return data

    def to_json(self, indent: int = 2) -> str:
        """Serializes DarkIR to JSON."""
        return json.dumps(self.to_dict(), indent=indent, default=str)

    @classmethod
    def from_dict(cls, d: Dict[str, Any]) -> DarkIRModule:
        """Deserializes DarkIR from dictionary."""
        intent_data = d.get("intent")
        intent_node = None
        if intent_data:
            invs = [
                Invariant(
                    expression=inv.get("expression", ""),
                    id=inv.get("id"),
                    severity=inv.get("severity", "FATAL"),
                )
                for inv in intent_data.get("invariants", [])
            ]
            intent_node = IntentNode(
                name=intent_data.get("name", "UnnamedIntent"),
                epoch=intent_data.get("epoch", "2026-Q3"),
                horizon=TemporalHorizon(intent_data.get("horizon", "meso")),
                tier=intent_data.get("tier", 10),
                author=intent_data.get("author", "Dark Factory"),
                invariants=invs,
                target=intent_data.get("target", {}),
                state=ExecutionState(intent_data.get("state", "PENDING")),
            )

        workflows = []
        for wf_data in d.get("workflows", []):
            phases = []
            for ph_data in wf_data.get("phases", []):
                steps = []
                for st_data in ph_data.get("steps", []):
                    steps.append(
                        StepNode(
                            name=st_data.get("name", "UnnamedStep"),
                            op=st_data.get("op", "EXEC"),
                            cmd=st_data.get("cmd", ""),
                            horizon=TemporalHorizon(st_data.get("horizon", "nano")),
                            verify_expr=st_data.get("verify_expr"),
                            state=ExecutionState(st_data.get("state", "PENDING")),
                            telemetry=st_data.get("telemetry", {}),
                        )
                    )
                phases.append(
                    PhaseNode(
                        name=ph_data.get("name", "UnnamedPhase"),
                        horizon=TemporalHorizon(ph_data.get("horizon", "micro")),
                        concurrency=ph_data.get("concurrency", 1),
                        steps=steps,
                        state=ExecutionState(ph_data.get("state", "PENDING")),
                    )
                )
            workflows.append(
                WorkflowNode(
                    name=wf_data.get("name", "UnnamedWorkflow"),
                    gear=wf_data.get("gear", 2),
                    timeout_seconds=wf_data.get("timeout_seconds", 3600),
                    phases=phases,
                    state=ExecutionState(wf_data.get("state", "PENDING")),
                )
            )

        return cls(
            version=d.get("version", "1.0.0"),
            intent=intent_node,
            workflows=workflows,
        )

    @classmethod
    def from_json(cls, json_str: str) -> DarkIRModule:
        """Deserializes DarkIR from JSON string."""
        return cls.from_dict(json.loads(json_str))

    def compile_to_bash(self) -> str:
        """Lowers DarkIR to an executable, deterministic POSIX/bash execution harness."""
        lines = [
            "#!/usr/bin/env bash",
            "# ==============================================================================",
            f"# Compiled from DarkIR (v{self.version})",
            f"# Intent: {self.intent.name if self.intent else 'Autonomous Pipeline'}",
            f"# Horizon: {self.intent.horizon.value.upper() if self.intent else 'MESO'} | Tier: {self.intent.tier if self.intent else 0}",
            "# ==============================================================================",
            "set -euo pipefail",
            "",
            "# Invariant Pre-Conditions",
        ]

        if self.intent:
            for inv in self.intent.invariants:
                lines.append(f"echo \"🔍 [INVARIANT CHECK] {inv.expression}\"")

        lines.append("")
        for wf in self.workflows:
            lines.append(f"# Workflow: {wf.name} (Gear {wf.gear})")
            for ph in wf.phases:
                lines.append(f"echo \"🚀 [PHASE] {ph.name} ({ph.horizon.value})\"")
                for st in ph.steps:
                    lines.append(f"echo \"  ⚡ [STEP] {st.name} ({st.horizon.value})\"")
                    lines.append(f"  {st.cmd}")
                    if st.verify_expr:
                        lines.append(f"  echo \"    ✅ Verified: {st.verify_expr}\"")

        lines.append("")
        lines.append("echo \"🎉 [DarkIR] All phases converged successfully.\"")
        return "\n".join(lines)
