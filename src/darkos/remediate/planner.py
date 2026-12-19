"""Remediation Deficit Diagnostic & Recipe Engine (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

from ..ingest.models import QualityScorecard
from ..ingest.quarantine import QuarantineWorkspace
from ..ingest.scorer import QualityScorer
from .models import PillarDeficit, RemediationPlan, RemediationTask, RemediationTaskType


class RemediationPlanner:
    """Diagnoses 6-pillar score deficits and formulates targeted remediation recipes."""

    PILLAR_THRESHOLDS = {
        "build": (15.0, 15.0, 1),      # (target_min, max_pts, priority)
        "testing": (16.0, 20.0, 2),
        "docs": (15.0, 20.0, 3),
        "health": (18.0, 20.0, 4),
        "security": (15.0, 15.0, 0),
        "taxonomy": (8.0, 10.0, 5),
    }

    def __init__(self, quarantine: Optional[QuarantineWorkspace] = None) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()

    def diagnose_deficits(self, scorecard: QualityScorecard) -> List[PillarDeficit]:
        """Identifies specific point deficits across all 6 quality pillars."""
        deficits: List[PillarDeficit] = []
        for pkey, (target_min, max_pts, prio) in self.PILLAR_THRESHOLDS.items():
            pscore = scorecard.pillars.get(pkey)
            current = pscore.score if pscore else 0.0
            pname = pscore.name if pscore else pkey.capitalize()
            findings = list(pscore.findings) if pscore else []

            if current < target_min or (pkey == "security" and scorecard.security_verdict == "BREACH"):
                deficits.append(
                    PillarDeficit(
                        pillar_key=pkey,
                        pillar_name=pname,
                        current_score=current,
                        max_score=max_pts,
                        deficit=round(max_pts - current, 2),
                        priority=prio,
                        findings=findings,
                    )
                )
        return sorted(deficits, key=lambda d: d.priority)

    def formulate_tasks(self, repo_path: Path, deficits: List[PillarDeficit]) -> List[RemediationTask]:
        """Translates diagnosed deficits into ordered, actionable remediation recipes."""
        tasks: List[RemediationTask] = []
        for defc in deficits:
            if defc.pillar_key == "build":
                tasks.append(
                    RemediationTask(
                        task_id="TASK-BUILD-01",
                        task_type=RemediationTaskType.PACKAGING_SYNTHESIS,
                        target_pillar="build",
                        description="Synthesize standard pyproject.toml packaging manifest, entrypoints, and uv lockfile",
                        expected_point_gain=min(15.0, defc.deficit),
                        target_files=["pyproject.toml"],
                        details={"manifest_type": "pyproject.toml", "fast_toolchain": "uv"},
                    )
                )
            elif defc.pillar_key == "testing":
                tasks.append(
                    RemediationTask(
                        task_id="TASK-TEST-01",
                        task_type=RemediationTaskType.TEST_SUITE_SYNTHESIS,
                        target_pillar="testing",
                        description="Generate hermetic AST-driven pytest suite and pytest.ini runner configuration",
                        expected_point_gain=min(16.0, defc.deficit),
                        target_files=["tests/test_smoke.py", "pytest.ini"],
                        details={"runner": "pytest", "min_assertions": 3},
                    )
                )
            elif defc.pillar_key == "docs":
                tasks.append(
                    RemediationTask(
                        task_id="TASK-DOCS-01",
                        task_type=RemediationTaskType.DOCUMENTATION_EXPANSION,
                        target_pillar="docs",
                        description="Expand structured README.md with project architecture, intent, and usage guides",
                        expected_point_gain=min(8.0, defc.deficit),
                        target_files=["README.md", "docs/ARCHITECTURE.md"],
                        details={"min_readme_chars": 500},
                    )
                )
            elif defc.pillar_key == "health":
                tasks.append(
                    RemediationTask(
                        task_id="TASK-HEALTH-01",
                        task_type=RemediationTaskType.AST_FORMATTING,
                        target_pillar="health",
                        description="Clean up AST formatting, docstring conventions, and file size compliance",
                        expected_point_gain=min(3.0, defc.deficit),
                        target_files=["*.py"],
                        details={"max_loc_per_file": 250},
                    )
                )
            elif defc.pillar_key == "security" and defc.deficit > 0:
                tasks.append(
                    RemediationTask(
                        task_id="TASK-SEC-01",
                        task_type=RemediationTaskType.SECURITY_HARDENING,
                        target_pillar="security",
                        description="Eliminate credential leaks, unquoted commands, or unsafe shell patterns",
                        expected_point_gain=min(15.0, defc.deficit),
                        target_files=["*"],
                        details={"scanner": "SecurityScanner"},
                    )
                )
        return tasks

    def analyze(self, target: Path | str, scorecard: Optional[QualityScorecard] = None) -> RemediationPlan:
        """Runs end-to-end deficit diagnosis and generates a deterministic remediation plan."""
        now_str = datetime.now(timezone.utc).isoformat()
        target_path: Optional[Path] = None

        if isinstance(target, Path) or ("/" in str(target) and Path(str(target)).exists()):
            target_path = Path(target)
        else:
            entry = self.quarantine.get_entry(str(target))
            target_path = entry.staged_path if entry and entry.staged_path.exists() else Path(str(target))

        if not target_path or not target_path.exists():
            return RemediationPlan(
                repo_name=str(target),
                repo_path=target_path or Path(str(target)),
                initial_score=0.0,
                initial_grade="D/F",
                generated_at=now_str,
            )

        sc = scorecard or QualityScorer.score_repository(target_path)
        deficits = self.diagnose_deficits(sc)
        tasks = self.formulate_tasks(target_path, deficits)

        projected = min(100.0, sc.total_score + sum(t.expected_point_gain for t in tasks))
        proj_grade = "A" if projected >= 85.0 else "B" if projected >= 70.0 else "C" if projected >= 50.0 else "D/F"

        return RemediationPlan(
            repo_name=target_path.resolve().name or str(target),
            repo_path=target_path,
            initial_score=sc.total_score,
            initial_grade=sc.grade,
            deficits=deficits,
            tasks=tasks,
            projected_score=projected,
            projected_grade=proj_grade,
            generated_at=now_str,
        )
