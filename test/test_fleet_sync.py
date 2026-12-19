"""
Unit, Property & Integration Test Suite for DarkOS Fleet Synchronizer & Poset Classifier.
Covers Wave 1 of Phase 30: R1 (Anchor Injection), R2 (Discovery & Poset), R3 (Fleet Sync), R4 (Integrity Linter).
"""

import argparse
import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.commands.fleet import FleetCommand
from darkos.commands.registry import CommandRegistry
from darkos.control.fleet import (
    PosetStratum,
    AnchorIntegrityError,
    AnchorBlock,
    AnchorVerificationResult,
    FleetNode,
    FleetTopology,
    FleetSynchronizer,
)
from darkos.orchestrator import Orchestrator


def test_format_anchor_block() -> None:
    """R1: format_anchor_block produces canonical comment delimiters and auto-gen warning."""
    block_id = "test-synergy"
    content = "Line 1\nLine 2"
    result = FleetSynchronizer.format_anchor_block(block_id, content)

    assert f"<!-- SEED_BRAIN_GH_START: {block_id} -->" in result
    assert f"<!-- SEED_BRAIN_GH_END: {block_id} -->" in result
    assert "DO NOT EDIT MANUALLY" in result
    assert "Line 1\nLine 2" in result


def test_inject_anchor_creates_new_file(tmp_path: Path) -> None:
    """R1: Injecting into a non-existent file creates parent directories, default header, and block."""
    target_file = tmp_path / "deep" / "nested" / "DOC.md"
    content = "- Item Alpha\n- Item Beta"

    changed = FleetSynchronizer.inject_anchor(
        file_path=target_file,
        block_id="alpha-block",
        content=content,
        default_header="# Custom Header\n\n",
    )

    assert changed is True
    assert target_file.is_file()
    text = target_file.read_text(encoding="utf-8")
    assert text.startswith("# Custom Header\n\n")
    assert "<!-- SEED_BRAIN_GH_START: alpha-block -->" in text
    assert "- Item Alpha\n- Item Beta" in text
    assert "<!-- SEED_BRAIN_GH_END: alpha-block -->" in text


def test_inject_anchor_idempotency(tmp_path: Path) -> None:
    """R1: Successive injections of identical content return False and do not alter the file."""
    target_file = tmp_path / "IDEMPOTENT.md"
    content = "Static immutable data payload."

    # First injection -> Creates file and injects
    first_run = FleetSynchronizer.inject_anchor(target_file, "idempotent-block", content)
    assert first_run is True
    initial_text = target_file.read_text(encoding="utf-8")

    # Second injection -> Identical content -> No change
    second_run = FleetSynchronizer.inject_anchor(target_file, "idempotent-block", content)
    assert second_run is False
    assert target_file.read_text(encoding="utf-8") == initial_text

    # Third injection -> Still False, zero drift
    third_run = FleetSynchronizer.inject_anchor(target_file, "idempotent-block", content)
    assert third_run is False
    assert target_file.read_text(encoding="utf-8") == initial_text


def test_inject_anchor_preserves_surrounding_code(tmp_path: Path) -> None:
    """R1: Surrounding human-authored content before and after anchor block is preserved byte-for-byte."""
    target_file = tmp_path / "HYBRID.md"
    pre_existing_top = "# Human Title\n\nThis is human-authored text that must never be altered.\n\n"
    pre_existing_bottom = "\n\n## Appendices\nHuman notes section."

    target_file.write_text(pre_existing_top + pre_existing_bottom, encoding="utf-8")

    changed = FleetSynchronizer.inject_anchor(
        file_path=target_file,
        block_id="dynamic-synergy",
        content="Generated content v1",
    )

    assert changed is True
    updated_text = target_file.read_text(encoding="utf-8")
    assert updated_text.startswith(pre_existing_top.rstrip("\n"))
    assert "Generated content v1" in updated_text
    assert updated_text.endswith("Human notes section.\n") or "Human notes section." in updated_text


def test_inject_anchor_replaces_existing_content(tmp_path: Path) -> None:
    """R1: Injected content replacement modifies only the targeted anchor block."""
    target_file = tmp_path / "UPDATE.md"
    target_file.write_text("# Top Header\n\n", encoding="utf-8")

    FleetSynchronizer.inject_anchor(target_file, "update-block", "Version 1.0 Content")
    text_v1 = target_file.read_text(encoding="utf-8")
    assert "Version 1.0 Content" in text_v1

    # Update block with Version 2.0
    changed = FleetSynchronizer.inject_anchor(target_file, "update-block", "Version 2.0 Content")
    assert changed is True

    text_v2 = target_file.read_text(encoding="utf-8")
    assert "Version 2.0 Content" in text_v2
    assert "Version 1.0 Content" not in text_v2
    assert text_v2.startswith("# Top Header\n\n")


