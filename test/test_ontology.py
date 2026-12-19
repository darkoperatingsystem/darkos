"""
Unit and Integration Tests for 4-Tier Realist Ontological Framework & Fleet Spidering.
Tests BFO 2020, CCO, DSF Domain Ontology, OntoLogic compilation, and OntologySpider.
"""

from pathlib import Path
import pytest
from unittest.mock import patch

from darkos.commands.registry import CommandRegistry
from darkos.ontology.ontology import OntologySpider, SpiderResult
from darkos.control.fleet import PosetStratum


@pytest.fixture
def ontology_dir():
    return Path(__file__).resolve().parents[1] / "ontology"


def test_canonical_ontology_files_exist(ontology_dir):
    """Verify that all canonical 4-tier ontology files are present and non-empty."""
    required = [
        "tier1_bfo_2020.ttl",
        "tier2_cco_midlevel.ttl",
        "tier3_factory_domain.ttl",
        "domain_schema.ttl",
        "bfo_2020.logic",
        "cco_core.logic",
        "factory_domain.logic",
        "bfo_binding.cql",
        "README.md",
    ]
    for fname in required:
        fpath = ontology_dir / fname
        assert fpath.is_file(), f"Missing ontology file: {fname}"
        content = fpath.read_text(encoding="utf-8")
        assert len(content.strip()) > 50, f"File too small or empty: {fname}"


def test_tier1_bfo_content(ontology_dir):
    """Verify Tier 1 BFO 2020 TTL contains core upper ontology concepts."""
    content = (ontology_dir / "tier1_bfo_2020.ttl").read_text(encoding="utf-8")
    assert "bfo:Entity" in content
    assert "bfo:Continuant" in content
    assert "bfo:Occurrent" in content
    assert "bfo:MaterialEntity" in content
    assert "bfo:GenericallyDependentContinuant" in content
    assert "bfo:InformationContentEntity" in content
    assert "bfo:Process" in content


def test_tier2_cco_content(ontology_dir):
    """Verify Tier 2 CCO TTL contains core mid-level concepts."""
    content = (ontology_dir / "tier2_cco_midlevel.ttl").read_text(encoding="utf-8")
    assert "cco:Agent" in content
    assert "cco:Artifact" in content
    assert "cco:EngineeredSystem" in content
    assert "cco:InformationBearingArtifact" in content
    assert "cco:DirectiveInformationContentEntity" in content
    assert "cco:Act" in content
    assert "cco:ActOfVerification" in content


def test_tier3_dsf_content(ontology_dir):
    """Verify Tier 3 DSF Domain TTL contains Dark Software Factory concepts."""
    content = (ontology_dir / "tier3_factory_domain.ttl").read_text(encoding="utf-8")
    assert "dsf:DarkSoftwareFactory" in content
    assert "dsf:ConstitutionalTenet" in content
    assert "dsf:OperationalStandard" in content
    assert "dsf:PosetStratum" in content
    assert "dsf:CVMContainerSandbox" in content
    assert "dsf:ToulminArgument" in content
    assert "dsf:VerificationGate" in content


def test_bfo_binding_cql_structure(ontology_dir):
    """Verify OpenCypher binding script has valid schema constraints and merges."""
    cql = (ontology_dir / "bfo_binding.cql").read_text(encoding="utf-8")
    assert "CREATE CONSTRAINT" in cql
    assert "MERGE (bfo_entity:BFO:Concept" in cql
    assert "MERGE (cco_system:CCO:Concept" in cql
    assert "MERGE (dsf_factory:DSF:Concept" in cql
    assert "SUBCLASS_OF" in cql


@pytest.mark.native("ontologic")
def test_ontologic_linter_validation(ontology_dir):
    """Verify that the OntoLogic compiler validates the factory domain logic file."""
    logic_file = ontology_dir / "factory_domain.logic"
    res = OntologySpider.lint_with_ontologic(logic_file)
    assert res.get("success") is True, f"OntoLogic lint error: {res}"


def test_spider_single_repository(tmp_path):
    """Verify spidering a single repo synthesizes component TTL, logic, and CQL."""
    repo = tmp_path / "test_repo"
    repo.mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "factory.config.json").write_text('{"name": "test_repo", "tier": 30}', encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / "docs" / "capabilities.json").write_text(
        '{"capabilities": [{"id": "CAP-01", "name": "Test Cap", "verification_command": "pytest"}]}',
        encoding="utf-8"
    )

    rec = OntologySpider.spider_repository(repo, dry_run=False)
    assert rec["repository"] == "test_repo"
    assert rec["capabilities_count"] == 1
    assert len(rec["files_written"]) == 3

    assert (repo / "ontology" / "component_schema.ttl").is_file()
    assert (repo / "ontology" / "component.logic").is_file()
    assert (repo / "ontology" / "bfo_binding.cql").is_file()

    ttl = (repo / "ontology" / "component_schema.ttl").read_text(encoding="utf-8")
    assert ":test_repoNode a dsf:DarkSoftwareFactory" in ttl
    assert ":CAP_01 a dsf:CapabilityRecord" in ttl


