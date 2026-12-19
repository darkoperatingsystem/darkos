"""9-Domain Architectural Taxonomy Classifier for external repositories (Standard 50)."""

from __future__ import annotations

import ast
from dataclasses import asdict, dataclass, field
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Set, Tuple


@dataclass
class TaxonomyClassification:
    """Classification record mapping a codebase to the factory 9-domain taxonomy."""

    primary_domain: str
    confidence: float
    secondary_domains: List[str] = field(default_factory=list)
    indicators: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes classification to dictionary."""
        return {
            "primary_domain": self.primary_domain,
            "confidence": round(self.confidence, 3),
            "secondary_domains": self.secondary_domains,
            "indicators": self.indicators,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TaxonomyClassification:
        """Instantiates classification from dictionary."""
        return cls(
            primary_domain=data["primary_domain"],
            confidence=data.get("confidence", 0.0),
            secondary_domains=data.get("secondary_domains", []),
            indicators=data.get("indicators", []),
        )


class TaxonomyClassifier:
    """Classifies repositories into the 9 canonical Dark Software Factory architectural domains."""

    DOMAINS: Set[str] = {
        "autonomous-ai",
        "software-engineering",
        "ontologies-semantics",
        "systems-programming",
        "cybersecurity",
        "data-science",
        "infrastructure-devops",
        "hardware-iot",
        "media-rendering",
    }

    KEYWORD_PATTERNS: Dict[str, List[str]] = {
        "autonomous-ai": [r"\bagent\b", r"\bswarm\b", r"\bllm\b", r"\bprompt\b", r"\breasoning\b", r"\blangchain\b"],
        "software-engineering": [r"\bcompiler\b", r"\bparser\b", r"\bast\b", r"\blinter\b", r"\bcodegen\b", r"\brefactor\b"],
        "ontologies-semantics": [r"\bontology\b", r"\bbfo\b", r"\bcco\b", r"\brdf\b", r"\bsparql\b", r"\bowl\b", r"\btriple\b"],
        "systems-programming": [r"\bkernel\b", r"\bmemory\b", r"\bsyscall\b", r"\bruntime\b", r"\bsandbox\b", r"\bio_uring\b"],
        "cybersecurity": [r"\bsecurity\b", r"\bauth\b", r"\bcrypto\b", r"\bcipher\b", r"\bvulnerability\b", r"\bcve\b"],
        "data-science": [r"\bdataframe\b", r"\bdataset\b", r"\banalytics\b", r"\betl\b", r"\bmetrics\b", r"\btensor\b"],
        "infrastructure-devops": [r"\bdocker\b", r"\bk8s\b", r"\bkubernetes\b", r"\bterraform\b", r"\bdeploy\b", r"\bci/cd\b"],
        "hardware-iot": [r"\biot\b", r"\bmqtt\b", r"\bsensor\b", r"\btelemetry\b", r"\bgpio\b", r"\bembedded\b"],
        "media-rendering": [r"\baudio\b", r"\bvideo\b", r"\bgraphics\b", r"\brender\b", r"\bopengl\b", r"\bcanvas\b"],
    }

    AST_IMPORT_RULES: Dict[str, str] = {
        "rdflib": "ontologies-semantics",
        "owlready2": "ontologies-semantics",
        "torch": "data-science",
        "pandas": "data-science",
        "numpy": "data-science",
        "scipy": "data-science",
        "docker": "infrastructure-devops",
        "kubernetes": "infrastructure-devops",
        "cryptography": "cybersecurity",
        "paramiko": "cybersecurity",
        "ctypes": "systems-programming",
        "mmap": "systems-programming",
        "ast": "software-engineering",
        "dis": "software-engineering",
        "paho": "hardware-iot",
        "pygame": "media-rendering",
        "cv2": "media-rendering",
        "PIL": "media-rendering",
        "openai": "autonomous-ai",
        "anthropic": "autonomous-ai",
    }

    @classmethod
    def classify(cls, repo_path: Path) -> TaxonomyClassification:
        """Deterministically classifies repository into 9 canonical domains (Inv-Taxonomy-59.3)."""
        scores: Dict[str, float] = {d: 0.0 for d in cls.DOMAINS}
        indicators: List[str] = []

        # 1. Textual pattern matching across repo name, README, and manifests
        sample_text = f"{repo_path.name}\n"
        manifest_files = ["README.md", "pyproject.toml", "Cargo.toml", "package.json"]
        for mf in manifest_files:
            target = repo_path / mf
            if target.is_file():
                try:
                    sample_text += target.read_text(encoding="utf-8", errors="ignore")[:3000] + "\n"
                except OSError:
                    continue

        for domain, patterns in cls.KEYWORD_PATTERNS.items():
            for pat in patterns:
                matches = len(re.findall(pat, sample_text, re.IGNORECASE))
                if matches > 0:
                    scores[domain] += matches * 1.5

        # 2. Lazy AST inspection for Python source files ignoring vendor dirs
        py_files: List[Path] = []
        for candidate in repo_path.rglob("*.py"):
            if any(p in candidate.parts for p in {".git", "node_modules", ".venv", "venv", "__pycache__"}):
                continue
            py_files.append(candidate)
            if len(py_files) >= 15:
                break

        for py_f in py_files:
            try:
                content = py_f.read_text(encoding="utf-8", errors="ignore")
                tree = ast.parse(content, filename=str(py_f))
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for alias in node.names:
                            root_pkg = alias.name.split(".")[0]
                            if root_pkg in cls.AST_IMPORT_RULES:
                                d = cls.AST_IMPORT_RULES[root_pkg]
                                scores[d] += 4.0
                                indicators.append(f"Import '{root_pkg}' maps to {d}")
                    elif isinstance(node, ast.ImportFrom):
                        if node.module:
                            root_pkg = node.module.split(".")[0]
                            if root_pkg in cls.AST_IMPORT_RULES:
                                d = cls.AST_IMPORT_RULES[root_pkg]
                                scores[d] += 4.0
                                indicators.append(f"ImportFrom '{root_pkg}' maps to {d}")
            except (SyntaxError, OSError, RecursionError, ValueError):
                continue

        # 3. Determine primary and secondary domains with deterministic tie-breaking
        sorted_domains = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        best_domain, best_score = sorted_domains[0]
        total_score = sum(scores.values())

        if best_score > 0:
            confidence = min(0.99, max(0.40, best_score / (total_score or 1.0)))
            secondary = [d for d, s in sorted_domains[1:4] if s >= 2.0]
            indicators.insert(0, f"Primary match '{best_domain}' with score {best_score:.1f}")
        else:
            best_domain = "software-engineering"
            confidence = 0.35
            secondary = []
            indicators.append("No domain markers matched; defaulted to 'software-engineering'")

        return TaxonomyClassification(
            primary_domain=best_domain,
            confidence=confidence,
            secondary_domains=secondary,
            indicators=indicators[:5],
        )
