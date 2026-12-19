"""Table-driven provider-ID normalization (ARCHITECTURE_REVIEW_2026-11-07 P2.4)."""

import json

import pytest

from darkos.control.substrate_registry import (
    _DEFAULT_ROLE_BINDINGS,
    SubstrateRegistry,
    SubstrateRole,
    normalize_provider_id,
)


@pytest.fixture
def isolated_registry(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(tmp_path / "eco"))
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    SubstrateRegistry.reset()
    yield tmp_path
    SubstrateRegistry.reset()


def test_legacy_keys_normalize_to_canonical_ids():
    assert normalize_provider_id("CLIF2ONTOLOGIC") == "clif2OntoLogic"
    assert normalize_provider_id("postoffice") == "PostOffice"
    assert normalize_provider_id("reading_list") == "reading-list"


def test_unknown_id_returned_unchanged():
    assert normalize_provider_id("no-such-provider") == "no-such-provider"
    assert normalize_provider_id("Mixed_Case-Unknown") == "Mixed_Case-Unknown"


@pytest.mark.parametrize("pid", [pid for _, pid, _, _ in _DEFAULT_ROLE_BINDINGS])
def test_every_default_id_round_trips(pid):
    assert normalize_provider_id(pid) == pid
    assert normalize_provider_id(pid.lower()) == pid
    assert normalize_provider_id(pid.upper()) == pid
    assert normalize_provider_id(pid.replace("-", "_")) == pid
    assert normalize_provider_id(pid.replace("_", "-")) == pid


def test_harmony_key_that_is_not_a_known_provider_is_ignored(isolated_registry):
    target = isolated_registry / "target"
    override = target / "override-dir"
    override.mkdir(parents=True)
    (target / "planning").mkdir()
    (target / "planning" / "factory.config.json").write_text(
        json.dumps({"system_harmony": {"clif2ontologic-foo": "override-dir"}}),
        encoding="utf-8",
    )

    primary = SubstrateRegistry.resolve_primary(SubstrateRole.ONTOLOGY_TRANSLATOR, target_repo=target)

    assert primary is not None
    assert primary.provider_id == "clif2OntoLogic"
    assert primary.root_path != override.resolve()
