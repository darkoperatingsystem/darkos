"""Injected SubstrateRegistry instances, cached default_registry(), and registry= threading (P1.3)."""

from pathlib import Path

import pytest

from darkos.control import bil_bridge, mad_router, mgtls_pki
from darkos.control.substrate_registry import (
    SubstrateProvider,
    SubstrateRegistry,
    SubstrateRole,
    default_registry,
)
from darkos.discovery import NodeDiscovery

ROUTER = SubstrateRole.COGNITIVE_ROUTER


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(tmp_path / "eco"))
    monkeypatch.delenv("DARKOS_TRUST_REPO_HARMONY", raising=False)
    (tmp_path / "eco").mkdir()
    SubstrateRegistry.reset()
    yield
    SubstrateRegistry.reset()


def _custom(pid: str, role: str = ROUTER, prio: int = 500) -> SubstrateProvider:
    return SubstrateProvider(provider_id=pid, role_iri=role, root_path=Path("/nonexistent"),
                             priority=prio, adapter=lambda *a, **k: {})


def test_two_registries_are_isolated(tmp_path: Path):
    a, b = SubstrateRegistry(), SubstrateRegistry()
    a.register(_custom("only-a"))
    assert a.resolve_primary(ROUTER).provider_id == "only-a"
    assert b.resolve_primary(ROUTER).provider_id == "mad"
    assert a.unregister(ROUTER, "mad") is True
    assert [p.provider_id for p in a.resolve_all(ROUTER)] == ["only-a"]
    assert "mad" in [p.provider_id for p in b.resolve_all(ROUTER)]
    assert "only-a" not in [p.provider_id for p in default_registry().resolve_all(ROUTER)]


def test_custom_bindings_and_overrides(tmp_path: Path):
    reg = SubstrateRegistry(bindings=[(ROUTER, "solo", "x/solo", 7)])
    assert [p.provider_id for p in reg.resolve_all(ROUTER)] == ["solo"]
    reg2 = SubstrateRegistry(operator_overrides={"disabled": {(ROUTER, "mad")}})
    assert "mad" not in [p.provider_id for p in reg2.resolve_all(ROUTER)]


def test_default_registry_identity_until_mutation():
    first = default_registry()
    assert default_registry() is first
    SubstrateRegistry.register(_custom("plug"))
    second = default_registry()
    assert second is not first
    assert default_registry() is second
    assert second.resolve_primary(ROUTER).provider_id == "plug"  # state survives rebuild
    SubstrateRegistry.unregister(ROUTER, "plug")
    third = default_registry()
    assert third is not second
    assert third.resolve_primary(ROUTER).provider_id == "mad"
    SubstrateRegistry.reset()
    assert default_registry() is not third


@pytest.mark.parametrize("var,value", [
    ("DARKOS_ECOSYSTEM_ROOT", "/tmp/other-eco-root"),
    ("MAD_BIN", "/tmp/some-mad"),
    ("DARKOS_TRUSTED_SUBSTRATE_ROOTS", "/tmp/trusted"),
    ("DARKOS_TRUST_REPO_HARMONY", "1"),
])
def test_env_change_invalidates_default(monkeypatch: pytest.MonkeyPatch, var: str, value: str):
    first = default_registry()
    assert default_registry() is first
    monkeypatch.setenv(var, value)
    assert default_registry() is not first


def test_second_resolve_does_no_filesystem_probing(monkeypatch: pytest.MonkeyPatch):
    reg = SubstrateRegistry()
    reg.resolve_all(ROUTER)
    calls = []
    real_file, real_dir = Path.is_file, Path.is_dir
    monkeypatch.setattr(Path, "is_file", lambda self: calls.append(self) or real_file(self))
    monkeypatch.setattr(Path, "is_dir", lambda self: calls.append(self) or real_dir(self))
    reg.resolve_all(ROUTER)
    reg.resolve_all(ROUTER, only_available=True)
    reg.resolve_all(ROUTER, only_available=True)
    only_available_probes = len(calls)
    calls.clear()
    reg.resolve_all(ROUTER)
    reg.resolve_primary(ROUTER)
    assert calls == []
    assert only_available_probes > 0  # first only_available call probes; later ones are cached


def test_bridges_use_passed_registry():
    reg = SubstrateRegistry()
    reg.register(_custom("inj-router"))
    reg.register(_custom("inj-bus", SubstrateRole.DISTRIBUTED_MESH_BUS))
    reg.register(_custom("inj-pki", SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER))
    reg.register(_custom("inj-bil", SubstrateRole.FORMAL_LOGIC_VERIFIER))
    reg.register(_custom("inj-clif", SubstrateRole.ONTOLOGY_TRANSLATOR))
    assert mad_router._router_provider(reg).provider_id == "inj-router"
    assert mad_router._router_provider().provider_id == "mad"
    assert mad_router.MadRouterBridge.get_status(registry=reg)["active_router_provider"] == "inj-router"
    assert mad_router.MadRouterBridge.get_status()["active_router_provider"] != "inj-router"
    assert bil_bridge._verifier_provider(reg).provider_id == "inj-bil"
    assert bil_bridge._translator_provider(reg).provider_id == "inj-clif"
    assert mgtls_pki.get_bus_provider(reg).provider_id == "inj-bus"
    assert mgtls_pki.get_pki_provider(reg).provider_id == "inj-pki"
    assert mgtls_pki.get_pki_provider().provider_id == "mgtls"


def test_provision_uses_passed_registry_adapter(tmp_path: Path):
    reg = SubstrateRegistry()
    seen = {}
    reg.register(SubstrateProvider(
        provider_id="inj-pki", role_iri=SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER,
        root_path=tmp_path, priority=500,
        adapter=lambda store, cert_name: seen.setdefault("p", {"ca": store}),
    ))
    assert mgtls_pki.provision_mgtls_certificates(tmp_path, registry=reg) == {"ca": tmp_path}
    assert seen


def test_route_task_and_discovery_use_registry(tmp_path: Path):
    reg = SubstrateRegistry()
    reg.register(SubstrateProvider(
        provider_id="inj-router", role_iri=ROUTER, root_path=tmp_path, priority=500,
        adapter=lambda task: {"agent_runtime": "inj-agent", "model_tier": "flash", "reasons": ["x"], "model": "m"},
    ))
    d = mad_router.MadRouterBridge.route_task("fix typo", registry=reg)
    assert d.agent_runtime == "inj-agent"
    nodes = NodeDiscovery.discover(tmp_path, registry=reg)
    assert nodes.by_role(ROUTER, registry=reg) == [tmp_path]
    assert nodes.mad == tmp_path.resolve()
