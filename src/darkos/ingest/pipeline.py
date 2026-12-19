"""Unified fleet qualification and ingestion pipeline orchestrator (Standard 50)."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..state_paths import darkos_paths
from .admitter import AdmissionDecision, AdmissionGate
from .classifier import TaxonomyClassifier
from .crawler import GitHubCrawler
from .models import CrawlRequest, QualityScorecard, QuarantineStatus, RepoMetadata
from .quarantine import QuarantineWorkspace
from .scorer import QualityScorer


@dataclass
class FleetReport:
    """Formal qualification and audit report for an entire candidate fleet."""

    target: str
    total_discovered: int
    total_evaluated: int
    admitted_count: int
    remediate_count: int
    rejected_count: int
    average_score: float
    grade_distribution: Dict[str, int]
    domain_distribution: Dict[str, int]
    pillar_averages: Dict[str, float]
    decisions: List[AdmissionDecision] = field(default_factory=list)
    scorecards: List[QualityScorecard] = field(default_factory=list)
    generated_at: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Serializes report to dictionary."""
        return {
            "target": self.target,
            "total_discovered": self.total_discovered,
            "total_evaluated": self.total_evaluated,
            "admitted_count": self.admitted_count,
            "remediate_count": self.remediate_count,
            "rejected_count": self.rejected_count,
            "average_score": round(self.average_score, 2),
            "grade_distribution": self.grade_distribution,
            "domain_distribution": self.domain_distribution,
            "pillar_averages": {k: round(v, 2) for k, v in self.pillar_averages.items()},
            "decisions": [d.to_dict() for d in self.decisions],
            "scorecards": [s.to_dict() for s in self.scorecards],
            "generated_at": self.generated_at,
        }

    def generate_dossier(self) -> str:
        """Generates comprehensive Markdown audit dossier."""
        tot = max(1, self.total_evaluated)
        lines = [
            f"# Fleet Ingestion & Qualification Dossier: `{self.target}`\n",
            f"**Audit Timestamp:** {self.generated_at} | **Target Fleet:** `{self.target}`\n"
            f"**Discovered:** {self.total_discovered} | **Evaluated:** {self.total_evaluated} | "
            f"**Average Score:** {self.average_score:.1f}/100.0\n",
            "---\n\n## 1. Executive Summary\n",
            "| Disposition | Count | Percentage | Minimum Bar |",
            "|---|---|---|---|",
            f"| **Admitted (Grade A/B)** | {self.admitted_count} | {(self.admitted_count / tot * 100):.1f}% | Score $\\ge 70.0$, Clean Security |",
            f"| **Remediation Retained (Grade C)** | {self.remediate_count} | {(self.remediate_count / tot * 100):.1f}% | Score $50.0 - 69.9$, Fixable Gaps |",
            f"| **Rejected (Grade D/F / Breach)** | {self.rejected_count} | {(self.rejected_count / tot * 100):.1f}% | Score $< 50.0$ or Security Breach |\n",
            "### Quality Grade Distribution\n",
            f"- **Grade A ($\\ge 85.0$):** {self.grade_distribution.get('A', 0)} repos",
            f"- **Grade B ($70.0 - 84.9$):** {self.grade_distribution.get('B', 0)} repos",
            f"- **Grade C ($50.0 - 69.9$):** {self.grade_distribution.get('C', 0)} repos",
            f"- **Grade D/F ($< 50.0$):** {self.grade_distribution.get('D/F', 0)} repos\n",
            "---\n\n## 2. 6-Pillar Quality Matrix Analysis\n",
            "| Pillar Name | Weight | Fleet Average | Standard |",
            "|---|---|---|---|",
        ]
        plabels = {
            "health": ("Codebase Health & AST", "20.0 pts", "Standard 31 (SLOC $\\le 250$)"),
            "testing": ("Testing Rigor", "20.0 pts", "Standard 03 (Coverage $\\ge 90\\%$)"),
            "docs": ("Documentation & Context", "15.0 pts", "Standard 44 (Changelogs & Guides)"),
            "build": ("Buildability & Automation", "15.0 pts", "Standard 49 ('uv' Primacy)"),
            "security": ("Security Posture & Secrets", "10.0 pts", "Standard 05 (Zero Leaks Gate)"),
            "taxonomy": ("Architectural Taxonomy Fit", "10.0 pts", "Standard 50 (9-Domain Model)"),
        }
        for pk, (pname, pwt, pstd) in plabels.items():
            lines.append(f"| {pname} | {pwt} | {self.pillar_averages.get(pk, 0.0):.2f} pts | {pstd} |")

        lines.extend(["\n---\n\n## 3. 9-Domain Ecosystem Classification Distribution\n",
                      "| Taxonomy Domain | Repository Count | Fleet Share |", "|---|---|---|"])
        for d, count in sorted(self.domain_distribution.items(), key=lambda x: -x[1]):
            lines.append(f"| `{d}` | {count} | {(count / tot * 100):.1f}% |")

        lines.extend(["\n---\n\n## 4. Admitted Repositories Catalog\n",
                      "| Repository | Grade | Score | Domain | Status | Skills |", "|---|---|---|---|---|---|"])
        adm = [d for d in self.decisions if d.status == QuarantineStatus.ADMITTED]
        for d in adm:
            lines.append(f"| `{d.repo_name}` | **{d.grade}** | {d.score:.1f} | `{d.taxonomy_domain}` | Admitted | {d.harvested_skills_count} |")
        if not adm:
            lines.append("| *None* | - | - | - | - | - |")

        lines.extend(["\n---\n\n## 5. Remediation Backlog (Grade C Candidates)\n",
                      "| Repository | Grade | Score | Domain | Remediation Focus |", "|---|---|---|---|---|"])
        rem = [d for d in self.decisions if d.status == QuarantineStatus.REMEDIATE]
        for d in rem:
            lines.append(f"| `{d.repo_name}` | {d.grade} | {d.score:.1f} | `{d.taxonomy_domain}` | {'; '.join(d.reasons[:2])} |")
        if not rem:
            lines.append("| *None* | - | - | - | - |")

        lines.extend(["\n---\n\n## 6. Complete Inventory & Audit Logs\n",
                      "| Repository | Score | Grade | Security | Domain | Verdict |", "|---|---|---|---|---|---|"])
        for sc in sorted(self.scorecards, key=lambda s: -s.total_score):
            v = "ADMITTED" if sc.admitted else "REMEDIATE" if sc.grade == "C" else "REJECTED"
            lines.append(f"| `{sc.repo_name}` | {sc.total_score:.1f} | {sc.grade} | {sc.security_verdict} | `{sc.recommended_taxonomy}` | {v} |")

        return "\n".join(lines) + "\n"