def test_inject_anchor_invalid_block_id(tmp_path: Path) -> None:
    """R1: Invalid block ID raises ValueError to prevent marker injection breakouts."""
    target_file = tmp_path / "TEST.md"
    with pytest.raises(ValueError, match="Invalid block_id"):
        FleetSynchronizer.inject_anchor(target_file, "invalid block id with spaces", "content")

    with pytest.raises(ValueError, match="Invalid block_id"):
        FleetSynchronizer.inject_anchor(target_file, "bad/id;rm", "content")


def test_verify_file_anchors_detects_unclosed_start(tmp_path: Path) -> None:
    """R4: Unclosed START tag without matching END is flagged with line number."""
    target_file = tmp_path / "UNCLOSED.md"
    target_file.write_text(
        "# Title\n\n<!-- SEED_BRAIN_GH_START: dangling-start -->\nSome content without end.\n",
        encoding="utf-8",
    )

    res = FleetSynchronizer.verify_file_anchors(target_file)
    assert res.valid is False
    assert len(res.errors) == 1
    assert "Unclosed START marker 'dangling-start'" in res.errors[0]
    assert "Line 3" in res.errors[0]


def test_verify_file_anchors_detects_orphaned_end(tmp_path: Path) -> None:
    """R4: Dangling END tag without preceding START is flagged with line number."""
    target_file = tmp_path / "ORPHANED.md"
    target_file.write_text(
        "# Title\n\nSome content\n<!-- SEED_BRAIN_GH_END: orphan-end -->\n",
        encoding="utf-8",
    )

    res = FleetSynchronizer.verify_file_anchors(target_file)
    assert res.valid is False
    assert len(res.errors) == 1
    assert "Orphaned END marker 'orphan-end'" in res.errors[0]
    assert "Line 4" in res.errors[0]


def test_verify_file_anchors_detects_mismatched_ids(tmp_path: Path) -> None:
    """R4: START 'foo' closed by END 'bar' generates mismatch error."""
    target_file = tmp_path / "MISMATCHED.md"
    target_file.write_text(
        "# Title\n<!-- SEED_BRAIN_GH_START: block-a -->\nContent\n<!-- SEED_BRAIN_GH_END: block-b -->\n",
        encoding="utf-8",
    )

    res = FleetSynchronizer.verify_file_anchors(target_file)
    assert res.valid is False
    assert len(res.errors) == 1
    assert "Mismatched markers (START 'block-a'" in res.errors[0]
    assert "END 'block-b'" in res.errors[0]


def test_verify_file_anchors_detects_duplicate_ids(tmp_path: Path) -> None:
    """R4: Duplicate block IDs within the same file are detected and flagged."""
    target_file = tmp_path / "DUPLICATE.md"
    target_file.write_text(
        "<!-- SEED_BRAIN_GH_START: dup -->\nBlock 1\n<!-- SEED_BRAIN_GH_END: dup -->\n"
        "<!-- SEED_BRAIN_GH_START: dup -->\nBlock 2\n<!-- SEED_BRAIN_GH_END: dup -->\n",
        encoding="utf-8",
    )

    res = FleetSynchronizer.verify_file_anchors(target_file)
    assert res.valid is False
    assert any("Duplicate block ID 'dup'" in err for err in res.errors)


def test_inject_anchor_aborts_on_corrupted_file(tmp_path: Path) -> None:
    """R1/R4: inject_anchor raises AnchorIntegrityError on corrupted files without modifying them."""
    target_file = tmp_path / "CORRUPTED.md"
    original_text = "# Corrupted\n<!-- SEED_BRAIN_GH_START: bad-block -->\nContent without end\n"
    target_file.write_text(original_text, encoding="utf-8")

    with pytest.raises(AnchorIntegrityError) as exc_info:
        FleetSynchronizer.inject_anchor(target_file, "good-block", "New Content")

    assert "Cannot inject into corrupted file" in str(exc_info.value)
    # File content must remain unchanged
    assert target_file.read_text(encoding="utf-8") == original_text


