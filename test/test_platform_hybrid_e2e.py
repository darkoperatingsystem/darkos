"""Unified end-to-end integration test suite for Milestone 58 Option C Hybrid Platform.

Validates the complete in-process pipeline: darkos.feed -> darkos.seed -> darkos.skills,
along with PEP 562 backward-compatibility shims and CLI orchestrator subcommands.
"""

from __future__ import annotations

import json
from pathlib import Path
import warnings
import pytest

from darkos import __version__
from darkos.cli import main
from darkos.feed import SensoryGraphEngine
from darkos.feed.shim import register_feed_brain_shim
from darkos.seed import AnchorParser, CollectiveSyncEngine, InjectionAction
from darkos.seed.shim import register_seed_brain_shim
from darkos.skills import SkillCatalog, SkillHarvester


SAMPLE_APP_CODE = '''"""Sample microservice for hybrid platform qualification."""

from dataclasses import dataclass
from typing import List, Optional

@dataclass
class TransactionRecord:
    """Represents a financial transaction entity."""
    tx_id: str
    amount: float
    currency: str = "USD"

class LedgerService:
    """Processes and records ledger transactions."""

    def __init__(self, service_name: str) -> None:
        self.service_name = service_name

    def record_entry(self, tx: TransactionRecord) -> bool:
        """Records a transaction into ledger."""
        return tx.amount > 0.0

def calculate_checksum(tx_list: List[TransactionRecord]) -> float:
    """Calculates cumulative checksum across transaction list."""
    return sum(t.amount for t in tx_list)
'''

SAMPLE_SKILL_MD = """---
name: hybrid-ops
description: Autonomous operations skill for hybrid dark factory nodes
category: operations
---
# Hybrid Operations Skill

Deterministic protocol for coordinating in-process feed, seed, and skills engines.
"""


def test_e2e_hybrid_platform_workflow(tmp_path: Path):
    """Executes full in-process lifecycle: sensory extraction, anchor injection, skill harvesting."""
    repo = tmp_path / "acme_ledger"
    repo.mkdir()
    src_dir = repo / "src" / "ledger"
    src_dir.mkdir(parents=True)
    (src_dir / "service.py").write_text(SAMPLE_APP_CODE, encoding="utf-8")
    (repo / "pyproject.toml").write_text('[project]\nname = "acme_ledger"\nversion = "0.1.0"\n', encoding="utf-8")

    plan_dir = repo / ".planning"
    plan_dir.mkdir()
    (plan_dir / "PROJECT.md").write_text("# Acme Ledger Project\n", encoding="utf-8")

    skill_dir = repo / "skills" / "hybrid-ops"
    skill_dir.mkdir(parents=True)
    (skill_dir / "SKILL.md").write_text(SAMPLE_SKILL_MD, encoding="utf-8")

    # Stage 1: Sensory Feed Extraction (darkos.feed)
    dossier_dir = tmp_path / "dossiers"
    db_file = tmp_path / "sensory_graph.db"
    feed_engine = SensoryGraphEngine()
    digest = feed_engine.index_repository(repo, output_dir=dossier_dir, db_path=db_file)

    assert digest.repo_name == "acme_ledger"
    assert digest.primary_language == "Python"
    export_names = {s.name for s in digest.exported_symbols}
    assert "TransactionRecord" in export_names
    assert "LedgerService" in export_names
    assert (dossier_dir / "acme_ledger.md").is_file()
    assert (dossier_dir / "acme_ledger.json").is_file()
    assert db_file.is_file()

    # Stage 2: Motor Seed Injection (darkos.seed)
    seed_engine = CollectiveSyncEngine()
    inject_res = seed_engine.inject_repository(repo, block_id="e2e-synergy")
    assert len(inject_res) >= 1
    assert all(r.success for r in inject_res)

    eco_file = plan_dir / "codebase" / "ECOSYSTEM.md"
    assert eco_file.is_file()
    eco_content = eco_file.read_text(encoding="utf-8")
    assert "### 🌐 Ecosystem Capability & Poset Role: `acme_ledger`" in eco_content

    # Idempotent second pass verification: f(f(x)) = f(x)
    idempotent_res = seed_engine.inject_repository(repo, block_id="e2e-synergy")
    assert all(r.action == InjectionAction.UNCHANGED for r in idempotent_res)

    # Markdown anchor balance and code-fence immunity check
    is_valid, count, unbal, errs = AnchorParser.verify_anchors(eco_content)
    assert is_valid is True
    assert count >= 1
    assert len(unbal) == 0

    # Stage 3: Skill Harvesting & Catalog (darkos.skills)
    central_vault = tmp_path / "central_skills" / "skills"
    harvest_rc = SkillHarvester.harvest(target_dir=central_vault, scan_roots=[repo / "skills"])
    assert harvest_rc == 0
    assert (central_vault / "hybrid-ops" / "SKILL.md").is_file()
    assert (central_vault / "INDEX.md").is_file()

    catalog = SkillCatalog(search_paths=[central_vault])
    skills_list = catalog.list()
    assert any(s.name == "hybrid-ops" for s in skills_list)
    rec = catalog.get("hybrid-ops")
    assert rec is not None
    assert rec.is_valid is True
    assert rec.category == "operations"


