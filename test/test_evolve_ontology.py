"""Tests for Phase 68.3a Shared Ontology Evolution, M68 DSF-O Concepts & Gate Lock SHACL."""

from __future__ import annotations

import ast
import json
import os
from pathlib import Path
import shutil
import pytest

from darkos.evolve.models import EvolutionProposal
from darkos.evolve.ontology_evolver import (
    EVOLUTION_PROPOSALS_DIR,
    OntologyEvolver,
    _sanitize_literal,
    _split_statements,
)
from darkos.ontology.ontology_reasoner import OntologyReasoner

DSFO_CANONICAL = Path("ontology/tier3_dsf_o.ttl")
SHACL_CANONICAL = Path("ontology/shapes/gate_lock.shacl.ttl")
EVOLVER_SOURCE = Path("src/darkos/evolve/ontology_evolver.py")


def _copy_dsfo(tmp_path: Path) -> Path:
    dest = tmp_path / "tier3_dsf_o.ttl"
    shutil.copyfile(DSFO_CANONICAL, dest)
    return dest


def test_m68_dsfo_classes_and_bidirectional_properties():
    """Verify M68 DSF-O additions are BFO/CCO-grounded and DL-consistent."""
    reasoner = OntologyReasoner()
    reasoner.load_normative_corpus()
    dsfo_text = DSFO_CANONICAL.read_text(encoding="utf-8")
    reasoner.parse_turtle(dsfo_text)

    res = reasoner.check_consistency()
    assert res.is_consistent is True
    assert res.unsatisfiable_classes == []

    assert reasoner.is_subclass_of("dsfo:AdaptivePolicy", "cco:DirectiveInformationContentEntity")
    assert reasoner.is_subclass_of("dsfo:EvolutionProposal", "cco:DesignativeInformationContentEntity")
    assert reasoner.is_subclass_of("dsfo:ImmutableGateLock", "cco:DirectiveInformationContentEntity")
    assert reasoner.is_subclass_of("dsfo:AdaptivePolicy", "bfo:0000031")
    assert reasoner.is_subclass_of("dsfo:EvolutionProposal", "bfo:0000031")
    assert reasoner.is_subclass_of("dsfo:ImmutableGateLock", "bfo:0000031")

    classes, props = OntologyEvolver.extract_defined_terms(dsfo_text)
    assert {"dsfo:AdaptivePolicy", "dsfo:EvolutionProposal", "dsfo:ImmutableGateLock"} <= classes
    assert {"dsfo:governedByPolicy", "dsfo:governsExecution"} <= props
    assert "owl:inverseOf dsfo:governsExecution" in dsfo_text
    assert "owl:inverseOf dsfo:governedByPolicy" in dsfo_text
    assert "rdfs:domain dsfo:WaveTaskExecution" in dsfo_text
    assert "rdfs:range dsfo:AdaptivePolicy" in dsfo_text


def test_gate_lock_shacl_shapes_canonical():
    """Verify gate_lock.shacl.ttl defines canonical SHACL NodeShapes and constraints."""
    assert SHACL_CANONICAL.is_file()
    ttl = SHACL_CANONICAL.read_text(encoding="utf-8")
    for token in (
        "@prefix sh: <http://www.w3.org/ns/shacl#> .",
        "dsfo:ImmutableGateLockShape a sh:NodeShape",
        "sh:targetClass dsfo:ImmutableGateLock",
        "dsfo:EvolutionProposalShape a sh:NodeShape",
        "sh:targetClass dsfo:EvolutionProposal",
        "sh:property [",
        "sh:minCount 1",
        "sh:datatype xsd:string",
        "sh:datatype xsd:dateTime",
        "sh:datatype xsd:integer",
    ):
        assert token in ttl


