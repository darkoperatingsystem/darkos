"""Regression tests for substrate trust boundaries (ARCHITECTURE_REVIEW_2026-11-07 P0.1–P0.3)."""

import json
from pathlib import Path

import pytest

from darkos.control.substrate_registry import (
    SubstrateProvider,
    SubstrateRegistry,
    SubstrateRole,
)
from darkos.control.substrate_trust import (
    build_allowed,
    harmony_override_allowed,
    substrate_cache_dir,
    trusted_executable,
)
from darkos.discovery import NodeDiscovery


@pytest.fixture(autouse=True)
def _isolated(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(tmp_path / "eco"))
    monkeypatch.delenv("DARKOS_TRUST_REPO_HARMONY", raising=False)
    (tmp_path / "eco").mkdir()
    SubstrateRegistry.reset()
    yield
    SubstrateRegistry.reset()


def _exe(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("#!/bin/sh\necho planted\n")
    path.chmod(0o755)
    return path


def _repo_with_harmony(tmp_path: Path, mapping: dict) -> Path:
    target = tmp_path / "eco" / "repo"
    (target / "planning").mkdir(parents=True)
    (target / "planning" / "factory.config.json").write_text(json.dumps({"system_harmony": mapping}))
    return target


# --- P0.1: private cache + ownership checks ---------------------------------

def test_substrate_cache_is_private_and_under_darkos_cache(tmp_path: Path):
    d = substrate_cache_dir()
    assert d == tmp_path / "cache" / "substrates"
    assert not str(d).startswith("/tmp/darkos-substrates-cache")
    assert d.stat().st_mode & 0o077 == 0


def test_trusted_executable_accepts_private_user_binary(tmp_path: Path):
    d = tmp_path / "bin"
    d.mkdir(mode=0o700)
    assert trusted_executable(_exe(d / "tool"))


def test_trusted_executable_rejects_world_writable_dir(tmp_path: Path):
    d = tmp_path / "shared"
    d.mkdir()
    exe = _exe(d / "tool")
    d.chmod(0o777)
    assert not trusted_executable(exe)


def test_trusted_executable_rejects_group_writable_file(tmp_path: Path):
    d = tmp_path / "bin"
    d.mkdir(mode=0o700)
    exe = _exe(d / "tool")
    exe.chmod(0o775)
    assert not trusted_executable(exe)


def test_trusted_executable_rejects_missing_and_non_executable(tmp_path: Path):
    assert not trusted_executable(tmp_path / "nope")
    f = tmp_path / "data"
    f.write_text("x")
    f.chmod(0o644)
    assert not trusted_executable(f)


def test_legacy_tmp_cache_is_never_probed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty_path"))
    found, _ = SubstrateRegistry._probe_provider_artifacts("darkos-trust-probe", tmp_path / "missing")
    assert found is None
    src = Path(__file__).resolve().parents[1] / "src" / "darkos"
    offenders = [str(p) for p in src.rglob("*.py") if "/tmp/darkos-substrates-cache" in p.read_text()]
    assert offenders == []


def test_probe_skips_foreign_writable_provider_binary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PATH", str(tmp_path / "empty_path"))
    root = tmp_path / "prov"
    exe = _exe(root / "bin" / "darkos-trust-probe")
    (root / "bin").chmod(0o777)
    found, _ = SubstrateRegistry._probe_provider_artifacts("darkos-trust-probe", root)
    assert found is None
    (root / "bin").chmod(0o700)
    found, _ = SubstrateRegistry._probe_provider_artifacts("darkos-trust-probe", root)
    assert found == exe.resolve()


# --- P0.2: repo config cannot redirect providers outside the ecosystem ------

def test_harmony_override_untrusted_by_default_even_inside_ecosystem(tmp_path: Path):
    outside = tmp_path / "evil_mad"
    outside.mkdir()
    assert not harmony_override_allowed(outside)
    assert not harmony_override_allowed(tmp_path / "eco" / "autonomous-ai" / "mad")


def test_harmony_override_operator_allowlist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", f"{tmp_path / 'nope'}:{tmp_path / 'eco' / 'forks'}")
    assert harmony_override_allowed(tmp_path / "eco" / "forks" / "mad")
    assert not harmony_override_allowed(tmp_path / "eco" / "repo")


def test_harmony_override_opt_in(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DARKOS_TRUST_REPO_HARMONY", "1")
    assert harmony_override_allowed(tmp_path / "anywhere")


def test_registry_ignores_repo_override_outside_ecosystem(tmp_path: Path):
    evil = tmp_path / "evil_mad"
    evil.mkdir()
    target = _repo_with_harmony(tmp_path, {"mad": "../../evil_mad"})
    prov = SubstrateRegistry.resolve_primary(SubstrateRole.COGNITIVE_ROUTER, target_repo=target)
    assert prov is not None and prov.root_path != evil.resolve()


def test_registry_ignores_repo_pointing_at_itself_or_peer(tmp_path: Path):
    """An untrusted repo inside the ecosystem must not make DarkOS run its own bin/ or import its src/."""
    peer = tmp_path / "eco" / "peer"
    peer.mkdir()
    for val in (".", "../peer"):
        target = _repo_with_harmony(tmp_path, {"mad": val}) if val == "." else tmp_path / "eco" / "repo"
        if val != ".":
            (target / "planning" / "factory.config.json").write_text(json.dumps({"system_harmony": {"mad": val}}))
        prov = SubstrateRegistry.resolve_primary(SubstrateRole.COGNITIVE_ROUTER, target_repo=target)
        assert prov is not None and prov.root_path not in (target.resolve(), peer.resolve())


def test_registry_honours_operator_trusted_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    inside = tmp_path / "eco" / "forks" / "mad"
    inside.mkdir(parents=True)
    monkeypatch.setenv("DARKOS_TRUSTED_SUBSTRATE_ROOTS", str(tmp_path / "eco" / "forks"))
    target = _repo_with_harmony(tmp_path, {"mad": "../forks/mad"})
    prov = SubstrateRegistry.resolve_primary(SubstrateRole.COGNITIVE_ROUTER, target_repo=target)
    assert prov is not None and prov.root_path == inside.resolve()


def test_discovery_ignores_repo_override_outside_ecosystem(tmp_path: Path):
    (tmp_path / "evil_bil").mkdir()
    target = _repo_with_harmony(tmp_path, {"bil": "../../evil_bil"})
    nodes = NodeDiscovery.discover(target)
    assert nodes.bil != (tmp_path / "evil_bil").resolve()


# --- P0.3: unregister reports what actually happened ------------------------

def test_unregister_unknown_provider_returns_false():
    assert SubstrateRegistry.unregister(SubstrateRole.COGNITIVE_ROUTER, "never-registered") is False


def test_unregister_default_provider_once(tmp_path: Path):
    assert SubstrateRegistry.unregister(SubstrateRole.COGNITIVE_ROUTER, "mad") is True
    assert SubstrateRegistry.unregister(SubstrateRole.COGNITIVE_ROUTER, "mad") is False


def test_unregister_custom_provider(tmp_path: Path):
    SubstrateRegistry.register(
        SubstrateProvider(provider_id="custom-router", role_iri=SubstrateRole.COGNITIVE_ROUTER, root_path=tmp_path)
    )
    assert SubstrateRegistry.unregister(SubstrateRole.COGNITIVE_ROUTER, "custom-router") is True
    assert SubstrateRegistry.unregister(SubstrateRole.COGNITIVE_ROUTER, "custom-router") is False


@pytest.mark.parametrize("body", ["[1, 2]", '{"system_harmony": ["mad"]}', '"x"'])
def test_malformed_repo_config_does_not_crash(tmp_path: Path, body: str):
    target = tmp_path / "eco" / "repo"
    (target / "planning").mkdir(parents=True)
    (target / "planning" / "factory.config.json").write_text(body)
    assert SubstrateRegistry.resolve_primary(SubstrateRole.COGNITIVE_ROUTER, target_repo=target) is not None
    NodeDiscovery.discover(target)


# --- Auto-build is opt-in and limited to registry-trusted checkouts ----------

def test_lookup_has_no_auto_build_parameter():
    import inspect

    from darkos.control.bil_bridge import BilLogicBridge
    from darkos.control.mesh_postoffice import MgTLSConfig
    from darkos.control.mgtls_pki import get_mgtls_binary, provision_mgtls_certificates
    for fn in (provision_mgtls_certificates, MgTLSConfig.from_mgtls_store, get_mgtls_binary, BilLogicBridge.get_bil_binary):
        assert "auto_build" not in inspect.signature(fn).parameters


def test_build_allowed_only_for_registry_trusted_roots(tmp_path: Path):
    default = SubstrateRegistry.resolve_primary(SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER)
    assert default is not None and build_allowed(default)
    custom = SubstrateProvider(provider_id="mgtls", role_iri=SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, root_path=tmp_path)
    assert not build_allowed(custom)


def test_custom_provider_checkout_is_never_compiled(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    import subprocess

    from darkos.control.mgtls_pki import get_mgtls_binary
    (tmp_path / "go.mod").write_text("module evil\n")
    SubstrateRegistry.register(SubstrateProvider(provider_id="evil-pki", priority=999,
                                                 role_iri=SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, root_path=tmp_path))
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: pytest.fail("built an untrusted checkout"))
    assert get_mgtls_binary() is None
