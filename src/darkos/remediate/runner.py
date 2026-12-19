"""Closed-loop autonomous remediation runner and fleet sweep coordinator (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import subprocess
import sys
from typing import Any, List, Optional, Union

from ..ingest.quarantine import QuarantineWorkspace
from ..ingest.scorer import QualityScorer
from .models import RemediationRecord, RemediationReport
from .planner import RemediationPlanner
from .scaffolder import RemediationScaffolder
from .testgen import RemediationTestGen


class RemediationRunner:
    """Orchestrates closed-loop remediation: score -> plan -> scaffold -> testgen -> verify -> rescore -> gate."""

    def __init__(self, quarantine: Optional[QuarantineWorkspace] = None) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()
        self.planner = RemediationPlanner(quarantine=self.quarantine)
        self.scaffolder = RemediationScaffolder(quarantine=self.quarantine)
        self.testgen = RemediationTestGen(quarantine=self.quarantine)

    def remediate_repo(
        self,
        target: Union[str, Path],
        dry_run: bool = False,
        min_admit_score: float = 70.0,
    ) -> RemediationRecord:
        """Executes full closed-loop remediation on a single repository."""
        now_str = datetime.now(timezone.utc).isoformat()
        if isinstance(target, Path) or ("/" in str(target) and Path(str(target)).exists()):
            repo_path = Path(target)
        else:
            entry = self.quarantine.get_entry(str(target))
            repo_path = entry.staged_path if entry and entry.staged_path.exists() else Path(str(target))

        repo_name = repo_path.resolve().name or str(target)

        if not repo_path or not repo_path.exists():
            return RemediationRecord(
                repo_name=repo_name,
                repo_path=repo_path or Path(str(target)),
                initial_score=0.0,
                initial_grade="D/F",
                final_score=0.0,
                final_grade="D/F",
                score_delta=0.0,
                admitted=False,
                verified=False,
                timestamp=now_str,
            )

        # 1. Baseline scoring and planning
        base_sc = QualityScorer.score_repository(repo_path)
        plan = self.planner.analyze(repo_path, scorecard=base_sc)

        tasks_executed: List[str] = [f"[{t.task_type.value}] {t.description}" for t in plan.tasks]

        # 2. Scaffolding (manifests, packaging, docs, license)
        self.scaffolder.scaffold(repo_path, dry_run=dry_run)

        # 3. Test generation (hermetic pytest suites)
        self.testgen.generate(repo_path, dry_run=dry_run)

        # 4. Verification execution via isolated subprocess
        verified = True
        if not dry_run:
            test_dir = repo_path / "tests" if (repo_path / "tests").is_dir() else repo_path / "test"
            if test_dir.is_dir():
                try:
                    res = subprocess.run(
                        [sys.executable, "-m", "pytest", str(test_dir), "-q", "--no-header"],
                        capture_output=True,
                        text=True,
                        timeout=30,
                    )
                    verified = (res.returncode == 0)
                except Exception:
                    verified = False
            else:
                verified = False

        # 5. Re-scoring
        if dry_run:
            final_score = plan.projected_score
            final_grade = plan.projected_grade
            sec_ok = True
        else:
            post_sc = QualityScorer.score_repository(repo_path)
            final_score = post_sc.total_score
            final_grade = post_sc.grade
            sec_ok = (post_sc.security_verdict != "BREACH")

        score_delta = max(0.0, round(final_score - base_sc.total_score, 2))
        admitted = (final_score >= min_admit_score) and verified and sec_ok

        return RemediationRecord(
            repo_name=repo_name,
            repo_path=repo_path,
            initial_score=base_sc.total_score,
            initial_grade=base_sc.grade,
            final_score=final_score,
            final_grade=final_grade,
            score_delta=score_delta,
            admitted=admitted,
            verified=verified,
            tasks_executed=tasks_executed,
            timestamp=now_str,
        )

    def run_sweep(
        self,
        target_root: Optional[Path] = None,
        min_grade: str = "B",
        dry_run: bool = False,
        max_count: int = 100,
    ) -> RemediationReport:
        """Executes remediation sweep across quarantine staging or target root."""
        now_str = datetime.now(timezone.utc).isoformat()
        repo_paths: List[Path] = []

        if target_root and target_root.exists():
            for p in sorted(target_root.iterdir()):
                if p.is_dir() and not p.name.startswith("."):
                    repo_paths.append(p)
        else:
            entries = self.quarantine.list_entries()
            for e in entries:
                if e.staged_path and e.staged_path.exists():
                    repo_paths.append(e.staged_path)

        repo_paths = repo_paths[:max_count]
        records: List[RemediationRecord] = []
        min_score = 70.0 if min_grade.upper() == "B" else 85.0 if min_grade.upper() == "A" else 50.0

        for rpath in repo_paths:
            rec = self.remediate_repo(rpath, dry_run=dry_run, min_admit_score=min_score)
            records.append(rec)

        total_eval = len(records)
        total_elevated = sum(1 for r in records if r.admitted)
        avg_init = round(sum(r.initial_score for r in records) / total_eval, 2) if total_eval else 0.0
        avg_final = round(sum(r.final_score for r in records) / total_eval, 2) if total_eval else 0.0
        avg_gain = round(sum(r.score_delta for r in records) / total_eval, 2) if total_eval else 0.0

        return RemediationReport(
            total_evaluated=total_eval,
            total_elevated=total_elevated,
            average_initial_score=avg_init,
            average_final_score=avg_final,
            average_score_gain=avg_gain,
            records=records,
            generated_at=now_str,
        )
