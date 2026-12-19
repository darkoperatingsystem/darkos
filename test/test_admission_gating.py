"""Unit and integration tests for admission gating and taxonomy classification (Phase 59.3)."""

from __future__ import annotations

import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.ingest import (
    AdmissionDecision,
    AdmissionGate,
    QualityScorecard,
    QuarantineEntry,
    QuarantineStatus,
    QuarantineWorkspace,
    RepoMetadata,
    TaxonomyClassification,
    TaxonomyClassifier,
)


def _create_repo(root: Path, name: str, files: dict[str, str]) -> Path:
    repo = root / name
    repo.mkdir(parents=True, exist_ok=True)
    for path_str, content in files.items():
        file_path = repo / path_str
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content, encoding="utf-8")
    return repo


def test_taxonomy_classifier_domains(tmp_path: Path):
    """Asserts deterministic mapping into 9 factory taxonomy domains (Inv-Taxonomy-59.3)."""
    ai_repo = _create_repo(tmp_path, "ai_swarm", {
        "README.md": "# Autonomous AI Agent Swarm\nOrchestrating LLM multi-agent reasoning.",
        "agent.py": "import openai\nclass SwarmAgent:\n    pass\n",
    })
    c1 = TaxonomyClassifier.classify(ai_repo)
    assert c1.primary_domain == "autonomous-ai"
    assert c1.primary_domain in TaxonomyClassifier.DOMAINS

    onto_repo = _create_repo(tmp_path, "onto_bfo", {
        "README.md": "# BFO Ontology & RDF Triple Engine\nCCO knowledge graph ontology.",
        "onto.py": "import rdflib\ng = rdflib.Graph()\n",
    })
    c2 = TaxonomyClassifier.classify(onto_repo)
    assert c2.primary_domain == "ontologies-semantics"

    sec_repo = _create_repo(tmp_path, "crypto_guard", {
        "README.md": "# Cybersecurity Auth & CVE Audit\nCryptographic verification engine.",
        "crypto.py": "import cryptography\nclass AuthVerifier:\n    pass\n",
    })
    c3 = TaxonomyClassifier.classify(sec_repo)
    assert c3.primary_domain == "cybersecurity"