def test_poset_stratum_classification(tmp_path: Path) -> None:
    """R2: Classifies Poset Stratum (Tiers 10-80) via explicit config, capabilities, and heuristics."""
    # 1. Explicit config
    cfg_10 = {"stratum_tier": 10}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_10) == PosetStratum.INFRASTRUCTURE

    cfg_20_str = {"lattice_tier": "Tier 20"}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_20_str) == PosetStratum.COMPILERS_LOGIC

    # 2. Capabilities
    cfg_30 = {"capabilities": ["KNOWLEDGE_GRAPH_INDEXER"]}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_30) == PosetStratum.KNOWLEDGE_GRAPH

    cfg_40 = {"capabilities": ["SECURITY_SCANNING", "FINOPS_BUDGET"]}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_40) == PosetStratum.GOVERNANCE_FINOPS

    cfg_50 = {"capabilities": ["AI_AGENT_SWARM"]}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_50) == PosetStratum.AGENT_SWARMS

    cfg_60 = {"capabilities": ["DEVELOPER_TOOLING_CLI"]}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_60) == PosetStratum.DEVELOPER_TOOLING

    cfg_70 = {"capabilities": ["UI_FRONTEND"]}
    assert FleetSynchronizer.classify_stratum(tmp_path / "any_repo", cfg_70) == PosetStratum.USER_INTERFACES

    # 3. Name heuristics
    assert FleetSynchronizer.classify_stratum(tmp_path / "central_skills") == PosetStratum.INFRASTRUCTURE
    assert FleetSynchronizer.classify_stratum(tmp_path / "OntoLogic") == PosetStratum.COMPILERS_LOGIC
    assert FleetSynchronizer.classify_stratum(tmp_path / "feed-brain-gh") == PosetStratum.KNOWLEDGE_GRAPH
    assert FleetSynchronizer.classify_stratum(tmp_path / "token-finops") == PosetStratum.GOVERNANCE_FINOPS
    assert FleetSynchronizer.classify_stratum(tmp_path / "seed-brain-gh") == PosetStratum.AGENT_SWARMS
    assert FleetSynchronizer.classify_stratum(tmp_path / "graphctl") == PosetStratum.DEVELOPER_TOOLING
    assert FleetSynchronizer.classify_stratum(tmp_path / "uitoolbox") == PosetStratum.USER_INTERFACES
    assert FleetSynchronizer.classify_stratum(tmp_path / "unknown-random-project") == PosetStratum.UNCLASSIFIED

    # 4. Frontend indicators
    fe_repo = tmp_path / "my-web-app"
    fe_repo.mkdir(parents=True, exist_ok=True)
    (fe_repo / "package.json").write_text("{}", encoding="utf-8")
    (fe_repo / "src" / "components").mkdir(parents=True, exist_ok=True)
    assert FleetSynchronizer.classify_stratum(fe_repo) == PosetStratum.USER_INTERFACES


def test_poset_stratum_properties() -> None:
    """R2: Validates PosetStratum display names and FleetTopology tier grouping."""
    assert PosetStratum.INFRASTRUCTURE.display_name == "Infrastructure & Utility"
    assert PosetStratum.USER_INTERFACES.display_name == "User Interfaces & Presentation"
    assert PosetStratum.UNCLASSIFIED.display_name == "Unclassified / Auxiliary"

    node_1 = FleetNode(name="repo1", path=Path("/tmp/repo1"), stratum_tier=PosetStratum.INFRASTRUCTURE)
    node_2 = FleetNode(name="repo2", path=Path("/tmp/repo2"), stratum_tier=PosetStratum.DEVELOPER_TOOLING)

    topo = FleetTopology(nodes=[node_1, node_2])
    by_tier = topo.by_tier

    assert len(by_tier[10]) == 1
    assert by_tier[10][0].name == "repo1"
    assert len(by_tier[60]) == 1
    assert by_tier[60][0].name == "repo2"
    assert topo.get_node("repo1") == node_1
    assert topo.get_node("non-existent") is None


def test_fleet_node_to_dict() -> None:
    """R2: FleetNode to_dict serialization test."""
    node = FleetNode(
        name="test-node",
        path=Path("/tmp/test-node"),
        stratum_tier=PosetStratum.AGENT_SWARMS,
        domain="ai_orchestration",
        has_git=True,
        has_planning=True,
        has_compliance_script=True,
        anchors_valid=True,
    )
    d = node.to_dict()
    assert d["name"] == "test-node"
    assert d["tier"] == 50
    assert d["stratum_name"] == "Autonomous AI Agent Swarms"
    assert d["domain"] == "ai_orchestration"
    assert d["has_git"] is True
    assert d["has_planning"] is True


