"""
Unit & Integration Tests for Phase 65.1: Poset Stratum Classification & Ecosystem Discovery Alignment.
Verifies Tier 10-70 classification of sovereign substrates (mad, cvm, bil, clif2OntoLogic,
reading-list, PostOffice, mgtls, flowscope, ontological-firewall) and NodeDiscovery resolution.
"""

import json
from pathlib import Path
import pytest

from darkos.control.fleet import FleetSynchronizer, PosetStratum
from darkos.discovery import EcosystemNodes, NodeDiscovery


def test_ecosystem_substrate_stratum_classifications(tmp_path: Path) -> None:
    """Verifies that all newly codified Standards 10/21/47 substrates classify into normative strata."""
    # Tier 10: Infrastructure & Utility
    for name in ("airflow", "gha-vm-runners", "win-devvm"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.INFRASTRUCTURE

    # Tier 20: Compilers & Formal Logic (Standard 10)
    for name in ("bil", "bilz", "clif2OntoLogic", "OntoLogic"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.COMPILERS_LOGIC

    # Tier 30: Knowledge Graphs & Data Architecture (Standard 21)
    for name in ("reading-list", "reading-db", "feed-brain-gh"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.KNOWLEDGE_GRAPH

    # Tier 40: Governance, Security & FinOps (Standard 05 / 47)
    for name in ("mgtls", "flowscope", "ontological-firewall", "controls-analysis"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.GOVERNANCE_FINOPS

    # Tier 50: Autonomous AI Agent Swarms (Standard 21 / 47)
    for name in ("mad", "PostOffice", "ai-model-learning", "product-owner", "swe-skills-2"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.AGENT_SWARMS

    # Tier 60: Developer Tooling & CLI (Standard 21)
    for name in ("cvm", "bilterm", "portalwm", "floppy-music", "greener-noise"):
        assert FleetSynchronizer.classify_stratum(tmp_path / name) == PosetStratum.DEVELOPER_TOOLING


def test_node_discovery_ecosystem_substrates(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies NodeDiscovery resolves DARKOS_ECOSYSTEM_ROOT substrate nodes."""
    eco = tmp_path / "ecosystem"
    sub_dirs = [
        eco / "autonomous-ai" / "factory_instructions",
        eco / "autonomous-ai" / "seed-brain-gh",
        eco / "software-engineering" / "feed-brain-gh",
        eco / "autonomous-ai" / "central_skills",
        eco / "autonomous-ai" / "mad",
        eco / "autonomous-ai" / "cvm",
        eco / "infrastructure-devops" / "PostOffice",
        eco / "cybersecurity" / "mgtls",
        eco / "ontologies-semantics" / "bil",
        eco / "ontologies-semantics" / "clif2OntoLogic",
        eco / "knowledge-data" / "reading-list",
        eco / "ontologies-semantics" / "ontological-firewall",
    ]
    for d in sub_dirs:
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(eco))
    target = eco / "autonomous-ai" / "factory_instructions"
    nodes: EcosystemNodes = NodeDiscovery.discover(target)

    assert nodes.factory_instructions == (eco / "autonomous-ai" / "factory_instructions").resolve()
    assert nodes.seed_brain == (eco / "autonomous-ai" / "seed-brain-gh").resolve()
    assert nodes.feed_brain == (eco / "software-engineering" / "feed-brain-gh").resolve()
    assert nodes.central_skills == (eco / "autonomous-ai" / "central_skills").resolve()
    assert nodes.mad == (eco / "autonomous-ai" / "mad").resolve()
    assert nodes.cvm == (eco / "autonomous-ai" / "cvm").resolve()
    assert nodes.postoffice == (eco / "infrastructure-devops" / "PostOffice").resolve()
    assert nodes.mgtls == (eco / "cybersecurity" / "mgtls").resolve()
    assert nodes.bil == (eco / "ontologies-semantics" / "bil").resolve()
    assert nodes.clif2ontologic == (eco / "ontologies-semantics" / "clif2OntoLogic").resolve()
    assert nodes.reading_list == (eco / "knowledge-data" / "reading-list").resolve()
    assert nodes.ontological_firewall == (eco / "ontologies-semantics" / "ontological-firewall").resolve()


def test_node_discovery_harmony_config_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Verifies planning/factory.config.json system_harmony overrides substrate paths."""
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(tmp_path / "empty_eco"))
    monkeypatch.setenv("DARKOS_TRUST_REPO_HARMONY", "1")  # override points outside the ecosystem root
    target = tmp_path / "custom_repo"
    (target / "planning").mkdir(parents=True)
    custom_mad = tmp_path / "custom_mad"
    custom_mad.mkdir()
    (target / "planning" / "factory.config.json").write_text(
        json.dumps({"system_harmony": {"mad": "../custom_mad"}}),
        encoding="utf-8",
    )

    nodes = NodeDiscovery.discover(target)
    assert nodes.mad == custom_mad.resolve()