def test_extract_product_lessons_grounding_and_min_occurrences(tmp_path: Path):
    """Verify multi-repo extraction, BFO/CCO fallback, existing-term exclusion, and thresholds."""
    repo_a = tmp_path / "repo_a"
    repo_b = tmp_path / "repo_b"
    (repo_a / "ontology").mkdir(parents=True)
    (repo_b / "ontology").mkdir(parents=True)

    (repo_a / "ontology" / "product_domain.ttl").write_text(
        '@prefix prod: <https://example.org/prod#> .\n'
        'prod:BuildCacheArtifact a owl:Class ;\n'
        '    rdfs:subClassOf cco:Artifact ;\n'
        '    rdfs:label "Build Cache Artifact" ;\n'
        '    rdfs:comment "Persistent build cache directory." .\n'
        'prod:OnlyInRepoA a owl:Class ;\n'
        '    rdfs:subClassOf prod:UnknownLocalParent ;\n'
        '    rdfs:label "Only In Repo A" .\n'
        'prod:CodeRepository a owl:Class ;\n'
        '    rdfs:subClassOf cco:Artifact ;\n'
        '    rdfs:label "Already Exists In DSFO" .\n',
        encoding="utf-8",
    )
    (repo_b / "ontology" / "component_schema.ttl").write_text(
        '@prefix comp: <https://example.org/comp#> .\n'
        'comp:BuildCacheArtifact a owl:Class ;\n'
        '    rdfs:subClassOf cco:Artifact ;\n'
        '    rdfs:label "Build Cache Artifact" .\n',
        encoding="utf-8",
    )

    evolver = OntologyEvolver()
    all_props = evolver.extract_product_lessons([repo_a, repo_b], DSFO_CANONICAL, min_occurrences=1)
    by_id = {p.proposal_id: p for p in all_props}
    assert set(by_id.keys()) == {"onto-class-BuildCacheArtifact", "onto-class-OnlyInRepoA"}
    assert "rdfs:subClassOf cco:Artifact" in by_id["onto-class-BuildCacheArtifact"].content
    assert "rdfs:subClassOf cco:InformationContentEntity" in by_id["onto-class-OnlyInRepoA"].content
    assert by_id["onto-class-BuildCacheArtifact"].kind == "ontology_class"
    assert by_id["onto-class-BuildCacheArtifact"].metadata["occurrences"] == 2

    promoted = evolver.extract_product_lessons([repo_a, repo_b], DSFO_CANONICAL, min_occurrences=2)
    assert [p.proposal_id for p in promoted] == ["onto-class-BuildCacheArtifact"]


def test_validate_proposal_accepts_valid_class_and_inverse_property_pair():
    """Verify valid additive class and symmetric ObjectProperty pair pass validation."""
    evolver = OntologyEvolver()
    class_prop = EvolutionProposal(
        proposal_id="onto-class-BuildCacheArtifact",
        kind="ontology_class",
        title="Add BuildCacheArtifact",
        target_path=str(DSFO_CANONICAL),
        content=(
            'dsfo:BuildCacheArtifact a owl:Class ;\n'
            '    rdfs:subClassOf cco:Artifact ;\n'
            '    rdfs:label "Build Cache Artifact" ;\n'
            '    rdfs:comment "Cached compilation artifacts." .'
        ),
        rationale="Observed across 2 repos.",
    )
    ok, errs = evolver.validate_proposal(class_prop, DSFO_CANONICAL)
    assert ok is True and errs == []

    pair_prop = EvolutionProposal(
        proposal_id="onto-prop-caches",
        kind="ontology_property",
        title="Add caches/cachedBy pair",
        target_path=str(DSFO_CANONICAL),
        content=(
            'dsfo:cachesArtifact a owl:ObjectProperty ;\n'
            '    rdfs:domain dsfo:CodeRepository ;\n'
            '    rdfs:range dsfo:SourceFile ;\n'
            '    owl:inverseOf dsfo:cachedByRepository .\n\n'
            'dsfo:cachedByRepository a owl:ObjectProperty ;\n'
            '    rdfs:domain dsfo:SourceFile ;\n'
            '    rdfs:range dsfo:CodeRepository ;\n'
            '    owl:inverseOf dsfo:cachesArtifact .'
        ),
        rationale="Bidirectional relation.",
    )
    ok_pair, errs_pair = evolver.validate_proposal(pair_prop, DSFO_CANONICAL)
    assert ok_pair is True and errs_pair == []