def test_spider_fleet_dry_run():
    """Verify fleet spidering in dry-run mode completes with zero errors."""
    result = OntologySpider.spider_fleet(dry_run=True, max_depth=2)
    assert isinstance(result, SpiderResult)
    assert result.nodes_discovered >= 1
    assert result.nodes_spidered == result.nodes_discovered
    assert len(result.errors) == 0


@pytest.mark.native("ontologic")
def test_cli_ontology_dispatch(capsys):
    """Verify CommandRegistry dispatches ontology subcommands cleanly."""
    registry = CommandRegistry()
    cmd = registry.get_command("ontology")
    assert cmd is not None
    assert "onto" in cmd.aliases
    assert "bfo" in cmd.aliases

    import argparse
    from darkos.cli import build_parser
    parser = build_parser(registry)

    # 1. status
    args = parser.parse_args(["ontology", "status"])
    ret = registry.dispatch(args)
    assert ret == 0
    out = capsys.readouterr().out
    assert "4-Tier Realist Ontological Framework Status" in out

    # 2. verify
    args_verify = parser.parse_args(["ontology", "verify"])
    ret_verify = registry.dispatch(args_verify)
    assert ret_verify == 0
    out_verify = capsys.readouterr().out
    assert "4-Tier Ontology Verification Gate" in out_verify


def test_standard_17_codification():
    """Verify Standard 17 codifies the 4-Tier Realist Ontological Framework."""
    std17_path = Path(__file__).resolve().parents[1] / "standards" / "17_ONTOLOGY_AND_SEMANTIC_HARMONY.md"
    assert std17_path.is_file(), "Missing Standard 17 document"
    content = std17_path.read_text(encoding="utf-8")
    assert "4-Tier Realist Ontological Subsumption Hierarchy" in content
    assert "Basic Formal Ontology (BFO 2020 - ISO/IEC 21838-2)" in content
    assert "Common Core Ontologies (CCO)" in content
    assert "Dark Software Factory Domain (DSF)" in content
    assert "Tri-Modal Artifact Projection Invariant" in content
    assert "Non-Destructive Seeding Invariant" in content


def test_ontologic_fails_closed_when_binary_missing(ontology_dir):
    """A missing ontologic binary must fail the lint, never report success."""
    with patch.object(OntologySpider, "get_ontologic_binary", return_value=None):
        res = OntologySpider.lint_with_ontologic(ontology_dir / "factory_domain.logic")
        assert res.get("success") is False
        assert "ontologic" in res.get("error", "")
        assert res.get("verified") is False


def test_cli_ontology_verify_fails_when_ontologic_missing(capsys):
    from darkos.cli import main

    with patch.object(OntologySpider, "get_ontologic_binary", return_value=None):
        assert main(["ontology", "verify", "--json"]) == 1


@pytest.mark.native("ontologic")
def test_cli_ontology_json_status_and_verify(capsys):
    """Verify CLI --json outputs parse into valid structured dictionaries."""
    import json
    from darkos.commands.registry import CommandRegistry
    from darkos.cli import build_parser

    registry = CommandRegistry()
    parser = build_parser(registry)

    # 1. status --json
    args = parser.parse_args(["ontology", "status", "--json"])
    assert registry.dispatch(args) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["directory_exists"] is True
    assert "tiers" in data
    assert data["tiers"]["tier1_bfo"] is True

    # 2. verify
    args_v = parser.parse_args(["ontology", "verify", "--json"])
    assert registry.dispatch(args_v) == 0
    v_data = json.loads(capsys.readouterr().out)
    assert v_data["all_files_present"] is True
    assert v_data["verified"] is True


def test_spider_repository_schema_v2(tmp_path):
    """Verify spidering handles schema v2 capability manifest structures."""
    repo = tmp_path / "v2_repo"
    repo.mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "factory.config.json").write_text('{"name": "v2_repo", "tier": 40}', encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / "docs" / "capabilities.json").write_text(
        '{"schema_version": "2.0.0", "capabilities": [{"id": "CAP-V2", "name": "V2 Cap", "status": "OPERATIONAL"}]}',
        encoding="utf-8"
    )

    rec = OntologySpider.spider_repository(repo, dry_run=False)
    assert rec["repository"] == "v2_repo"
    assert rec["capabilities_count"] == 1
    assert rec["tier"] == 40
    ttl = (repo / "ontology" / "component_schema.ttl").read_text(encoding="utf-8")
    assert ":v2_repoNode a dsf:DarkSoftwareFactory" in ttl
    assert ":CAP_V2 a dsf:CapabilityRecord" in ttl
