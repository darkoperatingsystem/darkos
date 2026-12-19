"""Unit and Integration Tests for WorkspaceTopologyMapper (Phase 44.1)."""

import pytest
from darkos.control.workspace import (
    DOMAIN_DESCRIPTIONS,
    ECOSYSTEM_DOMAINS,
    REPO_ALIASES,
    REPO_POSET_TIERS,
    DomainMapping,
    RepoNodeCoordinate,
    WorkspaceTopologyMapper,
)


def test_topology_validation_zero_collisions():
    errors = WorkspaceTopologyMapper.validate_topology()
    assert errors == [], f"Validation errors found in taxonomy: {errors}"


def test_nine_domains_structure():
    domains = WorkspaceTopologyMapper.list_domains()
    assert len(domains) == 9
    expected = {
        "data-science",
        "cybersecurity",
        "autonomous-ai",
        "software-engineering",
        "infrastructure-devops",
        "hardware-iot",
        "ontologies-semantics",
        "systems-programming",
        "media-rendering",
    }
    assert set(domains) == expected


def test_domain_info_retrieval():
    info = WorkspaceTopologyMapper.get_domain_info("autonomous-ai")
    assert isinstance(info, DomainMapping)
    assert info.name == "autonomous-ai"
    assert "factory_instructions" in info.repos
    assert "Swarms" in info.description

    assert WorkspaceTopologyMapper.get_domain_info("non-existent-domain") is None


def test_get_domain_for_repo():
    # Direct match
    assert WorkspaceTopologyMapper.get_domain_for_repo("factory_instructions") == "autonomous-ai"
    assert WorkspaceTopologyMapper.get_domain_for_repo("feed-brain-gh") == "software-engineering"
    assert WorkspaceTopologyMapper.get_domain_for_repo("OntoLogic") == "ontologies-semantics"
    assert WorkspaceTopologyMapper.get_domain_for_repo("flowscope") == "systems-programming"
    assert WorkspaceTopologyMapper.get_domain_for_repo("MPU6050_driver") == "hardware-iot"
    assert WorkspaceTopologyMapper.get_domain_for_repo("oscal-xdr") == "cybersecurity"
    assert WorkspaceTopologyMapper.get_domain_for_repo("token-finops") == "data-science"
    assert WorkspaceTopologyMapper.get_domain_for_repo("airflow") == "infrastructure-devops"
    assert WorkspaceTopologyMapper.get_domain_for_repo("OpenGLTutorial") == "media-rendering"

    # Case-insensitive
    assert WorkspaceTopologyMapper.get_domain_for_repo("FACTORY_INSTRUCTIONS") == "autonomous-ai"
    assert WorkspaceTopologyMapper.get_domain_for_repo("ontologic") == "ontologies-semantics"

    # Alias match
    assert WorkspaceTopologyMapper.get_domain_for_repo("central-skills") == "autonomous-ai"
    assert WorkspaceTopologyMapper.get_domain_for_repo("central_skills") == "autonomous-ai"

    # Unknown repo
    assert WorkspaceTopologyMapper.get_domain_for_repo("unknown-repo-xyz") is None


def test_get_canonical_name():
    assert WorkspaceTopologyMapper.get_canonical_name("factory_instructions") == "factory_instructions"
    assert WorkspaceTopologyMapper.get_canonical_name("FACTORY_INSTRUCTIONS") == "factory_instructions"
    assert WorkspaceTopologyMapper.get_canonical_name("central-skills") in ["central_skills", "central-skills"]
    assert WorkspaceTopologyMapper.get_canonical_name("unknown-repo") == "unknown-repo"


def test_get_poset_tier():
    assert WorkspaceTopologyMapper.get_poset_tier("factory_instructions") == 10
    assert WorkspaceTopologyMapper.get_poset_tier("seed-brain-gh") == 10
    assert WorkspaceTopologyMapper.get_poset_tier("central_skills") == 10
    assert WorkspaceTopologyMapper.get_poset_tier("central-skills") == 10
    assert WorkspaceTopologyMapper.get_poset_tier("feed-brain-gh") == 20
    assert WorkspaceTopologyMapper.get_poset_tier("OntoLogic") == 30
    assert WorkspaceTopologyMapper.get_poset_tier("flowscope") == 40
    # Unranked repos default to Tier 50
    assert WorkspaceTopologyMapper.get_poset_tier("agent-manager-fe") == 50


def test_get_aliases():
    aliases = WorkspaceTopologyMapper.get_aliases("central_skills")
    assert "central-skills" in aliases

    assert WorkspaceTopologyMapper.get_aliases("factory_instructions") == []


def test_resolve_canonical_uri():
    assert WorkspaceTopologyMapper.resolve_canonical_uri("factory_instructions") == "darkos://autonomous-ai/factory_instructions"
    assert WorkspaceTopologyMapper.resolve_canonical_uri("feed-brain-gh") == "darkos://software-engineering/feed-brain-gh"
    assert WorkspaceTopologyMapper.resolve_canonical_uri("unknown-repo") is None


def test_get_coordinate():
    coord = WorkspaceTopologyMapper.get_coordinate("factory_instructions")
    assert isinstance(coord, RepoNodeCoordinate)
    assert coord.repo_name == "factory_instructions"
    assert coord.domain == "autonomous-ai"
    assert coord.poset_tier == 10
    assert coord.relative_path == "autonomous-ai/factory_instructions"
    assert coord.canonical_uri == "darkos://autonomous-ai/factory_instructions"

    assert WorkspaceTopologyMapper.get_coordinate("nonexistent") is None


def test_resolve_relative_path():
    # Cross-domain path
    rel_path = WorkspaceTopologyMapper.resolve_relative_path("factory_instructions", "feed-brain-gh")
    assert rel_path == "../../software-engineering/feed-brain-gh"

    # Intra-domain path
    intra_path = WorkspaceTopologyMapper.resolve_relative_path("factory_instructions", "climah")
    assert intra_path == "../climah"

    # Unknown repo returns None
    assert WorkspaceTopologyMapper.resolve_relative_path("factory_instructions", "unknown-repo") is None
    assert WorkspaceTopologyMapper.resolve_relative_path("unknown-repo", "feed-brain-gh") is None


def test_get_all_coordinates():
    all_coords = WorkspaceTopologyMapper.get_all_coordinates()
    assert len(all_coords) >= 60
    assert "factory_instructions" in all_coords
    assert "feed-brain-gh" in all_coords
    assert "flowscope" in all_coords
