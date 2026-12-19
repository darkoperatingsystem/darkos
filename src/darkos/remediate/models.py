"""Strongly-typed data models for autonomous quarantine remediation (Standard 50)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import json
from pathlib import Path
from typing import Any, Dict, List


class RemediationTaskType(str, Enum):
    """Categorical classification of remediation tasks."""

    PACKAGING_SYNTHESIS = "PACKAGING_SYNTHESIS"
    TEST_SUITE_SYNTHESIS = "TEST_SUITE_SYNTHESIS"
    DOCUMENTATION_EXPANSION = "DOCUMENTATION_EXPANSION"
    AST_FORMATTING = "AST_FORMATTING"
    SECURITY_HARDENING = "SECURITY_HARDENING"


@dataclass
class PillarDeficit:
    """Diagnosed deficiency in a specific quality scoring pillar."""

    pillar_key: str
    pillar_name: str
    current_score: float
    max_score: float
    deficit: float
    priority: int
    findings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes deficit record to dictionary."""
        return {
            "pillar_key": self.pillar_key,
            "pillar_name": self.pillar_name,
            "current_score": round(self.current_score, 2),
            "max_score": round(self.max_score, 2),
            "deficit": round(self.deficit, 2),
            "priority": self.priority,
            "findings": self.findings,
        }


@dataclass
class RemediationTask:
    """Actionable remediation recipe targeting a diagnosed quality deficit."""

    task_id: str
    task_type: RemediationTaskType
    target_pillar: str
    description: str
    expected_point_gain: float
    target_files: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes task recipe to dictionary."""
        return {
            "task_id": self.task_id,
            "task_type": self.task_type.value,
            "target_pillar": self.target_pillar,
            "description": self.description,
            "expected_point_gain": round(self.expected_point_gain, 2),
            "target_files": self.target_files,
            "details": self.details,
        }


@dataclass
class RemediationPlan:
    """Deterministic remediation plan and score elevation forecast for a repository."""

    repo_name: str
    repo_path: Path
    initial_score: float
    initial_grade: str
    deficits: List[PillarDeficit] = field(default_factory=list)
    tasks: List[RemediationTask] = field(default_factory=list)
    projected_score: float = 0.0
    projected_grade: str = "B"
    generated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes remediation plan to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name,
            "repo_path": str(self.repo_path),
            "initial_score": round(self.initial_score, 2),
            "initial_grade": self.initial_grade,
            "deficits": [d.to_dict() for d in self.deficits],
            "tasks": [t.to_dict() for t in self.tasks],
            "projected_score": round(self.projected_score, 2),
            "projected_grade": self.projected_grade,
            "generated_at": self.generated_at,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serializes remediation plan to JSON formatted string."""
        return json.dumps(self.to_dict(), indent=indent)

    def summary(self) -> str:
        """Generates concise text summary of the remediation plan."""
        lines = [
            f"🛠️  Remediation Plan: {self.repo_name}",
            f"   Initial Quality : Grade {self.initial_grade} ({self.initial_score:.1f} pts)",
            f"   Forecast Quality: Grade {self.projected_grade} ({self.projected_score:.1f} pts)",
            f"   Actionable Tasks: {len(self.tasks)} recipes planned",
        ]
        for t in self.tasks:
            lines.append(f"   • [{t.task_type.value}] +{t.expected_point_gain:.1f} pts -> {t.description}")
        return "\n".join(lines)