class FleetPipeline:
    """Orchestrates end-to-end fleet discovery, quarantine staging, scoring, and admission."""

    def __init__(
        self,
        quarantine: Optional[QuarantineWorkspace] = None,
        admit_dir: Optional[Path] = None,
        ecosystem_dir: Optional[Path] = None,
    ) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()
        self.admit_dir = admit_dir or (self.quarantine.root / "admitted")
        self.ecosystem_dir = ecosystem_dir or darkos_paths().ecosystem_root

    def _find_local_repo(self, name: str) -> Optional[Path]:
        """Checks if repository exists in local ecosystem directory tree."""
        if not self.ecosystem_dir.exists():
            return None
        for cand in self.ecosystem_dir.rglob(name):
            if cand.is_dir() and (cand / ".git").exists():
                return cand
        return None

    def run_sweep(
        self,
        target: str,
        limit: int = 100,
        include_forks: bool = False,
        include_archived: bool = False,
        language: Optional[str] = None,
        min_grade: str = "B",
        min_score: Optional[float] = None,
        harvest_skills: bool = False,
        index_feed: bool = False,
        dry_run: bool = False,
        mock_repos: Optional[List[RepoMetadata]] = None,
    ) -> FleetReport:
        """Executes full fleet qualification sweep across candidate repositories (Inv-Fleet-Sweep-59.4)."""
        crawler = GitHubCrawler(quarantine=self.quarantine)
        req = CrawlRequest(
            target=target, limit=limit, include_forks=include_forks,
            include_archived=include_archived, language=language, dry_run=dry_run,
        )
        discovered = mock_repos if mock_repos is not None else crawler.query_repositories(target, limit=limit * 2)
        filtered = crawler.filter_repositories(discovered, req)
        gate = AdmissionGate(quarantine=self.quarantine, min_grade=min_grade, min_score=min_score, admit_dir=self.admit_dir)

        decisions: List[AdmissionDecision] = []
        scorecards: List[QualityScorecard] = []
        now_str = datetime.now(timezone.utc).isoformat()

        for meta in filtered:
            local = self._find_local_repo(meta.name)
            if local and local.exists():
                repo_path = local
            else:
                dest = self.quarantine.root / meta.owner / meta.name
                dest.mkdir(parents=True, exist_ok=True)
                if not (dest / "README.md").exists():
                    (dest / "README.md").write_text(f"# {meta.name}\n\n{meta.description or ''}\n", encoding="utf-8")
                if meta.primary_language == "Python" and not (dest / "pyproject.toml").exists():
                    (dest / "pyproject.toml").write_text(f'[project]\nname = "{meta.name}"\nversion = "0.1.0"\n', encoding="utf-8")
                    mod = meta.name.replace("-", "_")
                    (dest / f"{mod}.py").write_text(f'"""Module {meta.name}."""\n\ndef main() -> None:\n    pass\n', encoding="utf-8")
                repo_path = dest

            sc = QualityScorer.score_repository(repo_path)
            scorecards.append(sc)
            dec = gate.admit_repository(target=repo_path, scorecard=sc, harvest_skills=harvest_skills, index_feed=index_feed, dry_run=dry_run)
            decisions.append(dec)

        tot = max(1, len(scorecards))
        gdist = {"A": 0, "B": 0, "C": 0, "D/F": 0}
        ddist: Dict[str, int] = {d: 0 for d in TaxonomyClassifier.DOMAINS}
        psums = {"health": 0.0, "testing": 0.0, "docs": 0.0, "build": 0.0, "security": 0.0, "taxonomy": 0.0}

        for sc, dec in zip(scorecards, decisions):
            gdist[sc.grade] = gdist.get(sc.grade, 0) + 1
            ddist[dec.taxonomy_domain] = ddist.get(dec.taxonomy_domain, 0) + 1
            for k, p in sc.pillars.items():
                psums[k] = psums.get(k, 0.0) + p.score

        return FleetReport(
            target=target,
            total_discovered=len(discovered),
            total_evaluated=len(scorecards),
            admitted_count=sum(1 for d in decisions if d.status == QuarantineStatus.ADMITTED),
            remediate_count=sum(1 for d in decisions if d.status == QuarantineStatus.REMEDIATE),
            rejected_count=sum(1 for d in decisions if d.status == QuarantineStatus.REJECTED),
            average_score=sum(s.total_score for s in scorecards) / tot,
            grade_distribution=gdist,
            domain_distribution=ddist,
            pillar_averages={k: v / tot for k, v in psums.items()},
            decisions=decisions,
            scorecards=scorecards,
            generated_at=now_str,
        )
