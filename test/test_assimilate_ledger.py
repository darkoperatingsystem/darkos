"""Unit tests for Stage 5 Assimilation Ledger and RDF Turtle emitter."""

import json
from pathlib import Path
import pytest

from darkos.assimilate.ledger import AssimilationLedger, LedgerEntry, VALID_STATUSES
from darkos.ontology.ontology_graph import DSFO, Literal, RDF, TypedRDFGraph


def _sample_entries() -> list[LedgerEntry]:
    return [
        LedgerEntry(
            repo="bsommers/example-tool",
            status="assimilated",
            head_sha="abc1234",
            pushed_at="2026-11-17T20:00:00Z",
            distinctiveness_score=0.84,
            substrate_role="dsfo:SemanticContextProviderRole",
            branch="factory/assimilate-example-tool",
            commit_sha="def5678",
            updated_at="2026-11-18T03:45:00Z",
            reason="Provided reusable AST dependency grapher",
        ),
        LedgerEntry(
            repo="bsommers/old-scratch",
            status="rejected",
            head_sha="111aaaa",
            pushed_at="2026-01-01T00:00:00Z",
            distinctiveness_score=0.12,
            updated_at="2026-11-18T03:46:00Z",
            reason="Missing license",
        ),
        LedgerEntry(
            repo="bsommers/dup-tool",
            status="redundant",
            head_sha="222bbbb",
            pushed_at="2026-05-01T00:00:00Z",
            distinctiveness_score=0.25,
            updated_at="2026-11-18T03:47:00Z",
            reason="Duplicates existing darkos module",
        ),
        LedgerEntry(
            repo="bsommers/later-tool",
            status="deferred",
            head_sha="333cccc",
            pushed_at="2026-10-01T00:00:00Z",
            distinctiveness_score=0.55,
            substrate_role="dsfo:SecurityVerifierRole",
            updated_at="2026-11-18T03:48:00Z",
            reason="Needs tests",
        ),
    ]


def test_ledger_idempotent_read_write(tmp_path: Path) -> None:
    ledger_file = tmp_path / "planning" / "assimilation_ledger.json"
    ledger = AssimilationLedger(ledger_file)
    for entry in _sample_entries():
        ledger.upsert(entry)

    saved_path = ledger.save()
    assert saved_path == ledger_file
    first_bytes = ledger_file.read_text(encoding="utf-8")

    payload = json.loads(first_bytes)
    assert payload["version"] == "1.0"
    assert set(payload["entries"]) == {
        "bsommers/example-tool",
        "bsommers/old-scratch",
        "bsommers/dup-tool",
        "bsommers/later-tool",
    }

    reloaded = AssimilationLedger(ledger_file)
    assert reloaded.get("bsommers/example-tool") == _sample_entries()[0]
    reloaded.load()
    reloaded.save()
    assert ledger_file.read_text(encoding="utf-8") == first_bytes


def test_should_skip_for_rejected_and_redundant(tmp_path: Path) -> None:
    ledger = AssimilationLedger(tmp_path / "planning" / "assimilation_ledger.json")
    for entry in _sample_entries():
        ledger.upsert(entry)

    assert ledger.should_skip("bsommers/old-scratch", "2026-01-01T00:00:00Z", "111aaaa") is True
    assert ledger.should_skip("bsommers/old-scratch", "2026-01-01T00:00:00Z") is True
    assert ledger.should_skip("bsommers/old-scratch", "", "111aaaa") is True
    assert ledger.should_skip("bsommers/old-scratch", "2026-01-02T00:00:00Z", "111aaaa") is False
    assert ledger.should_skip("bsommers/old-scratch", "2026-01-01T00:00:00Z", "999zzzz") is False

    assert ledger.should_skip("bsommers/dup-tool", "2026-05-01T00:00:00Z", "222bbbb") is True
    assert ledger.should_skip("bsommers/dup-tool", "2026-05-02T00:00:00Z", "222bbbb") is False

    assert ledger.should_skip("bsommers/example-tool", "2026-11-17T20:00:00Z", "abc1234") is False
    assert ledger.should_skip("bsommers/later-tool", "2026-10-01T00:00:00Z", "333cccc") is False
    assert ledger.should_skip("bsommers/unknown", "2026-11-17T20:00:00Z", "abc1234") is False


def test_filter_by_status_and_validation(tmp_path: Path) -> None:
    assert VALID_STATUSES == ("assimilated", "deferred", "rejected", "redundant")
    ledger = AssimilationLedger(tmp_path / "planning" / "assimilation_ledger.json")
    for entry in _sample_entries():
        ledger.upsert(entry)

    assert len(ledger.filter_by_status()) == 4
    assert [e.repo for e in ledger.filter_by_status("assimilated")] == ["bsommers/example-tool"]
    assert [e.repo for e in ledger.filter_by_status("deferred")] == ["bsommers/later-tool"]
    assert [e.repo for e in ledger.filter_by_status("rejected")] == ["bsommers/old-scratch"]
    assert [e.repo for e in ledger.filter_by_status("redundant")] == ["bsommers/dup-tool"]

    with pytest.raises(ValueError):
        ledger.filter_by_status("unknown")
    with pytest.raises(ValueError):
        LedgerEntry(repo="bsommers/bad", status="invalid")


def test_emit_turtle_valid_syntax_and_triples(tmp_path: Path) -> None:
    ledger = AssimilationLedger(tmp_path / "planning" / "assimilation_ledger.json")
    for entry in _sample_entries():
        ledger.upsert(entry)

    ttl_path = tmp_path / "ontology" / "assimilated.ttl"
    written = ledger.emit_turtle(ttl_path)
    assert written == ttl_path
    ttl_text = ttl_path.read_text(encoding="utf-8")

    assert "dsfo:AssimilatedArtifact" in ttl_text
    assert "dsfo:originatesFromRepo" in ttl_text
    assert "dsfo:hasDisposition" in ttl_text
    assert "dsfo:realizesRole" in ttl_text
    assert "dsfo:verifiedAtCommit" in ttl_text

    parsed = TypedRDFGraph()
    parsed.parse_turtle(ttl_text)
    artifacts = list(parsed.triples((None, RDF.type, DSFO.AssimilatedArtifact)))
    assert len(artifacts) == 4

    example_subj = DSFO["artifact_bsommers_example-tool"]
    assert (example_subj, DSFO.originatesFromRepo, Literal("bsommers/example-tool")) in parsed
    assert (example_subj, DSFO.hasDisposition, Literal("assimilated")) in parsed
    assert (example_subj, DSFO.realizesRole, DSFO.SemanticContextProviderRole) in parsed
    assert (example_subj, DSFO.verifiedAtCommit, Literal("def5678")) in parsed

    # Optional pyoxigraph strict Turtle parser check when available
    store = parsed.to_oxigraph()
    if store is not None:
        assert len(list(store)) == len(parsed)

    # Empty ledger emits valid parseable Turtle header
    empty_ttl = tmp_path / "ontology" / "empty.ttl"
    AssimilationLedger(tmp_path / "planning" / "missing.json").emit_turtle(empty_ttl)
    empty_graph = TypedRDFGraph()
    empty_graph.parse_turtle(empty_ttl.read_text(encoding="utf-8"))
    assert len(empty_graph) == 0