@dataclass
class ScaffoldResult:
    """Telemetry report produced by autonomous manifest and documentation scaffolding."""

    repo_name: str
    repo_path: Path
    files_created: List[str] = field(default_factory=list)
    dependencies_detected: List[str] = field(default_factory=list)
    dry_run: bool = False
    timestamp: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes scaffold result to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name,
            "repo_path": str(self.repo_path),
            "files_created": self.files_created,
            "dependencies_detected": self.dependencies_detected,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serializes scaffold result to JSON formatted string."""
        return json.dumps(self.to_dict(), indent=indent)

    def summary(self) -> str:
        """Generates concise text summary of the scaffolding result."""
        prefix = "[DRY RUN] " if self.dry_run else ""
        lines = [
            f"📦 {prefix}Scaffold Result: {self.repo_name}",
            f"   Files Generated: {len(self.files_created)}",
        ]
        for f in self.files_created:
            lines.append(f"   • {f}")
        deps = ", ".join(self.dependencies_detected) or "none"
        lines.append(f"   Dependencies Detected: {len(self.dependencies_detected)} ({deps})")
        return "\n".join(lines)


@dataclass
class TestGenResult:
    """Telemetry report produced by autonomous test suite generation."""

    __test__ = False

    repo_name: str
    repo_path: Path
    test_files_created: List[str] = field(default_factory=list)
    symbols_tested: List[str] = field(default_factory=list)
    dry_run: bool = False
    timestamp: str = ""

    @property
    def files_created(self) -> List[str]:
        """Convenience alias matching ScaffoldResult."""
        return self.test_files_created

    def to_dict(self) -> Dict[str, Any]:
        """Serializes testgen result to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name,
            "repo_path": str(self.repo_path),
            "test_files_created": self.test_files_created,
            "symbols_tested": self.symbols_tested,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp,
        }

    def to_json(self, indent: int = 2) -> str:
        """Serializes testgen result to JSON formatted string."""
        return json.dumps(self.to_dict(), indent=indent)

    def summary(self) -> str:
        """Generates concise text summary of the test generation result."""
        prefix = "[DRY RUN] " if self.dry_run else ""
        lines = [
            f"🧪 {prefix}TestGen Result: {self.repo_name}",
            f"   Test Files Generated: {len(self.test_files_created)}",
        ]
        for f in self.test_files_created:
            lines.append(f"   • {f}")
        lines.append(f"   Symbols Covered: {len(self.symbols_tested)}")
        return "\n".join(lines)


@dataclass
class RemediationRecord:
    """Individual repository remediation execution record."""

    repo_name: str
    repo_path: Path
    initial_score: float
    initial_grade: str
    final_score: float
    final_grade: str
    score_delta: float
    admitted: bool
    verified: bool
    tasks_executed: List[str] = field(default_factory=list)
    timestamp: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes remediation record to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name, "repo_path": str(self.repo_path),
            "initial_score": round(self.initial_score, 2), "initial_grade": self.initial_grade,
            "final_score": round(self.final_score, 2), "final_grade": self.final_grade,
            "score_delta": round(self.score_delta, 2), "admitted": self.admitted,
            "verified": self.verified, "tasks_executed": self.tasks_executed, "timestamp": self.timestamp,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def summary(self) -> str:
        """Generates concise text summary of individual repository remediation."""
        st = "ADMITTED" if self.admitted else "RETAINED"
        return f"🔄 Remediation: {self.repo_name} | {self.initial_grade} ({self.initial_score:.1f}) -> {self.final_grade} ({self.final_score:.1f}) [+{self.score_delta:.1f} pts] | Status: {st} | Verified: {self.verified}"


@dataclass
class RemediationReport:
    """Comprehensive fleet remediation sweep telemetry and audit report."""

    total_evaluated: int = 0
    total_elevated: int = 0
    average_initial_score: float = 0.0
    average_final_score: float = 0.0
    average_score_gain: float = 0.0
    records: List[RemediationRecord] = field(default_factory=list)
    generated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes remediation report to JSON-safe dictionary."""
        return {
            "total_evaluated": self.total_evaluated, "total_elevated": self.total_elevated,
            "average_initial_score": round(self.average_initial_score, 2),
            "average_final_score": round(self.average_final_score, 2),
            "average_score_gain": round(self.average_score_gain, 2),
            "records": [r.to_dict() for r in self.records], "generated_at": self.generated_at,
        }

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), indent=indent)

    def generate_dossier(self) -> str:
        """Synthesizes structured Markdown audit dossier for fleet remediation."""
        pct = f" ({self.total_elevated / self.total_evaluated * 100:.1f}%)" if self.total_evaluated else ""
        lines = [
            "# Autonomous Quarantine Remediation Dossier", "",
            f"**Generated:** {self.generated_at}  ",
            f"**Total Evaluated:** {self.total_evaluated}  ",
            f"**Total Elevated to Grade B/A:** {self.total_elevated}{pct}  ",
            f"**Average Baseline Score:** {self.average_initial_score:.1f} pts  ",
            f"**Average Post-Remediation Score:** {self.average_final_score:.1f} pts  ",
            f"**Average Score Gain:** +{self.average_score_gain:.1f} pts  ", "",
            "## Remediation Execution Summary", "",
            "| Repository | Initial | Final | Gain | Verified | Admission Status |",
            "|---|---|---|---|---|---|",
        ]
        for r in self.records:
            status = f"✅ Admitted (Grade {r.final_grade})" if r.admitted else "⚠️ Held in Staging"
            v_icon = "✅ Pass" if r.verified else "❌ Fail"
            lines.append(f"| `{r.repo_name}` | {r.initial_grade} ({r.initial_score:.1f}) | {r.final_grade} ({r.final_score:.1f}) | +{r.score_delta:.1f} | {v_icon} | {status} |")
        return "\n".join(lines)




