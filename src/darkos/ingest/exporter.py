"""Fleet Admission Exporter and Manifest Synchronizer (Standard 50)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Dict, List, Optional

from .classifier import TaxonomyClassifier
from .models import (
    FleetAdmissionManifest,
    FleetAdmissionRecord,
    QualityScorecard,
)
from .quarantine import QuarantineWorkspace
from .scorer import QualityScorer


class AdmissionExporter:
    """Discovers, gates, and exports qualified quarantine repositories into domain partitions."""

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

    def export_repo(
        self,
        source_repo: Path | str,
        target_dir: Optional[Path] = None,
        dry_run: bool = False,
        scorecard: Optional[QualityScorecard] = None,
    ) -> Optional[FleetAdmissionRecord]:
        """Evaluates admission gate and exports qualified repository to domain partition (Inv-Fleet-Export-61)."""
        repo_path = Path(source_repo).resolve()
        if not repo_path.exists() or not repo_path.is_dir():
            return None

        # 1. Quality & Security Evaluation
        sc = scorecard
        if sc is None:
            for sc_name in [".darkos_scorecard.json", "scorecard.json"]:
                sc_file = repo_path / sc_name
                if sc_file.exists():
                    try:
                        with open(sc_file, "r", encoding="utf-8") as f:
                            sc_data = json.load(f)
                            if "total_score" not in sc_data and "composite_score" in sc_data:
                                sc_data["total_score"] = sc_data["composite_score"]
                            if "repo_path" not in sc_data:
                                sc_data["repo_path"] = str(repo_path)
                            if "recommended_taxonomy" not in sc_data and "taxonomy_domain" in sc_data:
                                sc_data["recommended_taxonomy"] = sc_data["taxonomy_domain"]
                            sc = QualityScorecard.from_dict(sc_data)
                            break
                    except Exception:
                        pass
        if sc is None:
            sc = QualityScorer.score_repository(repo_path)
        allowed_grades = {"A"} if self.min_grade == "A" else {"A", "B"} if self.min_grade == "B" else {"A", "B", "C"}

        # Inv-Fleet-Export-61: fatal security breach or sub-threshold score disqualifies export
        if sc.security_verdict == "BREACH" or sc.total_score < self.min_score or sc.grade not in allowed_grades:
            return None

        # 2. 9-Domain Taxonomy Classification
        if sc and sc.recommended_taxonomy:
            domain = sc.recommended_taxonomy
        else:
            classification = TaxonomyClassifier.classify(repo_path)
            domain = classification.primary_domain or "software-engineering"

        # 3. Path sanitization & domain staging
        dest_root = (target_dir or self.admit_dir).resolve()
        safe_repo_name = Path(repo_path.name).name  # Prevent directory traversal
        safe_domain = Path(domain).name
        staged_path = dest_root / safe_domain / safe_repo_name

        if not dry_run:
            staged_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(repo_path, staged_path, dirs_exist_ok=True)

        now_str = datetime.now(timezone.utc).isoformat()
        return FleetAdmissionRecord(
            repo_name=safe_repo_name,
            source_path=repo_path,
            staged_path=staged_path,
            score=sc.total_score,
            grade=sc.grade,
            taxonomy_domain=safe_domain,
            security_verdict=sc.security_verdict,
            exported_at=now_str,
        )

    def export_fleet(
        self,
        source_root: Path | str,
        target_dir: Optional[Path] = None,
        dry_run: bool = False,
        manifest_path: Optional[Path] = None,
    ) -> FleetAdmissionManifest:
        """Batch exports all qualified candidate repositories across a source directory."""
        src_path = Path(source_root).resolve()
        dest_root = (target_dir or self.admit_dir).resolve()

        records: List[FleetAdmissionRecord] = []
        domain_dist: Dict[str, int] = {}

        if src_path.exists() and src_path.is_dir():
            candidate_dirs = sorted([d for d in src_path.iterdir() if d.is_dir() and not d.name.startswith(".")])
            for candidate in candidate_dirs:
                record = self.export_repo(candidate, target_dir=dest_root, dry_run=dry_run)
                if record:
                    records.append(record)
                    domain_dist[record.taxonomy_domain] = domain_dist.get(record.taxonomy_domain, 0) + 1

        now_str = datetime.now(timezone.utc).isoformat()
        manifest = FleetAdmissionManifest(
            total_exported=len(records),
            target_dir=dest_root,
            domain_distribution=domain_dist,
            records=records,
            generated_at=now_str,
        )

        if not dry_run:
            dest_root.mkdir(parents=True, exist_ok=True)
            out_file = Path(manifest_path) if manifest_path else (dest_root / "admitted_fleet.json")
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_text(manifest.to_json(), encoding="utf-8")

        return manifest