def test_fleet_discovery_scans_workspace(tmp_path: Path) -> None:
    """R2: discover_fleet discovers sovereign repos across directories and builds FleetTopology."""
    workspace_root = tmp_path / "workspace"
    workspace_root.mkdir()

    # Create Repo 1: factory_instructions (Tier 10)
    repo1 = workspace_root / "factory_instructions"
    repo1.mkdir()
    (repo1 / ".git").mkdir()
    (repo1 / "planning").mkdir()
    (repo1 / "planning" / "factory.config.json").write_text(
        json.dumps({"stratum_tier": 10, "domain": "foundational"}),
        encoding="utf-8",
    )
    (repo1 / "scripts").mkdir()
    (repo1 / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")

    # Create Repo 2: ontologic (Tier 20)
    repo2 = workspace_root / "ontologic"
    repo2.mkdir()
    (repo2 / ".git").mkdir()
    (repo2 / "ARCHITECTURE.md").write_text("# OntoLogic Architecture\n", encoding="utf-8")

    # Create Non-Repo directory
    non_repo = workspace_root / "random_notes"
    non_repo.mkdir()
    (non_repo / "note.txt").write_text("hello", encoding="utf-8")

    topology = FleetSynchronizer.discover_fleet(roots=[workspace_root], max_depth=2)

    node_names = [n.name for n in topology.nodes]
    assert "factory_instructions" in node_names
    assert "ontologic" in node_names
    assert "random_notes" not in node_names

    f_node = topology.get_node("factory_instructions")
    assert f_node is not None
    assert f_node.stratum_tier == PosetStratum.INFRASTRUCTURE
    assert f_node.domain == "foundational"
    assert f_node.has_compliance_script is True

    o_node = topology.get_node("ontologic")
    assert o_node is not None
    assert o_node.stratum_tier == PosetStratum.COMPILERS_LOGIC


def test_discover_fleet_prunes_internal_subdirectories(tmp_path: Path) -> None:
    """R2/Inv-TOPOLOGY-02: Sovereign repository subdirectories are not evaluated as phantom nodes."""
    repo = tmp_path / "sovereign_repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "planning" / "codebase").mkdir(parents=True)
    (repo / "planning" / "codebase" / "ARCHITECTURE.md").write_text("# Codebase Map\n", encoding="utf-8")
    (repo / "docs").mkdir()
    (repo / "docs" / "ARCHITECTURE.md").write_text("# Docs Arch\n", encoding="utf-8")
    (repo / "templates" / "archetypes" / "node" / "planning").mkdir(parents=True)
    (repo / "templates" / "archetypes" / "node" / "planning" / "factory.config.json").write_text("{}", encoding="utf-8")

    topology = FleetSynchronizer.discover_fleet(roots=[tmp_path])
    node_names = [n.name for n in topology.nodes]

    assert len(topology.nodes) == 1
    assert "sovereign_repo" in node_names
    assert "codebase" not in node_names
    assert "docs" not in node_names
    assert "node" not in node_names



def test_fleet_sync_pipeline(tmp_path: Path) -> None:
    """R3: sync_fleet propagates scripts, standards, and synergy anchors without touching application code."""
    source_factory = tmp_path / "factory_instructions"
    source_factory.mkdir()

    # Source scripts
    (source_factory / "scripts").mkdir()
    (source_factory / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\necho ok", encoding="utf-8")
    (source_factory / "scripts" / "factory_status.sh").write_text("#!/bin/bash\necho status", encoding="utf-8")

    # Source standards
    (source_factory / "standards").mkdir()
    (source_factory / "standards" / "14_ANCHOR.md").write_text("# Standard 14\n", encoding="utf-8")
    (source_factory / "standards" / "29_CRMA.md").write_text("# Standard 29\n", encoding="utf-8")

    # Target node: ontologic
    target_node_dir = tmp_path / "ontologic"
    target_node_dir.mkdir()
    (target_node_dir / "src").mkdir()
    (target_node_dir / "src" / "core_logic.py").write_text("SOURCE_CODE_IMMUTABLE = True\n", encoding="utf-8")

    target_node = FleetNode(
        name="ontologic",
        path=target_node_dir,
        stratum_tier=PosetStratum.COMPILERS_LOGIC,
    )

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[target_node],
        source_factory_dir=source_factory,
        sync_scripts=True,
        sync_standards=True,
        sync_skills=False,
        inject_synergy_anchors=True,
        dry_run=False,
    )

    assert report["nodes_synced"] == 1
    assert report["scripts_updated"] == 2
    assert report["standards_updated"] == 2
    assert report["anchors_injected"] == 1
    assert len(report["errors"]) == 0

    # Verify scripts copied and executable
    assert (target_node_dir / "scripts" / "verify_factory_compliance.sh").is_file()
    assert (target_node_dir / "scripts" / "factory_status.sh").is_file()

    # Verify standards copied
    assert (target_node_dir / "standards" / "14_ANCHOR.md").is_file()
    assert (target_node_dir / "standards" / "29_CRMA.md").is_file()

    # Verify synergy anchor injected
    eco_file = target_node_dir / ".planning" / "codebase" / "ECOSYSTEM.md"
    assert eco_file.is_file()
    eco_text = eco_file.read_text(encoding="utf-8")
    assert "<!-- SEED_BRAIN_GH_START: ecosystem-synergy -->" in eco_text
    assert "Tier 20 (Compilers & Formal Logic)" in eco_text

    # Verify source code in target repository was completely untouched (Standard 29 CRMA)
    assert (target_node_dir / "src" / "core_logic.py").read_text(encoding="utf-8") == "SOURCE_CODE_IMMUTABLE = True\n"


def test_fleet_sync_dry_run(tmp_path: Path) -> None:
    """R3: sync_fleet with dry_run=True calculates telemetry without modifying filesystem."""
    source_factory = tmp_path / "factory_instructions"
    source_factory.mkdir()
    (source_factory / "scripts").mkdir()
    (source_factory / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\necho ok", encoding="utf-8")

    target_node_dir = tmp_path / "target_repo"
    target_node_dir.mkdir()

    target_node = FleetNode(
        name="target_repo",
        path=target_node_dir,
        stratum_tier=PosetStratum.AGENT_SWARMS,
    )

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[target_node],
        source_factory_dir=source_factory,
        sync_scripts=True,
        sync_standards=True,
        sync_skills=False,
        inject_synergy_anchors=True,
        dry_run=True,
    )

    assert report["dry_run"] is True
    assert report["nodes_synced"] == 1
    assert report["scripts_updated"] == 1
    assert report["anchors_injected"] == 1

    # In dry run, no files should have been written to target
    assert not (target_node_dir / "scripts").exists()
    assert not (target_node_dir / ".planning").exists()


def test_verify_anchors_directory_walk(tmp_path: Path) -> None:
    """R4: verify_anchors recursively audits markdown files across directories."""
    sub1 = tmp_path / "sub1"
    sub2 = tmp_path / "sub2"
    sub1.mkdir()
    sub2.mkdir()

    (sub1 / "doc1.md").write_text(
        "# Doc 1\n<!-- SEED_BRAIN_GH_START: ok -->\nValid\n<!-- SEED_BRAIN_GH_END: ok -->\n",
        encoding="utf-8",
    )
    (sub2 / "doc2.md").write_text(
        "# Doc 2\n<!-- SEED_BRAIN_GH_START: broken -->\nNo end tag\n",
        encoding="utf-8",
    )
    (sub2 / "ignored.txt").write_text("Ignore this", encoding="utf-8")

    results = FleetSynchronizer.verify_anchors(tmp_path)
    assert len(results) == 2

    res_map = {r.file_path.name: r for r in results}
    assert res_map["doc1.md"].valid is True
    assert res_map["doc2.md"].valid is False


def test_orchestrator_fleet_delegation(tmp_path: Path) -> None:
    """Orchestrator facade properly delegates to FleetSynchronizer."""
    orch = Orchestrator(target_dir=tmp_path)
    test_file = tmp_path / "ORCH_TEST.md"
    changed = orch.inject_anchor(test_file, "orch-block", "Orchestrator Content")
    assert changed is True
    assert test_file.is_file()

    results = orch.verify_anchors(tmp_path)
    assert len(results) >= 1
    assert results[0].valid is True


def test_verify_file_anchors_detects_nested_start(tmp_path: Path) -> None:
    """R4: Nested START tag inside an unclosed block is flagged."""
    target_file = tmp_path / "NESTED.md"
    target_file.write_text(
        "<!-- SEED_BRAIN_GH_START: outer -->\n"
        "<!-- SEED_BRAIN_GH_START: inner -->\n"
        "Inner content\n"
        "<!-- SEED_BRAIN_GH_END: inner -->\n"
        "<!-- SEED_BRAIN_GH_END: outer -->\n",
        encoding="utf-8",
    )
    res = FleetSynchronizer.verify_file_anchors(target_file)
    assert res.valid is False
    assert any("Nested START marker 'inner' inside unclosed block 'outer'" in err for err in res.errors)


def test_verify_file_anchors_file_not_found(tmp_path: Path) -> None:
    """R4: verify_file_anchors returns valid=False for missing file."""
    non_existent = tmp_path / "DOES_NOT_EXIST.md"
    res = FleetSynchronizer.verify_file_anchors(non_existent)
    assert res.valid is False
    assert "File not found" in res.errors


def test_verify_anchors_single_file(tmp_path: Path) -> None:
    """R4: verify_anchors works when passed a direct file path."""
    single_file = tmp_path / "SINGLE.md"
    single_file.write_text("<!-- SEED_BRAIN_GH_START: ok -->\nText\n<!-- SEED_BRAIN_GH_END: ok -->\n", encoding="utf-8")
    results = FleetSynchronizer.verify_anchors(single_file)
    assert len(results) == 1
    assert results[0].valid is True


def test_fleet_sync_skills_and_self_skip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """R3: sync_fleet skips source factory repository and installs global skills."""
    fake_home = tmp_path / "fake_home"
    monkeypatch.setattr(Path, "home", lambda: fake_home)

    source_factory = tmp_path / "factory_instructions"
    source_factory.mkdir()
    (source_factory / "skills" / "swarm_skill").mkdir(parents=True)
    (source_factory / "skills" / "swarm_skill" / "skill.yaml").write_text("name: swarm_skill\n", encoding="utf-8")

    source_node = FleetNode(name="factory_instructions", path=source_factory, stratum_tier=PosetStratum.INFRASTRUCTURE)
    target_node = FleetNode(name="other_repo", path=tmp_path / "other_repo", stratum_tier=PosetStratum.DEVELOPER_TOOLING)
    target_node.path.mkdir()

    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[source_node, target_node],
        source_factory_dir=source_factory,
        sync_scripts=False,
        sync_standards=False,
        sync_skills=True,
        inject_synergy_anchors=False,
        dry_run=False,
    )

    # Source node must be skipped from syncing onto itself
    assert report["nodes_synced"] == 1

    # Global skills directory should have been populated
    global_skill_file = fake_home / ".gemini" / "config" / "skills" / "swarm_skill" / "skill.yaml"
    assert global_skill_file.is_file()
    assert "name: swarm_skill" in global_skill_file.read_text(encoding="utf-8")


