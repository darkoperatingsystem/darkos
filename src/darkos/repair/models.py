"""Data models and schemas for cognitive code repair (Standard 50 / Standard 31)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional


class DeficitType(str, Enum):
    """Categorization of code deficits requiring cognitive repair."""

    SYNTAX_ERROR = "SYNTAX_ERROR"
    IMPORT_ERROR = "IMPORT_ERROR"
    TYPE_DEFICIT = "TYPE_DEFICIT"
    TEST_FAILURE = "TEST_FAILURE"
    SECURITY_HYGIENE = "SECURITY_HYGIENE"
    GENERAL_DEFICIT = "GENERAL_DEFICIT"


@dataclass
class RepairDeficit:
    """Represents a localized syntactic, semantic, or runtime deficit."""

    deficit_id: str
    file_path: str  # Relative path within repository
    line_number: int
    col_offset: int
    deficit_type: DeficitType
    message: str
    snippet: str = ""
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "deficit_id": self.deficit_id,
            "file_path": self.file_path,
            "line_number": self.line_number,
            "col_offset": self.col_offset,
            "deficit_type": self.deficit_type.value,
            "message": self.message,
            "snippet": self.snippet,
            "details": self.details,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RepairDeficit:
        return cls(
            deficit_id=data["deficit_id"],
            file_path=data["file_path"],
            line_number=data.get("line_number", 0),
            col_offset=data.get("col_offset", 0),
            deficit_type=DeficitType(data.get("deficit_type", DeficitType.GENERAL_DEFICIT.value)),
            message=data.get("message", ""),
            snippet=data.get("snippet", ""),
            details=data.get("details", {}),
        )


@dataclass
class RepairPromptPayload:
    """Prompt payload formatted for local LLM inference engines (Ollama / vLLM)."""

    repo_name: str
    target_file: str
    deficits: List[RepairDeficit] = field(default_factory=list)
    system_prompt: str = ""
    user_prompt: str = ""
    file_content: str = ""
    max_tokens: int = 4096
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_name": self.repo_name,
            "target_file": self.target_file,
            "deficits": [d.to_dict() for d in self.deficits],
            "system_prompt": self.system_prompt,
            "user_prompt": self.user_prompt,
            "file_content": self.file_content,
            "max_tokens": self.max_tokens,
            "created_at": self.created_at,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RepairPromptPayload:
        return cls(
            repo_name=data["repo_name"],
            target_file=data["target_file"],
            deficits=[RepairDeficit.from_dict(d) for d in data.get("deficits", [])],
            system_prompt=data.get("system_prompt", ""),
            user_prompt=data.get("user_prompt", ""),
            file_content=data.get("file_content", ""),
            max_tokens=data.get("max_tokens", 4096),
            created_at=data.get("created_at", ""),
        )


@dataclass
class RepairPlan:
    """Structured plan containing localized deficits and generated prompt payloads."""

    repo_name: str
    repo_path: str
    total_deficits: int = 0
    deficits_by_type: Dict[str, int] = field(default_factory=dict)
    deficits: List[RepairDeficit] = field(default_factory=list)
    payloads: List[RepairPromptPayload] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_name": self.repo_name,
            "repo_path": self.repo_path,
            "total_deficits": self.total_deficits,
            "deficits_by_type": self.deficits_by_type,
            "deficits": [d.to_dict() for d in self.deficits],
            "payloads": [p.to_dict() for p in self.payloads],
        }

    def human_summary(self) -> str:
        lines = [
            f"🔍 Cognitive Repair Plan for: {self.repo_name}",
            f"   Target Path:      {self.repo_path}",
            f"   Total Deficits:   {self.total_deficits}",
        ]
        if self.deficits_by_type:
            lines.append("   Breakdown:")
            for dtype, count in sorted(self.deficits_by_type.items()):
                lines.append(f"     • {dtype}: {count}")
        if self.deficits:
            lines.append("   Deficit Coordinates:")
            for d in self.deficits[:10]:
                lines.append(f"     - [{d.deficit_type.value}] {d.file_path}:{d.line_number}:{d.col_offset} -> {d.message}")
            if len(self.deficits) > 10:
                lines.append(f"     ... and {len(self.deficits) - 10} more")
        return "\n".join(lines)


@dataclass
class RepairExecutionRecord:
    """Telemetry record for an individual file repair execution."""

    file_path: str
    initial_deficits: int
    final_deficits: int
    attempts: int
    status: str  # CONVERGED, FAILED, SIMULATED
    patch_diff: str = ""
    error_message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RepairExecutionSummary:
    """Aggregated summary of repository-wide cognitive code repair execution."""

    repo_name: str
    repo_path: str
    total_files_evaluated: int = 0
    files_repaired: int = 0
    files_failed: int = 0
    total_deficits_resolved: int = 0
    dry_run: bool = True
    records: List[RepairExecutionRecord] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo_name": self.repo_name,
            "repo_path": self.repo_path,
            "total_files_evaluated": self.total_files_evaluated,
            "files_repaired": self.files_repaired,
            "files_failed": self.files_failed,
            "total_deficits_resolved": self.total_deficits_resolved,
            "dry_run": self.dry_run,
            "records": [r.to_dict() for r in self.records],
        }

    def human_summary(self) -> str:
        tag = "[SIMULATION / DRY RUN] " if self.dry_run else ""
        lines = [
            f"🛠️ {tag}Cognitive Code Repair Complete for: {self.repo_name}",
            f"   Files Evaluated:    {self.total_files_evaluated}",
            f"   Files Repaired:     {self.files_repaired}",
            f"   Files Unresolved:   {self.files_failed}",
            f"   Deficits Cleared:   {self.total_deficits_resolved}",
        ]
        if self.records:
            lines.append("   File Results:")
            for r in self.records:
                status_icon = "✅" if r.status == "CONVERGED" else ("🔍" if r.status == "SIMULATED" else "❌")
                lines.append(f"     {status_icon} {r.file_path}: {r.status} (attempts: {r.attempts}, deficits: {r.initial_deficits} -> {r.final_deficits})")
        return "\n".join(lines)

