"""Autonomous fleet code repair pipeline and sweep coordinator (Standard 50 / Standard 31)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .diagnostics import ASTDeficitDiagnoser
from .engine import CognitiveRepairEngine
from .llm import LLMDriver, MockRepairDriver
from .verifier import RepairVerifier


@dataclass
class RepairSweepRecord:
    """Record of a repair and verification cycle for a single repository."""

    repo_name: str
    repo_path: str
    initial_deficits: int
    repaired_deficits: int
    status: str  # REPAIRED, CLEAN, FAILED, REJECTED_BY_GATE
    verification_verdict: str  # PASS, FAIL, SKIPPED
    attempts: int = 0
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass
class RepairSweepSummary:
    """Aggregated outcome of a fleet-wide cognitive repair sweep."""

    target_root: str
    total_candidates: int
    repaired_count: int
    clean_count: int
    failed_count: int
    verified_count: int
    dry_run: bool
    records: List[RepairSweepRecord] = field(default_factory=list)
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "target_root": self.target_root,
            "total_candidates": self.total_candidates,
            "repaired_count": self.repaired_count,
            "clean_count": self.clean_count,
            "failed_count": self.failed_count,
            "verified_count": self.verified_count,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp,
            "records": [r.to_dict() for r in self.records],
        }

    def human_summary(self) -> str:
        lines = [
            "🚀 Cognitive Repair Fleet Sweep Summary:",
            f"   Target Root:    {self.target_root}",
            f"   Candidates:     {self.total_candidates}",
            f"   Repaired:       {self.repaired_count}",
            f"   Clean:          {self.clean_count}",
            f"   Failed/Blocked: {self.failed_count}",
            f"   Gate Verified:  {self.verified_count}",
            f"   Mode:           {'SIMULATION (dry-run)' if self.dry_run else 'APPLIED'}",
            "   Repository Breakdown:",
        ]
        for r in self.records:
            icon = (
                "✅" if r.status in ("REPAIRED", "CLEAN") and r.verification_verdict in ("PASS", "SKIPPED")
                else "❌"
            )
            lines.append(
                f"     {icon} {r.repo_name}: {r.status} (verdict: {r.verification_verdict}, "
                f"deficits: {r.repaired_deficits}/{r.initial_deficits})"
            )
        return "\n".join(lines)



class FleetRepairPipeline:
    """Orchestrates cognitive repair across fleets of quarantined workspaces."""

    def __init__(
        self,
        target_root: Path | str,
        driver: Optional[LLMDriver] = None,
        max_retries: int = 3,
        strict: bool = False,
    ) -> None:
        self.target_root = Path(target_root).resolve()
        self.driver = driver or MockRepairDriver()
        self.max_retries = max_retries
        self.strict = strict

    def discover_candidates(self) -> List[Path]:
        """Discovers candidate repositories within the target root."""
        if not self.target_root.exists():
            return []

        # If target has Python files directly and is not a container dir, treat as single candidate
        direct_py = list(self.target_root.glob("*.py"))
        subdirs = [p for p in sorted(self.target_root.iterdir()) if p.is_dir() and not p.name.startswith(".")]

        if direct_py and not subdirs:
            return [self.target_root]

        candidates: List[Path] = []
        for s in subdirs:
            # Check if directory contains python files
            if any(s.rglob("*.py")):
                candidates.append(s)

        # Fallback to target root itself if no child contains Python files
        if not candidates and direct_py:
            candidates.append(self.target_root)

        return candidates

    def sweep(
        self,
        apply: bool = False,
        dry_run: bool = True,
        run_tests: bool = False,
    ) -> RepairSweepSummary:
        """Executes diagnostics, sandboxed repair, and verification across all candidates."""
        candidates = self.discover_candidates()
        records: List[RepairSweepRecord] = []
        repaired_cnt = 0
        clean_cnt = 0
        failed_cnt = 0
        verified_cnt = 0

        for cand in candidates:
            rec = self._process_candidate(cand, apply=apply, dry_run=dry_run, run_tests=run_tests)
            records.append(rec)

            if rec.status == "CLEAN":
                clean_cnt += 1
            elif rec.status == "REPAIRED":
                repaired_cnt += 1
            else:
                failed_cnt += 1

            if rec.verification_verdict == "PASS":
                verified_cnt += 1

        return RepairSweepSummary(
            target_root=str(self.target_root),
            total_candidates=len(candidates),
            repaired_count=repaired_cnt,
            clean_count=clean_cnt,
            failed_count=failed_cnt,
            verified_count=verified_cnt,
            dry_run=dry_run,
            records=records,
        )

    def _process_candidate(
        self,
        candidate: Path,
        apply: bool,
        dry_run: bool,
        run_tests: bool,
    ) -> RepairSweepRecord:
        """Processes a single repository through diagnosis, repair, and verification."""
        repo_name = candidate.name
        diagnoser = ASTDeficitDiagnoser(candidate)
        deficits = diagnoser.diagnose_all()

        if not deficits:
            verifier = RepairVerifier(candidate, strict=self.strict)
            rep = verifier.verify(run_tests=run_tests)
            return RepairSweepRecord(
                repo_name=repo_name,
                repo_path=str(candidate),
                initial_deficits=0,
                repaired_deficits=0,
                status="CLEAN",
                verification_verdict=rep.verdict,
                message="No deficits detected; verified clean",
            )

        # Run cognitive repair engine
        engine = CognitiveRepairEngine(
            candidate,
            driver=self.driver,
            max_retries=self.max_retries,
        )
        summary = engine.repair_repository(apply=apply, dry_run=dry_run)

        if dry_run:
            status = "REPAIRED" if summary.files_repaired > 0 else "FAILED"
            v_verdict = "SKIPPED"
            msg = f"Simulated repairs: {summary.files_repaired} files, {summary.total_deficits_resolved} deficits"
        else:
            verifier = RepairVerifier(candidate, strict=self.strict)
            v_report = verifier.verify(run_tests=run_tests)
            v_verdict = v_report.verdict
            if summary.files_repaired > 0:
                status = "REPAIRED" if v_report.verdict == "PASS" else "REJECTED_BY_GATE"
            else:
                status = "FAILED"
            msg = f"Repairs: {summary.files_repaired} files, Gate: {v_report.verdict}"

        return RepairSweepRecord(
            repo_name=repo_name,
            repo_path=str(candidate),
            initial_deficits=len(deficits),
            repaired_deficits=summary.total_deficits_resolved,
            status=status,
            verification_verdict=v_verdict,
            attempts=sum(r.attempts for r in summary.records),
            message=msg,
        )