def test_orchestrator_fleet_full_integration(tmp_path: Path) -> None:
    """Orchestrator facade discovers and syncs fleet."""
    repo = tmp_path / "sub_repo"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "factory.config.json").write_text(
        json.dumps({"stratum_tier": 60, "domain": "cli_driver"}),
        encoding="utf-8",
    )

    # Pin the upstream source to a Tier 10 factory_instructions node; discovery
    # otherwise resolves it from the machine (sibling checkout or this repo).
    source = tmp_path.parent / f"{tmp_path.name}_src" / "factory_instructions"
    (source / "scripts").mkdir(parents=True)
    orch = Orchestrator(target_dir=tmp_path)
    orch.nodes.factory_instructions = source
    topo = orch.discover_fleet(roots=[tmp_path])
    assert len(topo.nodes) == 1
    assert topo.nodes[0].name == "sub_repo"

    sync_report = orch.sync_fleet(target_nodes=topo.nodes, dry_run=True)
    assert sync_report["dry_run"] is True
    assert sync_report["nodes_synced"] == 1


def test_fleet_command_metadata_and_parser() -> None:
    """R5: FleetCommand exports correct metadata and configures subparsers."""
    cmd = FleetCommand()
    assert cmd.name == "fleet"
    assert cmd.aliases == ["fl"]
    assert "fleet synchronization" in cmd.help

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    parent_parser = argparse.ArgumentParser(add_help=False)
    p = cmd.register_parser(subparsers, parent_parser)
    assert p is not None


