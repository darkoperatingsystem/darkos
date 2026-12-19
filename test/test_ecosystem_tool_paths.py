"""
Tool and fleet lookups follow DARKOS_ECOSYSTEM_ROOT, never one machine's home directory.
"""

from pathlib import Path

import pytest

from darkos.ontology.ontology import OntoFireBridge, OntologySpider
from darkos.ingest.pipeline import FleetPipeline
from darkos.ingest.quarantine import QuarantineWorkspace

# Exercises the real binary lookups against fake binaries in a temp ecosystem.
pytestmark = pytest.mark.tool_lookup


def _executable(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\n")
    path.chmod(0o755)
    return path


@pytest.fixture
def ecosystem(tmp_path, monkeypatch):
    """An empty ecosystem root, with PATH, HOME and the tool overrides pointing nowhere real."""
    root = tmp_path / "eco"
    root.mkdir()
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(root))
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("PATH", str(tmp_path / "empty-bin"))
    monkeypatch.chdir(tmp_path)
    for var in ("ONTOFIRE_BIN", "ONTOFIRE_SHAPES_DIR", "ONTOFIRE_ONTOLOGY_DIR", "ONTOLOGIC_BIN"):
        monkeypatch.delenv(var, raising=False)
    return root


def test_ontofire_found_in_the_ecosystem_checkout(ecosystem):
    firewall = ecosystem / "ontologies-semantics" / "ontological-firewall"
    binary = _executable(firewall / "target" / "release" / "ontofire")
    (firewall / "shapes").mkdir()
    (firewall / "ontologies").mkdir()

    assert OntoFireBridge.get_ontofire_binary() == binary.resolve()
    assert OntoFireBridge.get_shapes_dir() == (firewall / "shapes").resolve()
    assert OntoFireBridge.get_ontologies_dir() == (firewall / "ontologies").resolve()


def test_ontofire_missing_when_the_ecosystem_has_no_checkout(ecosystem):
    assert OntoFireBridge.get_ontofire_binary() is None
    assert OntoFireBridge.get_shapes_dir() is None


def test_ontologic_picks_the_newest_dist_build(ecosystem):
    dist = ecosystem / "ontologies-semantics" / "OntoLogic" / "dist"
    for version in ("1.2.0", "1.9.1", "1.10.0"):
        _executable(dist / f"ontologic-v{version}-linux-x86_64" / "bin" / "ontologic")

    assert OntologySpider.get_ontologic_binary() == dist / "ontologic-v1.10.0-linux-x86_64" / "bin" / "ontologic"


def test_ontologic_bin_override_wins(ecosystem, tmp_path, monkeypatch):
    _executable(ecosystem / "ontologies-semantics" / "OntoLogic" / "dist" / "ontologic-v1.3.0-linux-x86_64" / "bin" / "ontologic")
    override = _executable(tmp_path / "custom" / "ontologic")
    monkeypatch.setenv("ONTOLOGIC_BIN", str(override))

    assert OntologySpider.get_ontologic_binary() == override


def test_ontologic_missing_when_nothing_is_installed(ecosystem):
    assert OntologySpider.get_ontologic_binary() is None


def test_fleet_pipeline_defaults_to_the_ecosystem_root(ecosystem, tmp_path):
    pipeline = FleetPipeline(quarantine=QuarantineWorkspace(tmp_path / "quarantine"))
    assert pipeline.ecosystem_dir == ecosystem
