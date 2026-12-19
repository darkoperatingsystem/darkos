"""Data models for dual-gate AST and adversarial verification (Standard 50 / Standard 31)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List


class GateStatus(str, Enum):
    """Execution status of an individual verification gate."""

    PASSED = "PASSED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"
    WARNING = "WARNING"


@dataclass
class GateResult:
    """Outcome and diagnostics of a single verification gate."""

    gate_name: str
    status: GateStatus
    message: str
    issues: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "gate_name": self.gate_name,
            "status": self.status.value,
            "message": self.message,
            "issues": self.issues,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> GateResult:
        return cls(
            gate_name=data["gate_name"],
            status=GateStatus(data["status"]),
            message=data.get("message", ""),
            issues=data.get("issues", []),
        )


@dataclass
class VerificationGateReport:
    """Consolidated adversarial verification report across all gates."""

    target_path: str
    verdict: str  # PASS, FAIL
    gates: Dict[str, GateResult] = field(default_factory=dict)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    strict: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_path": self.target_path,
            "verdict": self.verdict,
            "strict": self.strict,
            "timestamp": self.timestamp,
            "gates": {k: v.to_dict() for k, v in self.gates.items()},
        }

    def human_summary(self) -> str:
        icon = "✅" if self.verdict == "PASS" else "❌"
        lines = [
            f"🛡️ Adversarial Verification Report: {icon} {self.verdict}",
            f"   Target Path: {self.target_path}",
            f"   Timestamp:   {self.timestamp}",
            f"   Strict Mode: {self.strict}",
            "   Gate Results:",
        ]
        for name, res in self.gates.items():
            g_icon = (
                "✅" if res.status == GateStatus.PASSED
                else ("⚠️" if res.status == GateStatus.WARNING else ("⏩" if res.status == GateStatus.SKIPPED else "❌"))
            )
            lines.append(f"     {g_icon} {name}: {res.status.value} - {res.message}")
            if res.issues:
                for issue in res.issues[:5]:
                    lines.append(f"        • {issue}")
                if len(res.issues) > 5:
                    lines.append(f"        ... and {len(res.issues) - 5} more")
        return "\n".join(lines)
