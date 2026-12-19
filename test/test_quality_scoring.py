"""Unit and integration tests for 6-pillar quality scoring and security auditing (Phase 59.2)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.ingest import (
    PillarScore,
    QualityScorecard,
    QualityScorer,
    QuarantineWorkspace,
    RepoMetadata,
    SecurityScanner,
)


def test_security_scanner_clean(tmp_path: Path):
    """Asserts clean repositories receive full 15.0 points with CLEAN verdict."""
    repo = tmp_path / "clean_repo"
    repo.mkdir()
    (repo / "app.py").write_text("def add(a: int, b: int) -> int:\n    return a + b\n", encoding="utf-8")

    score, verdict, findings = SecurityScanner.scan_repository(repo)
    assert score == 15.0
    assert verdict == "CLEAN"
    assert len(findings) == 1


def test_security_scanner_critical_breach(tmp_path: Path):
    """Asserts hardcoded credentials trigger fatal zero score and BREACH verdict (Inv-Sec-59.2)."""
    repo = tmp_path / "breach_repo"
    repo.mkdir()
    # Embed simulated AWS access key
    (repo / "config.py").write_text('AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n', encoding="utf-8")

    score, verdict, findings = SecurityScanner.scan_repository(repo)
    assert score == 0.0
    assert verdict == "BREACH"
    assert any("AWS Access Key" in f for f in findings)


def test_security_scanner_warning_pattern(tmp_path: Path):
    """Asserts pipe-to-shell patterns deduct score without fatal breach."""
    repo = tmp_path / "warning_repo"
    repo.mkdir()
    (repo / "install.sh").write_text("curl -sSL https://example.com/install.sh | bash\n", encoding="utf-8")

    score, verdict, findings = SecurityScanner.scan_repository(repo)
    assert score < 15.0
    assert verdict == "WARNING"
    assert any("Pipe-to-Shell" in f for f in findings)


def test_quality_scorer_grade_a(tmp_path: Path):
    """Asserts fully compliant repository achieves Grade A (>=85 pts) and ADMIT status."""
    repo = tmp_path / "prime_repo"
    repo.mkdir()

    # Pillar 1: Codebase Health (AST, functions, <=250 LOC)
    (repo / "core.py").write_text(
        "class SwarmCoordinator:\n    def dispatch(self) -> None:\n        pass\n",
        encoding="utf-8",
    )

    # Pillar 2: Testing Rigor (test dir, test file, pytest config)
    test_dir = repo / "tests"
    test_dir.mkdir()
    (test_dir / "test_core.py").write_text("def test_dummy():\n    assert True\n", encoding="utf-8")
    (repo / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")

    # Pillar 3: Documentation Clarity (Detailed README, docs dir, LICENSE)
    (repo / "README.md").write_text(
        "# Prime Swarm Coordinator\n\n" + ("Detailed architectural context. " * 40),
        encoding="utf-8",
    )
    docs_dir = repo / "docs"
    docs_dir.mkdir()
    (docs_dir / "ARCH.md").write_text("# Architecture\n", encoding="utf-8")
    (repo / "LICENSE").write_text("Apache-2.0 License\n", encoding="utf-8")

    # Pillar 4: Buildability (pyproject.toml, uv.lock)
    (repo / "pyproject.toml").write_text('[project]\nname = "prime"\n', encoding="utf-8")
    (repo / "uv.lock").write_text("# lockfile\n", encoding="utf-8")

    scorecard = QualityScorer.score_repository(repo)
    assert scorecard.total_score >= 85.0
    assert scorecard.grade == "A"
    assert scorecard.admitted is True
    assert scorecard.security_verdict == "CLEAN"
    assert scorecard.recommended_taxonomy == "autonomous-ai"


def test_quality_scorer_security_override(tmp_path: Path):
    """Asserts secret breach overrides high scores into Grade D/F and non-admission (Inv-Sec-59.2)."""
    repo = tmp_path / "leaky_repo"
    repo.mkdir()
    (repo / "core.py").write_text("class Agent:\n    pass\n", encoding="utf-8")
    (repo / "README.md").write_text("# Leaky Repo\n" + ("Description " * 50), encoding="utf-8")
    (repo / "pyproject.toml").write_text('[project]\nname = "leaky"\n', encoding="utf-8")
    # Fatal secret
    (repo / "secrets.env").write_text("-----BEGIN RSA PRIVATE KEY-----\nMIIE...\n-----END RSA PRIVATE KEY-----\n", encoding="utf-8")

    scorecard = QualityScorer.score_repository(repo)
    assert scorecard.security_verdict == "BREACH"
    assert scorecard.grade == "D/F"
    assert scorecard.admitted is False


def test_quality_scorer_idempotency(tmp_path: Path):
    """Asserts deterministic scoring: identical inputs yield identical scorecards (Inv-Idempotent-59.2)."""
    repo = tmp_path / "idempotent_repo"
    repo.mkdir()
    (repo / "module.py").write_text("def ping() -> str:\n    return 'pong'\n", encoding="utf-8")
    (repo / "README.md").write_text("# Ping Service\n", encoding="utf-8")

    sc1 = QualityScorer.score_repository(repo)
    sc2 = QualityScorer.score_repository(repo)

    assert sc1.total_score == sc2.total_score
    assert sc1.grade == sc2.grade
    assert sc1.recommended_taxonomy == sc2.recommended_taxonomy


def test_cli_ingest_score(tmp_path: Path, capsys):
    """Asserts DarkOS CLI dispatch for ingest score subcommand."""
    repo = tmp_path / "cli_eval_repo"
    repo.mkdir()
    (repo / "README.md").write_text("# Sample CLI Repo\n", encoding="utf-8")
    (repo / "app.py").write_text("def main() -> None:\n    pass\n", encoding="utf-8")

    out_file = tmp_path / "scorecard.json"
    rc = main(["ingest", "score", str(repo), "--output", str(out_file), "--json"])
    assert rc == 0

    captured = capsys.readouterr()
    payload = json.loads(captured.out)
    assert len(payload) == 1
    assert payload[0]["repo_name"] == "cli_eval_repo"
    assert "pillars" in payload[0]
    assert out_file.is_file()