def test_e2e_backward_compat_shims():
    """Asserts PEP 562 backward-compatibility shims redirect legacy imports with warnings."""
    register_feed_brain_shim()
    register_seed_brain_shim()

    import feed_brain_gh
    import feed_brain_gh.extractor
    import seed_brain_gh
    import seed_brain_gh.injector

    assert hasattr(feed_brain_gh, "RepoExtractor")
    assert hasattr(feed_brain_gh.extractor, "CodebaseExtractor")
    assert hasattr(seed_brain_gh, "AnchorInjector")
    assert hasattr(seed_brain_gh.injector, "DocumentInjector")

    import darkos.feed.shim as feed_shim
    import darkos.seed.shim as seed_shim

    with pytest.deprecated_call():
        _ = feed_shim.RepoExtractor

    with pytest.deprecated_call():
        _ = seed_shim.AnchorInjector


def test_e2e_cli_orchestrator(tmp_path: Path, capsys):
    """Asserts DarkOS CLI dispatches feed, seed, and skill commands in-process."""
    test_repo = tmp_path / "cli_test_node"
    test_repo.mkdir()
    (test_repo / "pyproject.toml").write_text('[project]\nname = "cli_test_node"\n', encoding="utf-8")
    (test_repo / "app.py").write_text("def ping() -> str:\n    return 'pong'\n", encoding="utf-8")
    (test_repo / ".planning").mkdir()

    # CLI --version
    with pytest.raises(SystemExit) as exc_info:
        main(["--version"])
    assert exc_info.value.code == 0
    ver_out = capsys.readouterr().out
    assert "2.2.0" in ver_out or __version__ in ver_out

    # CLI feed
    rc_feed = main(["feed", str(test_repo), "--json"])
    assert rc_feed == 0
    feed_out = json.loads(capsys.readouterr().out)
    assert feed_out["repo_name"] == "cli_test_node"

    # CLI seed
    rc_seed = main(["seed", str(test_repo), "--json"])
    assert rc_seed == 0
    seed_out = json.loads(capsys.readouterr().out)
    assert len(seed_out) >= 1

    # CLI seed --verify
    rc_verify = main(["seed", str(test_repo), "--verify"])
    assert rc_verify == 0
    assert "All markdown block anchors balanced" in capsys.readouterr().out

    # CLI skill list
    rc_skill = main(["skill", "list", "--json"])
    assert rc_skill == 0
    skill_out = json.loads(capsys.readouterr().out)
    assert isinstance(skill_out, list)
