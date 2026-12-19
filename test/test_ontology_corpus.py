"""
Unit & Integration Tests for Normative Realist Ontology Corpus Ingestion (Phase 54.1).
Validates ISO/IEC 21838-2 BFO 2020 and 11-module CCO schemas, security path jail, and CLI.
"""

import json
from pathlib import Path
import pytest
from unittest.mock import patch

from darkos.ontology.ontology_corpus import (
    CorpusIntegrityError,
    CorpusModule,
    CorpusSecurityError,
    NormativeCorpusLoader,
)
from darkos.cli import main


@pytest.fixture
def loader() -> NormativeCorpusLoader:
    """Fixture providing a configured NormativeCorpusLoader."""
    return NormativeCorpusLoader()


def test_discover_modules_count(loader: NormativeCorpusLoader):
    """Verify that all 12 normative modules are discovered in catalog."""
    modules = loader.discover_modules()
    assert len(modules) == 12
    module_names = {m.name for m in modules}
    assert "bfo_2020" in module_names
    assert "AgentOntology" in module_names
    assert "InformationEntityOntology" in module_names
    assert "ArtifactOntology" in module_names
    assert "QualityOntology" in module_names
    assert "EventOntology" in module_names
    assert "TemporalOntology" in module_names
    assert "GeospatialOntology" in module_names
    assert "UnitsOfMeasureOntology" in module_names
    assert "CurrencyOntology" in module_names
    assert "ExtendedRelationOntology" in module_names
    assert "MidLevelOntology" in module_names


def test_verify_integrity_passes(loader: NormativeCorpusLoader):
    """Verify that all vendored modules match their manifest cryptographic checksums."""
    status = loader.verify_integrity()
    assert len(status) == 12
    assert all(status.values()) is True


def test_load_module_success(loader: NormativeCorpusLoader):
    """Verify loading module raw content and assert canonical axioms exist."""
    content_bfo = loader.load_module("bfo_2020")
    assert "ISO/IEC 21838-2:2021" in content_bfo
    assert "bfo:Continuant" in content_bfo or "bfo:0000002" in content_bfo

    content_cco = loader.load_module("AgentOntology")
    assert "Common Core Ontologies: Agent Ontology" in content_cco
    assert "cco:Agent" in content_cco


def test_path_jail_security_rejection(loader: NormativeCorpusLoader):
    """Verify path traversal attacks outside the normative jail fail closed (Inv-Corpus-01)."""
    with pytest.raises(CorpusSecurityError):
        loader._resolve_safe_path("../pyproject.toml")

    with pytest.raises(CorpusSecurityError):
        loader._resolve_safe_path("../../etc/passwd")

    with pytest.raises(CorpusSecurityError):
        loader._resolve_safe_path("/absolute/path/escape")


def test_checksum_mismatch_fails_closed(tmp_path: Path):
    """Verify that corrupted or tampered module content raises CorpusIntegrityError (Inv-Corpus-03)."""
    # Create fake corrupted corpus directory
    corrupt_dir = tmp_path / "corrupt_corpus"
    corrupt_dir.mkdir()

    manifest_data = {
        "version": "1.0.0",
        "total_modules": 1,
        "modules": [
            {
                "name": "TamperedModule",
                "file": "TamperedModule.ttl",
                "iri": "urn:test:tampered",
                "sha256": "0000000000000000000000000000000000000000000000000000000000000000",
                "classes": 1,
                "object_properties": 0,
                "datatype_properties": 0,
                "size_bytes": 42,
            }
        ],
    }
    (corrupt_dir / "manifest.json").write_text(json.dumps(manifest_data), encoding="utf-8")
    (corrupt_dir / "TamperedModule.ttl").write_text("corrupted content", encoding="utf-8")

    corrupt_loader = NormativeCorpusLoader(corpus_dir=corrupt_dir)
    integrity = corrupt_loader.verify_integrity()
    assert integrity["TamperedModule"] is False

    with pytest.raises(CorpusIntegrityError):
        corrupt_loader.load_module("TamperedModule")


def test_prefix_resolution(loader: NormativeCorpusLoader):
    """Verify standard semantic prefix resolution."""
    assert loader.resolve_prefix("bfo") == "http://purl.obolibrary.org/obo/BFO_"
    assert loader.resolve_prefix("cco") == "http://www.ontologyrepository.com/CommonCoreOntologies/"
    assert loader.resolve_prefix("ro") == "http://purl.obolibrary.org/obo/RO_"
    assert loader.resolve_prefix("owl") == "http://www.w3.org/2002/07/owl#"
    assert loader.resolve_prefix("unknown") is None


def test_cli_corpus_list(capsys):
    """Verify 'darkos ontology corpus list --json' command output."""
    with patch("sys.argv", ["darkos", "ontology", "corpus", "list", "--json"]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["total_modules"] == 12


def test_cli_corpus_verify(capsys):
    """Verify 'darkos ontology corpus verify --json' command output."""
    with patch("sys.argv", ["darkos", "ontology", "corpus", "verify", "--json"]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["verified"] is True
        assert len(data["modules"]) == 12


def test_cli_corpus_inspect(capsys):
    """Verify 'darkos ontology corpus inspect bfo_2020 --json' command output."""
    with patch("sys.argv", ["darkos", "ontology", "corpus", "inspect", "bfo_2020", "--json"]):
        ret = main()
        assert ret == 0
        captured = capsys.readouterr()
        data = json.loads(captured.out)
        assert data["module"] == "bfo_2020"
        assert "metadata" in data
        assert data["metadata"]["classes"] == 16