def test_validate_proposal_rejects_monotonicity_inverse_disjoint_and_cycle():
    """Verify fail-closed rejection of Standard 23, inverse, disjoint, and cycle violations."""
    evolver = OntologyEvolver()

    redefine = EvolutionProposal(
        proposal_id="bad-redef",
        kind="ontology_class",
        title="Redefine existing",
        target_path=str(DSFO_CANONICAL),
        content='dsfo:CodeRepository a owl:Class ;\n    rdfs:subClassOf cco:Artifact .',
        rationale="Conflicts with Standard 23.",
    )
    ok, errs = evolver.validate_proposal(redefine, DSFO_CANONICAL)
    assert ok is False and any("monotonicity" in e.lower() for e in errs)

    missing_inv = EvolutionProposal(
        proposal_id="bad-prop",
        kind="ontology_property",
        title="Missing inverse",
        target_path=str(DSFO_CANONICAL),
        content='dsfo:orphanLink a owl:ObjectProperty ;\n    rdfs:domain dsfo:SourceFile .',
        rationale="No inverse.",
    )
    ok, errs = evolver.validate_proposal(missing_inv, DSFO_CANONICAL)
    assert ok is False and any("inverseof" in e.lower() for e in errs)

    disjoint = EvolutionProposal(
        proposal_id="bad-disjoint",
        kind="ontology_class",
        title="Disjoint collapse",
        target_path=str(DSFO_CANONICAL),
        content=(
            'dsfo:ParadoxEntity a owl:Class ;\n'
            '    rdfs:subClassOf bfo:0000040 ;\n'
            '    rdfs:subClassOf bfo:0000015 .'
        ),
        rationale="Continuant + Occurrent collapse.",
    )
    ok, errs = evolver.validate_proposal(disjoint, DSFO_CANONICAL)
    assert ok is False and any("ParadoxEntity" in e for e in errs)

    cycle = EvolutionProposal(
        proposal_id="bad-cycle",
        kind="ontology_class",
        title="Inheritance cycle",
        target_path=str(DSFO_CANONICAL),
        content=(
            'dsfo:CycleAlpha a owl:Class ;\n    rdfs:subClassOf dsfo:CycleBeta .\n'
            'dsfo:CycleBeta a owl:Class ;\n    rdfs:subClassOf dsfo:CycleAlpha .'
        ),
        rationale="Circular subclassing.",
    )
    ok, errs = evolver.validate_proposal(cycle, DSFO_CANONICAL)
    assert ok is False and any("cycle" in e.lower() for e in errs)