def test_cli_fleet_status(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet status outputs tabular matrix and JSON payload."""
    repo = tmp_path / "node_alpha"
    repo.mkdir()
    (repo / ".git").mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "factory.config.json").write_text(
        json.dumps({"stratum_tier": 20, "domain": "compiler"}),
        encoding="utf-8",
    )
    (repo / "scripts").mkdir()
    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")

    # 1. Tabular output
    ret = main(["fleet", "status", "--root", str(tmp_path)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "DARKOS FLEET" in captured.out
    assert "node_alpha" in captured.out
    assert "Tier 20" in captured.out
    assert "PASS" in captured.out
    assert "Total Discovered Fleet Nodes: 1" in captured.out

    # 2. JSON output
    ret_json = main(["fleet", "status", "--root", str(tmp_path), "--json"])
    assert ret_json == 0
    captured_json = capsys.readouterr()
    data = json.loads(captured_json.out)
    assert isinstance(data, list)
    assert len(data) == 1
    assert data[0]["name"] == "node_alpha"
    assert data[0]["tier"] == 20
    assert data[0]["has_compliance_script"] is True


def test_cli_fleet_status_default(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet without subaction defaults to status."""
    ret = main(["fleet"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "DARKOS FLEET" in captured.out


def test_cli_fleet_sync_dry_run_and_live(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet sync executes dry-run and live synchronization."""
    target_node = tmp_path / "sync_node"
    target_node.mkdir()
    (target_node / ".git").mkdir()

    # Dry-run
    ret_dry = main(["fleet", "sync", str(target_node), "--dry-run"])
    assert ret_dry == 0
    captured_dry = capsys.readouterr()
    assert "Dry Run: True" in captured_dry.out
    assert "Nodes Synced        : 1" in captured_dry.out

    eco_file = target_node / ".planning" / "codebase" / "ECOSYSTEM.md"
    assert not eco_file.exists()

    # Live sync
    ret_live = main(["fleet", "sync", str(target_node)])
    assert ret_live == 0
    captured_live = capsys.readouterr()
    assert "Dry Run: False" in captured_live.out
    assert "Nodes Synced        : 1" in captured_live.out
    assert "Anchors Injected    : 1" in captured_live.out

    assert eco_file.is_file()
    eco_text = eco_file.read_text(encoding="utf-8")
    assert "<!-- SEED_BRAIN_GH_START: ecosystem-synergy -->" in eco_text


def test_cli_fleet_sync_all(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet sync --all synchronizes all discovered workspace nodes."""
    node1 = tmp_path / "repo1"
    node2 = tmp_path / "repo2"
    node1.mkdir()
    node2.mkdir()
    (node1 / ".git").mkdir()
    (node2 / ".git").mkdir()

    ret = main(["fleet", "sync", str(tmp_path), "--all", "--dry-run"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Nodes Synced        : 2" in captured.out


def test_cli_fleet_sync_no_anchors(tmp_path: Path) -> None:
    """R5: darkos fleet sync --no-anchors skips anchor block injection."""
    target = tmp_path / "no_anchors_repo"
    target.mkdir()
    (target / ".git").mkdir()

    ret = main(["fleet", "sync", str(target), "--no-anchors"])
    assert ret == 0

    eco_file = target / ".planning" / "codebase" / "ECOSYSTEM.md"
    assert not eco_file.exists()


def test_cli_fleet_inject(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet inject injects anchor blocks and is idempotent."""
    target_md = tmp_path / "MANUAL.md"

    # 1. Initial Injection
    ret = main([
        "fleet",
        "inject",
        str(target_md),
        "--block-id",
        "cli-block",
        "--content",
        "Initial CLI injected content",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Injected anchor 'cli-block'" in captured.out
    assert target_md.is_file()
    assert "Initial CLI injected content" in target_md.read_text(encoding="utf-8")

    # 2. Re-injection identical content (Idempotency)
    ret2 = main([
        "fleet",
        "inject",
        str(target_md),
        "--block-id",
        "cli-block",
        "--content",
        "Initial CLI injected content",
    ])
    assert ret2 == 0
    captured2 = capsys.readouterr()
    assert "already up to date" in captured2.out


def test_cli_fleet_inject_directory_target(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet inject into a directory targets .planning/codebase/ECOSYSTEM.md."""
    target_repo = tmp_path / "dir_repo"
    target_repo.mkdir()

    ret = main(["fleet", "inject", str(target_repo), "--block-id", "dir-block"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Injected anchor 'dir-block'" in captured.out
    expected_file = target_repo / ".planning" / "codebase" / "ECOSYSTEM.md"
    assert expected_file.is_file()
    assert "<!-- SEED_BRAIN_GH_START: dir-block -->" in expected_file.read_text(encoding="utf-8")


def test_cli_fleet_inject_invalid_block_id(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet inject rejects invalid block IDs with exit code 1."""
    target_md = tmp_path / "TEST.md"
    ret = main(["fleet", "inject", str(target_md), "--block-id", "invalid id with spaces"])
    assert ret == 1
    captured = capsys.readouterr()
    assert "Invalid block_id format" in captured.err


def test_cli_fleet_inject_corrupted_file_error(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet inject returns 1 on corrupted file."""
    bad_file = tmp_path / "CORRUPTED.md"
    bad_file.write_text("<!-- SEED_BRAIN_GH_START: unclosed -->\n", encoding="utf-8")

    ret = main(["fleet", "inject", str(bad_file), "--block-id", "new-block"])
    assert ret == 1
    captured = capsys.readouterr()
    assert "Error:" in captured.err


def test_cli_fleet_verify(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fleet verify checks anchors, respecting --strict and --json flags."""
    valid_file = tmp_path / "VALID.md"
    valid_file.write_text(
        "# Valid\n<!-- SEED_BRAIN_GH_START: tag -->\nContent\n<!-- SEED_BRAIN_GH_END: tag -->\n",
        encoding="utf-8",
    )

    # 1. Clean verify
    ret_clean = main(["fleet", "verify", str(tmp_path)])
    assert ret_clean == 0
    captured_clean = capsys.readouterr()
    assert "All anchor blocks balanced and valid." in captured_clean.out

    # 2. Corrupted file added
    corrupt_file = tmp_path / "BAD.md"
    corrupt_file.write_text("<!-- SEED_BRAIN_GH_START: broken -->\nNo end tag\n", encoding="utf-8")

    # Non-strict mode exits 0
    ret_non_strict = main(["fleet", "verify", str(tmp_path)])
    assert ret_non_strict == 0
    captured_non_strict = capsys.readouterr()
    assert "FAIL:" in captured_non_strict.out
    assert "Corrupted: 1" in captured_non_strict.out

    # Strict mode exits 1
    ret_strict = main(["fleet", "verify", str(tmp_path), "--strict"])
    assert ret_strict == 1
    captured_strict = capsys.readouterr()
    assert "FAIL:" in captured_strict.out

    # JSON mode
    ret_json = main(["fleet", "verify", str(tmp_path), "--strict", "--json"])
    assert ret_json == 1
    captured_json = capsys.readouterr()
    report = json.loads(captured_json.out)
    assert report["total_files"] == 2
    assert report["valid_files"] == 1
    assert report["invalid_files"] == 1
    assert len(report["results"]) == 2


def test_cli_fleet_alias(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    """R5: darkos fl alias executes fleet commands."""
    ret = main(["fl", "status", "--root", str(tmp_path)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "DARKOS FLEET" in captured.out


def test_cli_fleet_unknown_action(capsys: pytest.CaptureFixture[str]) -> None:
    """R5: Unknown fleet action returns exit code 1."""
    cmd = FleetCommand()
    args = argparse.Namespace(fleet_action="invalid_action")
    ret = cmd.execute(args)
    assert ret == 1
    captured = capsys.readouterr()
    assert "Unknown fleet action" in captured.err


def test_fleet_sync_anti_poisoning_directional_boundary(tmp_path: Path) -> None:
    """Enforces that downstream repository cannot mutate upstream root intelligence."""
    # Create upstream Tier 10 Root Factory
    upstream_root = tmp_path / "factory_instructions"
    upstream_root.mkdir()
    (upstream_root / ".git").mkdir()
    (upstream_root / "planning").mkdir()
    (upstream_root / "planning" / "factory.config.json").write_text(
        json.dumps({"stratum_tier": 10, "name": "factory_instructions"}),
        encoding="utf-8",
    )
    (upstream_root / "scripts").mkdir()
    (upstream_root / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\nexit 0\n", encoding="utf-8")

    # Create downstream Tier 60 CLI tool
    downstream_node = tmp_path / "downstream_cli"
    downstream_node.mkdir()
    (downstream_node / ".git").mkdir()
    (downstream_node / "planning").mkdir()
    (downstream_node / "planning" / "factory.config.json").write_text(
        json.dumps({"stratum_tier": 60, "name": "downstream_cli"}),
        encoding="utf-8",
    )
    (downstream_node / "scripts").mkdir()
    (downstream_node / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/bash\n# untrusted\n", encoding="utf-8")

    upstream_fleet_node = FleetNode(
        name="factory_instructions",
        path=upstream_root,
        stratum_tier=PosetStratum.INFRASTRUCTURE,
    )
    downstream_fleet_node = FleetNode(
        name="downstream_cli",
        path=downstream_node,
        stratum_tier=PosetStratum.DEVELOPER_TOOLING,
    )

    # Attempting to sync from downstream Tier 60 into upstream Tier 10 MUST be blocked
    report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[upstream_fleet_node],
        source_factory_dir=downstream_node,
        enforce_directional_boundary=True,
    )
    assert len(report["errors"]) == 1
    assert "Anti-poisoning boundary violation" in report["errors"][0]
    assert report["nodes_synced"] == 0

    # Syncing from upstream Tier 10 down into downstream Tier 60 MUST succeed
    valid_report = FleetSynchronizer.sync_fleet(
        fleet_nodes=[downstream_fleet_node],
        source_factory_dir=upstream_root,
        enforce_directional_boundary=True,
    )
    assert len(valid_report["errors"]) == 0
    assert valid_report["nodes_synced"] == 1


def test_verify_file_anchors_code_fence_immunity(tmp_path: Path) -> None:
    """R4/Inv-TOPOLOGY-01: Anchors inside code blocks (``` or ~~~) are ignored."""
    md_file = tmp_path / "TUTORIAL.md"
    content = """# Tutorial
Here is how to write an anchor:
```markdown
<!-- SEED_BRAIN_GH_START: example-block -->
Unclosed example without end tag in a code fence
```
And in tildes:
~~~python
# <!-- SEED_BRAIN_GH_START: dangling -->
print("Hello")
~~~
All done!
"""
    md_file.write_text(content, encoding="utf-8")
    res = FleetSynchronizer.verify_file_anchors(md_file)
    assert res.valid is True
    assert len(res.errors) == 0
    assert len(res.blocks) == 0


def test_verify_file_anchors_inline_backtick_immunity(tmp_path: Path) -> None:
    """R4/Inv-TOPOLOGY-01: Anchors inside inline backtick spans are ignored."""
    md_file = tmp_path / "INLINE.md"
    content = """# Inline Spans
Refer to `<!-- SEED_BRAIN_GH_START: inline-marker -->` in text.
Also double backticks: ``<!-- SEED_BRAIN_GH_END: inline-marker -->``.
"""
    md_file.write_text(content, encoding="utf-8")
    res = FleetSynchronizer.verify_file_anchors(md_file)
    assert res.valid is True
    assert len(res.errors) == 0
    assert len(res.blocks) == 0


def test_verify_file_anchors_mixed_active_and_fenced(tmp_path: Path) -> None:
    """R4/Inv-TOPOLOGY-01: Active anchors are extracted while fenced/inline anchors are ignored."""
    md_file = tmp_path / "MIXED.md"
    content = """# Mixed Document

```markdown
<!-- SEED_BRAIN_GH_START: ignored-block -->
This should be completely ignored.
```

<!-- SEED_BRAIN_GH_START: active-block -->
Real content inside active block.
<!-- SEED_BRAIN_GH_END: active-block -->

See `<!-- SEED_BRAIN_GH_START: another-ignored -->` here.
"""
    md_file.write_text(content, encoding="utf-8")
    res = FleetSynchronizer.verify_file_anchors(md_file)
    assert res.valid is True
    assert len(res.errors) == 0
    assert len(res.blocks) == 1
    assert res.blocks[0].block_id == "active-block"
    assert res.blocks[0].content == "Real content inside active block."



