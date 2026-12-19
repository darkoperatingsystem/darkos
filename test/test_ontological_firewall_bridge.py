"""
Tests for DarkOS Ontological Firewall Bridge and CLI Integration (Standard 17, 37).
"""

import json
from pathlib import Path
import tempfile
import pytest

from darkos.ontology.ontology import OntoFireBridge
from darkos.commands.ontology import OntologyCommand
import argparse


@pytest.mark.native("ontofire")
def test_ontofire_binary_discovery():
    bin_path = OntoFireBridge.get_ontofire_binary()
    assert bin_path is not None
    assert bin_path.is_file()


@pytest.mark.native("ontofire")
def test_ontofire_shapes_and_ontologies_dir():
    shapes_dir = OntoFireBridge.get_shapes_dir()
    assert shapes_dir is not None
    assert shapes_dir.is_dir()
    assert (shapes_dir / "intent.shacl.ttl").is_file()

    onto_dir = OntoFireBridge.get_ontologies_dir()
    assert onto_dir is not None
    assert onto_dir.is_dir()


@pytest.mark.native("ontofire")
def test_validate_payload_dict_valid():
    valid_payload = {
        "@type": "dsf:FactoryIntent",
        "dsf:name": "Firewall Integration Verification",
        "dsf:tier": 48,
    }
    report = OntoFireBridge.validate_payload(
        valid_payload,
        shape_path="intent.shacl.ttl",
    )
    assert report["is_valid"] is True
    assert report["violations_count"] == 0
    assert report["skipped"] is False


@pytest.mark.native("ontofire")
def test_validate_payload_dict_invalid():
    invalid_payload = {
        "@type": "dsf:FactoryIntent",
        "illegal_attribute": "unauthorized_data",
    }
    report = OntoFireBridge.validate_payload(
        invalid_payload,
        shape_path="intent.shacl.ttl",
    )
    assert report["is_valid"] is False
    assert report["violations_count"] > 0
    assert any("illegal_attribute" in v.get("claim", "") or "dsf#name" in v.get("claim", "") for v in report["violations"])


def test_validate_payload_fails_closed_when_binary_missing(monkeypatch):
    """A missing ontofire binary must reject, never bypass, the firewall gate."""
    monkeypatch.setattr(OntoFireBridge, "get_ontofire_binary", lambda: None)
    report = OntoFireBridge.validate_payload({"test": 123})
    assert report["is_valid"] is False
    assert report["skipped"] is False
    assert "ONTOFIRE_BIN" in report["violations"][0]["claim"]


def test_cli_ontology_firewall_fails_closed_when_binary_missing(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(OntoFireBridge, "get_ontofire_binary", lambda: None)
    target = tmp_path / "p.json"
    target.write_text("{}", encoding="utf-8")
    args = argparse.Namespace(
        ontology_action="firewall", target=str(target), shape=None, ontology=None,
        repair=False, in_place=False, fail_on_warning=False, json=False,
    )
    assert OntologyCommand().execute(args) == 1
    err = capsys.readouterr().err
    assert "REJECTED" in err and "ONTOFIRE_BIN" in err


@pytest.mark.native("ontofire")
def test_repair_payload_dry_run():
    invalid_payload = {
        "@type": "dsf:FactoryIntent",
        "dsf:name": "Repairable Intent",
        "dsf:tier": 48,
        "unknown_key": "val",
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(invalid_payload, f)
        temp_path = f.name

    try:
        repair_res = OntoFireBridge.repair_payload(
            temp_path,
            in_place=False,
            shape_path="intent.shacl.ttl",
        )
        assert repair_res["success"] is True
        assert "SEMANTIC AUTO-REPAIR" in repair_res.get("output", "")
    finally:
        Path(temp_path).unlink(missing_ok=True)


@pytest.mark.native("ontofire")
def test_cli_ontology_firewall_valid(capsys):
    valid_payload = {
        "@type": "dsf:FactoryIntent",
        "dsf:name": "CLI Gate Test",
        "dsf:tier": 48,
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(valid_payload, f)
        temp_path = f.name

    try:
        cmd = OntologyCommand()
        args = argparse.Namespace(
            ontology_action="firewall",
            target=temp_path,
            shape="intent.shacl.ttl",
            ontology=None,
            repair=False,
            in_place=False,
            fail_on_warning=False,
            json=False,
        )
        rc = cmd.execute(args)
        assert rc == 0
        captured = capsys.readouterr()
        assert "CONFORMS" in captured.out
    finally:
        Path(temp_path).unlink(missing_ok=True)


def test_cli_ontology_firewall_invalid(capsys):
    invalid_payload = {
        "@type": "dsf:FactoryIntent",
        "bad_prop": 1,
    }
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as f:
        json.dump(invalid_payload, f)
        temp_path = f.name

    try:
        cmd = OntologyCommand()
        args = argparse.Namespace(
            ontology_action="firewall",
            target=temp_path,
            shape="intent.shacl.ttl",
            ontology=None,
            repair=False,
            in_place=False,
            fail_on_warning=False,
            json=False,
        )
        rc = cmd.execute(args)
        assert rc == 1
        captured = capsys.readouterr()
        assert "REJECTED" in captured.err
    finally:
        Path(temp_path).unlink(missing_ok=True)
