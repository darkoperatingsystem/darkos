"""6-Pillar Quality Scoring Engine for quarantined external repositories (Standard 50)."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
import os
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple

from .models import PillarScore, QualityScorecard
from .security_scanner import SecurityScanner


class QualityScorer:
    """Evaluates quarantined repositories across 6 weighted dimensions totaling 100 points."""

    TAXONOMY_PATTERNS = {
        "autonomous-ai": [r"\bswarm\b", r"\bagent\b", r"\borchestrat", r"\bllm\b", r"\bprompt\b"],
        "software-engineering": [r"\bast\b", r"\bcompiler\b", r"\bparser\b", r"\blinter\b", r"\bcodegen\b"],
        "ontologies-semantics": [r"\bontology\b", r"\bbfo\b", r"\bcco\b", r"\brdf\b", r"\bsparql\b", r"\bowl\b"],
        "systems-programming": [r"\bruntime\b", r"\bsandbox\b", r"\bkernel\b", r"\bmemory\b", r"\bdriver\b"],
        "cybersecurity": [r"\bsecurity\b", r"\baudit\b", r"\bcve\b", r"\bauth\b", r"\bcrypto\b", r"\bcipher\b"],
        "data-science": [r"\bdataframe\b", r"\betl\b", r"\bpipeline\b", r"\banalytics\b", r"\bmetrics\b"],
        "infrastructure-devops": [r"\bk8s\b", r"\bdocker\b", r"\bdeploy\b", r"\bcloud\b", r"\bterraform\b"],
        "hardware-iot": [r"\biot\b", r"\bsensor\b", r"\bmqtt\b", r"\btelemetry\b", r"\bdevice\b"],
        "media-rendering": [r"\bgraphics\b", r"\baudio\b", r"\bvideo\b", r"\brender\b", r"\bopengl\b"],
    }

    @classmethod
    def evaluate_codebase_health(cls, repo_path: Path) -> PillarScore:
        """Pillar 1: Codebase Health & AST Integrity (Max 20.0 pts)."""
        score = 0.0
        findings = []
        py_files = list(repo_path.glob("**/*.py"))
        total_files = len(py_files)

        if total_files == 0:
            # Check for non-python code files
            code_files = [f for f in repo_path.glob("**/*") if f.suffix in {".rs", ".js", ".ts", ".go", ".c", ".cpp"}]
            if code_files:
                score += 15.0
                findings.append(f"Discovered {len(code_files)} non-Python source files.")
            else:
                findings.append("No recognized programming language files found.")
            return PillarScore(name="Codebase Health & AST", score=score, max_score=20.0, findings=findings)

        syntax_ok = 0
        loc_compliant = 0
        symbols_found = 0

        for f in py_files:
            try:
                content = f.read_text(encoding="utf-8", errors="ignore")
                lines = content.splitlines()
                if len(lines) <= 250:
                    loc_compliant += 1
                tree = ast.parse(content, filename=str(f))
                syntax_ok += 1
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                        symbols_found += 1
            except SyntaxError as e:
                findings.append(f"Syntax error in {f.name}: {e.msg} (line {e.lineno})")

        # Syntax integrity (up to 10 pts)
        syntax_ratio = syntax_ok / total_files if total_files else 0
        score += round(syntax_ratio * 10.0, 2)

        # Standard 31 LOC compliance (up to 5 pts)
        loc_ratio = loc_compliant / total_files if total_files else 0
        score += round(loc_ratio * 5.0, 2)

        # Symbol richness (up to 5 pts)
        score += min(5.0, round(symbols_found * 0.5, 2))

        findings.append(f"Parsed {syntax_ok}/{total_files} Python files cleanly ({loc_compliant} <= 250 LOC).")
        return PillarScore(name="Codebase Health & AST", score=min(20.0, score), max_score=20.0, findings=findings)

    @classmethod
    def evaluate_testing_rigor(cls, repo_path: Path) -> PillarScore:
        """Pillar 2: Testing & Verification Rigor (Max 20.0 pts)."""
        score = 0.0
        findings = []

        test_dirs = [d for d in repo_path.iterdir() if d.is_dir() and d.name.lower() in {"test", "tests", "spec", "specs"}]
        if test_dirs:
            score += 8.0
            findings.append(f"Discovered test directory: {test_dirs[0].name}")

        test_configs = {"pytest.ini", "setup.cfg", "tox.ini", "jest.config.js", "vitest.config.ts"}
        found_configs = [f.name for f in repo_path.iterdir() if f.is_file() and f.name in test_configs]
        if found_configs:
            score += 6.0
            findings.append(f"Found test configuration: {', '.join(found_configs)}")

        test_files = list(repo_path.glob("**/test_*.py")) + list(repo_path.glob("**/*_test.py")) + list(repo_path.glob("**/*.spec.*"))
        if test_files:
            score += min(6.0, round(len(test_files) * 2.0, 2))
            findings.append(f"Found {len(test_files)} test suite files.")
        else:
            findings.append("Zero explicit test suite files detected.")

        return PillarScore(name="Testing & Verification Rigor", score=min(20.0, score), max_score=20.0, findings=findings)

    @classmethod
    def evaluate_documentation_clarity(cls, repo_path: Path) -> PillarScore:
        """Pillar 3: Documentation & Intent Clarity (Max 20.0 pts)."""
        score = 0.0
        findings = []

        readme = None
        for candidate in ["README.md", "README.rst", "README"]:
            if (repo_path / candidate).is_file():
                readme = repo_path / candidate
                break

        if readme:
            score += 8.0
            try:
                length = len(readme.read_text(encoding="utf-8", errors="ignore"))
                if length >= 500:
                    score += 5.0
                    findings.append(f"Detailed README ({length} chars).")
                elif length >= 100:
                    score += 2.0
                    findings.append(f"Brief README ({length} chars).")
            except OSError:
                pass
        else:
            findings.append("Missing README file.")

        docs_dir = repo_path / "docs"
        if docs_dir.is_dir() and any(docs_dir.iterdir()):
            score += 4.0
            findings.append("Dedicated docs/ directory present.")

        license_files = [f for f in repo_path.iterdir() if f.is_file() and f.name.upper().startswith(("LICENSE", "COPYING"))]
        if license_files:
            score += 3.0
            findings.append(f"License file present: {license_files[0].name}")

        return PillarScore(name="Documentation Clarity", score=min(20.0, score), max_score=20.0, findings=findings)

    @classmethod
    def evaluate_buildability(cls, repo_path: Path) -> PillarScore:
        """Pillar 4: Buildability & Packaging Integrity (Max 15.0 pts)."""
        score = 0.0
        findings = []

        manifests = {"pyproject.toml", "Cargo.toml", "package.json", "setup.py", "Makefile", "Dockerfile"}
        found_manifests = [f.name for f in repo_path.iterdir() if f.is_file() and f.name in manifests]

        if found_manifests:
            score += 10.0
            findings.append(f"Build manifests present: {', '.join(found_manifests)}")
        else:
            findings.append("No standard packaging or build manifests detected.")

        lockfiles = {"uv.lock", "poetry.lock", "Cargo.lock", "package-lock.json", "Pipfile.lock"}
        found_locks = [f.name for f in repo_path.iterdir() if f.is_file() and f.name in lockfiles]
        if found_locks:
            score += 5.0
            findings.append(f"Pinned lockfile present: {', '.join(found_locks)}")

        return PillarScore(name="Build & Packaging Integrity", score=min(15.0, score), max_score=15.0, findings=findings)

    @classmethod
    def evaluate_security(cls, repo_path: Path) -> Tuple[PillarScore, str]:
        """Pillar 5: Security Hygiene & Secrets Scanning (Max 15.0 pts)."""
        sec_score, verdict, findings = SecurityScanner.scan_repository(repo_path)
        pillar = PillarScore(name="Security Hygiene", score=sec_score, max_score=15.0, findings=findings)
        return pillar, verdict

    @classmethod
    def evaluate_taxonomy_fit(cls, repo_path: Path) -> Tuple[PillarScore, Optional[str]]:
        """Pillar 6: Ecosystem Relevance & 9-Domain Taxonomy Fit (Max 10.0 pts)."""
        scores: Dict[str, int] = {domain: 0 for domain in cls.TAXONOMY_PATTERNS}
        sample_text = f"{repo_path.name}\n"

        candidates = list(repo_path.glob("*.md")) + list(repo_path.glob("*.toml")) + list(repo_path.glob("*.py"))
        for file_path in candidates[:6]:
            try:
                sample_text += file_path.read_text(encoding="utf-8", errors="ignore")[:2000] + "\n"
            except OSError:
                continue

        for domain, patterns in cls.TAXONOMY_PATTERNS.items():
            for pat in patterns:
                scores[domain] += len(re.findall(pat, sample_text, re.IGNORECASE))

        best_domain = max(scores, key=scores.get) if scores else None
        best_count = scores.get(best_domain, 0) if best_domain else 0

        if best_count > 0:
            score = min(10.0, 5.0 + float(best_count * 1.5))
            findings = [f"Recommended taxonomy domain: '{best_domain}' (match score: {best_count})."]
        else:
            best_domain = "general-engineering"
            score = 3.0
            findings = ["No specific domain keywords matched; assigned 'general-engineering' (baseline score: 3.0)."]

        return PillarScore(name="Taxonomy Relevance", score=min(10.0, score), max_score=10.0, findings=findings), best_domain

    @classmethod
    def score_repository(cls, repo_path: Path) -> QualityScorecard:
        """Runs complete 6-pillar evaluation and produces a comprehensive QualityScorecard."""
        p1 = cls.evaluate_codebase_health(repo_path)
        p2 = cls.evaluate_testing_rigor(repo_path)
        p3 = cls.evaluate_documentation_clarity(repo_path)
        p4 = cls.evaluate_buildability(repo_path)
        p5, sec_verdict = cls.evaluate_security(repo_path)
        p6, domain = cls.evaluate_taxonomy_fit(repo_path)

        pillars = {"health": p1, "testing": p2, "docs": p3, "build": p4, "security": p5, "taxonomy": p6}
        total_score = sum(p.score for p in pillars.values())

        if sec_verdict == "BREACH":
            grade = "D/F"
            admitted = False
        elif total_score >= 85.0:
            grade = "A"
            admitted = True
        elif total_score >= 70.0:
            grade = "B"
            admitted = True
        elif total_score >= 50.0:
            grade = "C"
            admitted = False
        else:
            grade = "D/F"
            admitted = False

        now_str = datetime.now(timezone.utc).isoformat()
        return QualityScorecard(
            repo_name=repo_path.name,
            repo_path=repo_path,
            total_score=total_score,
            grade=grade,
            pillars=pillars,
            security_verdict=sec_verdict,
            admitted=admitted,
            recommended_taxonomy=domain,
            scored_at=now_str,
        )