def test_stage_and_apply_proposal_atomic_and_rollback(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Verify staging leaves DSF-O untouched, apply appends atomically, and rollback works."""
    dsfo_copy = _copy_dsfo(tmp_path)
    original_text = dsfo_copy.read_text(encoding="utf-8")
    evolver = OntologyEvolver()

    proposal = EvolutionProposal(
        proposal_id="onto-class-TelemetrySnapshot",
        kind="ontology_class",
        title="Promote dsfo:TelemetrySnapshot",
        target_path=str(dsfo_copy),
        content=(
            'dsfo:TelemetrySnapshot a owl:Class ;\n'
            '    rdfs:subClassOf cco:DescriptiveInformationContentEntity ;\n'
            '    rdfs:label "Telemetry Snapshot" ;\n'
            '    rdfs:comment "Point-in-time factory execution metrics." .'
        ),
        rationale="Observed in 2 repos.",
    )

    manifest_path = evolver.stage_proposals(tmp_path, [proposal])
    assert manifest_path == tmp_path / EVOLUTION_PROPOSALS_DIR / "ontology_proposals.json"
    preview_path = manifest_path.parent / "proposed_dsfo_additions.ttl"
    assert manifest_path.is_file() and preview_path.is_file()
    assert dsfo_copy.read_text(encoding="utf-8") == original_text
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["count"] == 1 and manifest["proposals"][0]["proposal_id"] == proposal.proposal_id
    assert "dsfo:TelemetrySnapshot a owl:Class" in preview_path.read_text(encoding="utf-8")

    # Reject invalid proposal without modifying file
    bad = EvolutionProposal("bad", "ontology_class", "Empty", str(dsfo_copy), "", "empty")
    with pytest.raises(ValueError, match="Invalid ontology evolution proposal"):
        evolver.apply_proposal(dsfo_copy, bad)
    assert dsfo_copy.read_text(encoding="utf-8") == original_text

    # Simulate OSError during atomic replace -> temp cleaned & file untouched
    def _boom(_src: Path, _dst: Path) -> None:
        raise OSError("simulated disk error")

    monkeypatch.setattr(os, "replace", _boom)
    with pytest.raises(OSError, match="simulated disk error"):
        evolver.apply_proposal(dsfo_copy, proposal)
    assert dsfo_copy.read_text(encoding="utf-8") == original_text
    assert list(tmp_path.glob(".dsfo_*.tmp")) == []

    # Real apply succeeds atomically and preserves original file permissions
    monkeypatch.undo()
    os.chmod(dsfo_copy, 0o644)
    applied = evolver.apply_proposal(dsfo_copy, proposal)
    assert applied.status == "applied"
    assert (dsfo_copy.stat().st_mode & 0o777) == 0o644
    updated_text = dsfo_copy.read_text(encoding="utf-8")
    assert updated_text.startswith(original_text.rstrip())
    assert "dsfo:TelemetrySnapshot a owl:Class" in updated_text


def test_fail_closed_validation_escaping_and_unreadable_resilience(tmp_path: Path, caplog: pytest.LogCaptureFixture):
    """Regression: fail-closed Turtle validation, literal escaping/splitting, and unreadable file resilience."""
    evolver = OntologyEvolver()
    for pid, ttl in (
        ("rdftype", 'dsfo:SneakyClass rdf:type owl:Class ;\n    rdfs:subClassOf cco:Artifact .'),
        ("mutate-existing", "dsfo:CodeRepository rdfs:subClassOf bfo:0000015 ."),
        ("comment-only", "# only a comment\n@prefix dsfo: <https://darkos.org/ontology/dsfo#> ."),
        ("garbage", "not valid turtle at all"),
        ("unclosed-lit", 'dsfo:Broken a owl:Class ; rdfs:label "unclosed .'),
    ):
        ok, errs = evolver.validate_proposal(EvolutionProposal(pid, "ontology_class", pid, str(DSFO_CANONICAL), ttl, "r"), DSFO_CANONICAL)
        assert ok is False and errs, f"Expected fail-closed rejection for {pid}"

    assert _sanitize_literal('a\\b "c"\n\t\r') == 'a\\\\b \\"c\\"\\n\\t\\r'
    stmts = _split_statements(
        'dsfo:Esc a owl:Class ; rdfs:label "v1 \\"x. y\\" \\\\" ; rdfs:comment """line 1.\nstill . here""" .'
    )
    assert len(stmts) == 1 and '"""line 1. still . here"""' in stmts[0]

    bad_repo, good_repo = tmp_path / "bad_repo", tmp_path / "good_repo"
    (bad_repo / "ontology").mkdir(parents=True)
    (good_repo / "ontology").mkdir(parents=True)
    (bad_repo / "ontology" / "product_domain.ttl").write_bytes(b"\xff\xfe\x00invalid-utf8")
    (good_repo / "ontology" / "product_domain.ttl").write_text(
        'prod:SurvivingConcept a owl:Class ; rdfs:subClassOf cco:Artifact ; rdfs:label "Esc \\"Name\\"" .',
        encoding="utf-8",
    )
    with caplog.at_level("WARNING"):
        props = evolver.extract_product_lessons([bad_repo, good_repo], DSFO_CANONICAL)
    assert [p.proposal_id for p in props] == ["onto-class-SurvivingConcept"]
    assert 'rdfs:label "Esc \\"Name\\""' in props[0].content
    assert any("Skipping unreadable ontology file" in r.message for r in caplog.records)


def test_evolver_module_invariants():
    """Assert <= 245 LOC, no forbidden imports, and no broad except Exception blocks."""
    source = EVOLVER_SOURCE.read_text(encoding="utf-8")
    loc = len(source.splitlines())
    assert loc <= 245, f"ontology_evolver.py exceeds 245 LOC budget: {loc}"

    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            assert not node.module.startswith(("darkos.commands", "darkos.cli", "darkos.daemon"))
        if isinstance(node, ast.ExceptHandler):
            if node.type is None:
                pytest.fail("Bare except block prohibited")
            if isinstance(node.type, ast.Name) and node.type.id == "Exception":
                pytest.fail("Broad except Exception block prohibited")
