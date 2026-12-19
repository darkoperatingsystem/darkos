"""Admission Threshold Gate and Selective Ingestion Pipeline (Standard 50)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional

from ..feed.engine import SensoryGraphEngine
from ..skills.harvester import SkillHarvester
from .classifier import TaxonomyClassification, TaxonomyClassifier
from .models import QualityScorecard, QuarantineEntry, QuarantineStatus
from .quarantine import QuarantineWorkspace
from .scorer import QualityScorer


@dataclass
class AdmissionDecision:
    """Formal admission decision record for a candidate repository."""

    repo_name: str
    repo_path: Path
    status: QuarantineStatus
    score: float
    grade: str
    taxonomy_domain: str
    admitted_path: Optional[Path] = None
    harvested_skills_count: int = 0
    indexed_feed: bool = False
    reasons: List[str] = field(default_factory=list)
    admitted_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes decision to JSON-safe dictionary."""
        return {
            "repo_name": self.repo_name,
            "repo_path": str(self.repo_path),
            "status": self.status.value,
            "score": round(self.score, 2),
            "grade": self.grade,
            "taxonomy_domain": self.taxonomy_domain,
            "admitted_path": str(self.admitted_path) if self.admitted_path else None,
            "harvested_skills_count": self.harvested_skills_count,
            "indexed_feed": self.indexed_feed,
            "reasons": self.reasons,
            "admitted_at": self.admitted_at,
        }


class AdmissionGate:
    """Evaluates repositories against admission thresholds and executes downstream ingestion."""

    GRADE_THRESHOLDS = {"A": 85.0, "B": 70.0, "C": 50.0}

    def __init__(
        self,
        quarantine: Optional[QuarantineWorkspace] = None,
        min_grade: str = "B",
        min_score: Optional[float] = None,
        admit_dir: Optional[Path] = None,
    ) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()
        self.min_grade = min_grade.upper()
        self.min_score = min_score if min_score is not None else self.GRADE_THRESHOLDS.get(self.min_grade, 70.0)
        self.admit_dir = (admit_dir or (self.quarantine.root / "admitted")).resolve()

    def evaluate_scorecard(self, repo_path: Path, scorecard: Optional[QualityScorecard] = None) -> QualityScorecard:
        """Retrieves existing or generates a new 6-pillar scorecard."""
        return scorecard or QualityScorer.score_repository(repo_path)

    def admit_repository(
        self,
        target: Path | str,
        scorecard: Optional[QualityScorecard] = None,
        harvest_skills: bool = False,
        index_feed: bool = False,
        dry_run: bool = False,
    ) -> AdmissionDecision:
        """Evaluates admission gate and executes selective ingestion hooks (Inv-Gate-59.3)."""
        now_str = datetime.now(timezone.utc).isoformat()
        target_path = Path(target) if isinstance(target, Path) or ("/" in str(target) and Path(target).exists()) else None
        entry: Optional[QuarantineEntry] = None

        if target_path and target_path.exists():
            entry = self.quarantine.get_entry(f"{target_path.parent.name}/{target_path.name}")
        else:
            entry = self.quarantine.get_entry(str(target))
            if entry and entry.staged_path.exists():
                target_path = entry.staged_path
            else:
                target_path = Path(str(target))

        if not target_path or not target_path.exists():
            return AdmissionDecision(
                repo_name=str(target),
                repo_path=target_path or Path(str(target)),
                status=QuarantineStatus.REJECTED,
                score=0.0,
                grade="D/F",
                taxonomy_domain="software-engineering",
                reasons=[f"Target repository path does not exist: '{target}'"],
                admitted_at=now_str,
            )

        sc = self.evaluate_scorecard(target_path, scorecard)
        taxonomy = TaxonomyClassifier.classify(target_path)
        reasons: List[str] = []
        status: QuarantineStatus
        admitted_path: Optional[Path] = None
        harvested_count = 0
        feed_indexed = False

        allowed_grades = {"A"} if self.min_grade == "A" else {"A", "B"} if self.min_grade == "B" else {"A", "B", "C"}

        # Inv-Gate-59.3: Security breach or fatal score fails admission
        if sc.security_verdict == "BREACH":
            status = QuarantineStatus.REJECTED
            reasons.append("Fatal security breach detected; repository permanently rejected.")
        elif sc.total_score >= self.min_score and sc.grade in allowed_grades:
            status = QuarantineStatus.ADMITTED
            reasons.append(f"Score {sc.total_score:.1f} meets threshold {self.min_score:.1f} (Grade {sc.grade}).")

            if not dry_run:
                # 1. Stage admitted repository into taxonomy partition
                admitted_path = self.admit_dir / taxonomy.primary_domain / target_path.name
                admitted_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copytree(target_path, admitted_path, dirs_exist_ok=True)

                # 2. Selective Feed Ingestion (Standard 11)
                if index_feed:
                    SensoryGraphEngine().index_repository(target_path)
                    feed_indexed = True
                    reasons.append("Sensory knowledge graph indexed into darkos.feed.")

                # 3. Selective Skill Harvesting (Standard 15 / Inv-Selective-Harvest-59.3)
                if harvest_skills:
                    skills = SkillHarvester.discover_skills(scan_roots=[target_path])
                    if skills:
                        vault = self.quarantine.root.parent / "central_skills" / "skills"
                        vault.mkdir(parents=True, exist_ok=True)
                        SkillHarvester.harmonize_skills(skills, target_dir=vault)
                    harvested_count = len(skills)
                    reasons.append(f"Selectively harvested {harvested_count} agent skills.")
        elif sc.total_score >= 50.0:
            status = QuarantineStatus.REMEDIATE
            reasons.append(f"Score {sc.total_score:.1f} (Grade C); retained in quarantine for remediation.")
        else:
            status = QuarantineStatus.REJECTED
            reasons.append(f"Score {sc.total_score:.1f} (Grade {sc.grade}) below minimum standard; rejected.")

        # Update quarantine manifest
        if entry:
            entry.score = sc.total_score
            entry.grade = sc.grade
            entry.status = status
            self.quarantine.save_manifest()

        return AdmissionDecision(
            repo_name=target_path.name,
            repo_path=target_path,
            status=status,
            score=sc.total_score,
            grade=sc.grade,
            taxonomy_domain=taxonomy.primary_domain,
            admitted_path=admitted_path,
            harvested_skills_count=harvested_count,
            indexed_feed=feed_indexed,
            reasons=reasons,
            admitted_at=now_str,
        )

    def admit_all(
        self,
        harvest_skills: bool = False,
        index_feed: bool = False,
        dry_run: bool = False,
    ) -> List[AdmissionDecision]:
        """Runs admission gate across all staged quarantine repositories."""
        decisions: List[AdmissionDecision] = []
        for entry in self.quarantine.list_entries():
            if entry.staged_path.exists():
                dec = self.admit_repository(
                    target=entry.staged_path,
                    harvest_skills=harvest_skills,
                    index_feed=index_feed,
                    dry_run=dry_run,
                )
                decisions.append(dec)
        return decisions