def test_admission_gate_admit_grade_a(tmp_path: Path):
    """Asserts Grade A repository is admitted and staged into domain partition."""
    q_dir, admit_dir = tmp_path / "quarantine", tmp_path / "admitted"
    ws = QuarantineWorkspace(root_dir=q_dir)
    repo = _create_repo(q_dir, "bsommers/top_agent", {
        "README.md": "# Agent Swarm\nProduction grade autonomous agent.",
        "app.py": "def run() -> None:\n    print('Agent running')\n",
        "test/test_app.py": "def test_run():\n    assert True\n",
        "pyproject.toml": "[project]\nname = 'top-agent'\nversion = '1.0.0'\n",
        "uv.lock": "lockfile content\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="top_agent", clone_url=""), repo)

    gate = AdmissionGate(quarantine=ws, min_grade="B", admit_dir=admit_dir)
    dec = gate.admit_repository(repo)

    assert dec.status == QuarantineStatus.ADMITTED
    assert dec.grade in {"A", "B"}
    assert dec.taxonomy_domain == "autonomous-ai"
    assert dec.admitted_path and dec.admitted_path.exists()
    assert (admit_dir / "autonomous-ai" / "top_agent").exists()


def test_admission_gate_remediate_grade_c(tmp_path: Path):
    """Asserts Grade C codebase (50-69 pts) is held in quarantine for remediation."""
    q_dir = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_dir)
    repo = _create_repo(q_dir, "bsommers/c_repo", {
        "README.md": "# Simple Utility\nDocumentation only.",
        "tool.py": "def compute():\n    return 42\n",
        "pyproject.toml": "[project]\nname = 'simple'\nversion = '0.1.0'\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="c_repo", clone_url=""), repo)

    gate = AdmissionGate(quarantine=ws, min_grade="B")
    dec = gate.admit_repository(repo)

    assert dec.status == QuarantineStatus.REMEDIATE
    assert 50.0 <= dec.score < 70.0
    assert dec.admitted_path is None


def test_admission_gate_security_breach_rejection(tmp_path: Path):
    """Asserts fatal secret leak triggers immediate REJECTED verdict (Inv-Gate-59.3)."""
    q_dir = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_dir)
    repo = _create_repo(q_dir, "bsommers/breach_repo", {
        "README.md": "# Well Documented App\nGood docs.",
        "app.py": "def run():\n    pass\n",
        "test/test_app.py": "def test_run():\n    assert True\n",
        "config.py": 'AWS_SECRET = "AKIAIOSFODNN7EXAMPLE"\n',
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="breach_repo", clone_url=""), repo)

    gate = AdmissionGate(quarantine=ws, min_grade="B")
    dec = gate.admit_repository(repo)

    assert dec.status == QuarantineStatus.REJECTED
    assert dec.grade == "D/F"
    assert any("breach" in r.lower() for r in dec.reasons)


def test_selective_skill_harvesting_fence(tmp_path: Path):
    """Asserts skills are harvested from admitted repos but fenced from rejected repos."""
    q_dir = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_dir)

    admitted_repo = _create_repo(q_dir, "bsommers/prime_skills", {
        "README.md": "# Prime Tools\nAwesome agent tooling.",
        "tool.py": "def run():\n    pass\n",
        "test/test_tool.py": "def test_tool():\n    assert True\n",
        "pytest.ini": "[pytest]\n",
        "pyproject.toml": "[project]\nname = 'prime'\nversion = '1.0.0'\n",
        "uv.lock": "lock content\n",
        "skills/super/SKILL.md": "---\nname: super\ndescription: Super skill\n---\n# Super\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="prime_skills", clone_url=""), admitted_repo)

    rejected_repo = _create_repo(q_dir, "bsommers/bad_skills", {
        "config.py": 'AWS_KEY = "AKIAIOSFODNN7EXAMPLE"\n',
        "skills/bad/SKILL.md": "---\nname: bad\ndescription: Bad skill\n---\n# Bad\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="bad_skills", clone_url=""), rejected_repo)

    gate = AdmissionGate(quarantine=ws, min_grade="B")
    dec_admitted = gate.admit_repository(admitted_repo, harvest_skills=True)
    assert dec_admitted.status == QuarantineStatus.ADMITTED
    assert dec_admitted.harvested_skills_count >= 1

    dec_rejected = gate.admit_repository(rejected_repo, harvest_skills=True)
    assert dec_rejected.status == QuarantineStatus.REJECTED
    assert dec_rejected.harvested_skills_count == 0


def test_admission_gate_admit_all_and_feed(tmp_path: Path):
    """Asserts admit_all processes entries and indexes feed when requested."""
    q_dir = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_dir)
    repo = _create_repo(q_dir, "bsommers/feed_cand", {
        "README.md": "# Feed Candidate\nValid agent docs.",
        "app.py": "def main():\n    pass\n",
        "test/test_app.py": "def test_main():\n    assert True\n",
        "pytest.ini": "[pytest]\n",
        "pyproject.toml": "[project]\nname = 'feed-cand'\nversion = '1.0.0'\n",
        "uv.lock": "lock\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="feed_cand", clone_url=""), repo)
    gate = AdmissionGate(quarantine=ws, min_grade="B")
    decisions = gate.admit_all(index_feed=True)
    assert len(decisions) == 1
    assert decisions[0].status == QuarantineStatus.ADMITTED
    assert decisions[0].indexed_feed is True


def test_admission_gate_edge_cases(tmp_path: Path):
    """Asserts non-existent targets, strict Grade A threshold, and dry-run safety."""
    q_dir, admit_dir = tmp_path / "quarantine", tmp_path / "admit_test"
    ws = QuarantineWorkspace(root_dir=q_dir)
    gate_b = AdmissionGate(quarantine=ws, min_grade="B", admit_dir=admit_dir)

    # 1. Non-existent path returns REJECTED
    dec_none = gate_b.admit_repository(tmp_path / "non_existent")
    assert dec_none.status == QuarantineStatus.REJECTED
    assert any("does not exist" in r for r in dec_none.reasons)

    # 2. Grade B repo rejected when min_grade is strictly A
    repo_b = _create_repo(q_dir, "bsommers/repo_b", {
        "README.md": "# Repo B\nAgent docs.",
        "app.py": "def run():\n    pass\n",
        "test/test_app.py": "def test_app():\n    assert True\n",
        "pytest.ini": "[pytest]\n",
        "pyproject.toml": "[project]\nname = 'b'\nversion = '1.0.0'\n",
        "uv.lock": "lock\n",
    })
    gate_a = AdmissionGate(quarantine=ws, min_grade="A")
    dec_a = gate_a.admit_repository(repo_b)
    assert dec_a.status == QuarantineStatus.REMEDIATE
    assert dec_a.grade == "B"

    # 3. Dry-run does not write to admit_dir
    gate_dry = AdmissionGate(quarantine=ws, min_grade="B", admit_dir=admit_dir)
    dec_dry = gate_dry.admit_repository(repo_b, dry_run=True)
    assert dec_dry.status == QuarantineStatus.ADMITTED
    assert not admit_dir.exists()


def test_cli_ingest_admit_dispatch(tmp_path: Path, capsys: pytest.CaptureFixture):
    """Asserts CLI subcommand darkos ingest admit executes properly."""
    q_dir = tmp_path / "quarantine"
    ws = QuarantineWorkspace(root_dir=q_dir)
    repo = _create_repo(q_dir, "bsommers/cli_candidate", {
        "README.md": "# CLI Candidate\nValid agent docs.",
        "app.py": "def main():\n    pass\n",
        "test/test_app.py": "def test_main():\n    assert True\n",
        "pytest.ini": "[pytest]\n",
        "pyproject.toml": "[project]\nname = 'cli-cand'\nversion = '1.0.0'\n",
        "uv.lock": "lock\n",
    })
    ws.record_entry(RepoMetadata(owner="bsommers", name="cli_candidate", clone_url=""), repo)

    exit_code = main(["ingest", "admit", str(repo), "--quarantine-dir", str(q_dir), "--dry-run", "--json"])
    assert exit_code == 0
    data = json.loads(capsys.readouterr().out)
    assert data[0]["status"] == "ADMITTED"

    exit_code2 = main(["ingest", "admit", "--quarantine-dir", str(q_dir)])
    assert exit_code2 == 0
    assert "Admission Gate Decisions" in capsys.readouterr().out
