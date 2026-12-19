"""
Unit & Integration Tests for Live-Wire Ecosystem Substrate Integration (Phase 66.4).
Validates ontological substrate pluggability, graceful degradation, live sibling execution,
and the Standard 31 <= 250 LOC budget.
"""

import json
from pathlib import Path
import uuid
import pytest

from darkos.control.bil_bridge import BilLogicBridge
from darkos.control.mad_router import MadRouterBridge
from darkos.control.mesh_frame import DAWPFrame
from darkos.control.mesh_postoffice import MgTLSConfig, PostOfficeTransport
from darkos.control.substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole
from darkos.state_paths import darkos_paths


def test_ontological_substrate_pluggability_and_removability(tmp_path: Path):
    """Verifies dynamic dispatch to plugged-in providers and graceful degradation on removal."""
    try:
        fake_ca = tmp_path / "ca.pem"
        fake_cert = tmp_path / "cert.pem"
        fake_key = tmp_path / "key.pem"
        fake_ca.write_text("-----BEGIN CERTIFICATE-----\nCA\n-----END CERTIFICATE-----", encoding="utf-8")
        fake_cert.write_text("-----BEGIN CERTIFICATE-----\nCERT\n-----END CERTIFICATE-----", encoding="utf-8")
        fake_key.write_text("-----BEGIN PRIVATE KEY-----\nKEY\n-----END PRIVATE KEY-----", encoding="utf-8")

        SubstrateRegistry.register(
            SubstrateProvider(
                provider_id="custom-router",
                role_iri=SubstrateRole.COGNITIVE_ROUTER,
                root_path=tmp_path / "router",
                priority=200,
                adapter=lambda task: {
                    "agent_runtime": "custom-agent",
                    "model_tier": "flash",
                    "reasons": ["plugged-in"],
                    "model": "custom-model-4",
                },
            )
        )
        SubstrateRegistry.register(
            SubstrateProvider(
                provider_id="custom-verifier",
                role_iri=SubstrateRole.FORMAL_LOGIC_VERIFIER,
                root_path=tmp_path / "verifier",
                priority=200,
                adapter=lambda spec, max_bound=16: {
                    "valid": True,
                    "provider_id": "custom-verifier",
                    "engine": "custom-logic-engine",
                    "invariants_count": 3,
                    "errors": [],
                },
            )
        )
        SubstrateRegistry.register(
            SubstrateProvider(
                provider_id="custom-translator",
                role_iri=SubstrateRole.ONTOLOGY_TRANSLATOR,
                root_path=tmp_path / "translator",
                priority=200,
                adapter=lambda clif: "// Custom Lowering Logic",
            )
        )
        SubstrateRegistry.register(
            SubstrateProvider(
                provider_id="custom-pki",
                role_iri=SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER,
                root_path=tmp_path / "pki",
                priority=200,
                adapter=lambda store, cert_name="darkos-node": {
                    "ca_cert": fake_ca,
                    "client_cert": fake_cert,
                    "client_key": fake_key,
                },
            )
        )

        # Verify dynamic dispatch to custom providers
        route = MadRouterBridge.route_task("security threat modeling")
        assert route.agent_runtime == "custom-agent"
        assert route.model_tier == "flash"
        assert route.router_provider == "custom-router"
        assert route.native_model == "custom-model-4"

        invariants = BilLogicBridge.check_invariants("concept Custom {}")
        assert invariants["valid"] is True
        assert invariants["provider_id"] == "custom-verifier"
        assert invariants["engine"] == "custom-logic-engine"

        translated = BilLogicBridge.translate_clif_to_ontologic("(cl-text ModuleA (forall (x) (P x)))")
        assert translated["success"] is True
        assert translated["engine"] == "clif2ontologic-native"
        assert "// Custom Lowering Logic" in translated["logic_output"]

        pki = MgTLSConfig.from_mgtls_store(tmp_path / "store")
        assert pki.ca_cert == fake_ca
        assert pki.client_cert == fake_cert
        assert pki.client_key == fake_key

        # Unregister custom and default providers
        providers_to_remove = [
            (SubstrateRole.COGNITIVE_ROUTER, "mad"),
            (SubstrateRole.COGNITIVE_ROUTER, "custom-router"),
            (SubstrateRole.FORMAL_LOGIC_VERIFIER, "bil"),
            (SubstrateRole.FORMAL_LOGIC_VERIFIER, "custom-verifier"),
            (SubstrateRole.ONTOLOGY_TRANSLATOR, "clif2OntoLogic"),
            (SubstrateRole.ONTOLOGY_TRANSLATOR, "custom-translator"),
            (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, "reading-list"),
            (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, "feed-brain-gh"),
            (SubstrateRole.DISTRIBUTED_MESH_BUS, "PostOffice"),
            (SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, "mgtls"),
            (SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, "custom-pki"),
        ]
        for role, pid in providers_to_remove:
            SubstrateRegistry.unregister(role, pid)

        # Verify graceful degradation without crash
        deg_route = MadRouterBridge.route_task("simple format check")
        assert deg_route.router_provider is None
        assert MadRouterBridge.invoke_native_route("simple task") is None

        deg_verif = BilLogicBridge.check_invariants("concept Degraded {}")
        assert deg_verif["valid"] is True
        assert deg_verif["provider_id"] == "structural-fallback"
        assert deg_verif["engine"] == "bil-structural-verifier"

        deg_trans = BilLogicBridge.translate_clif_to_ontologic("(cl-text Deg (forall (x) (P x)))")
        assert deg_trans["success"] is True
        assert deg_trans["provider_id"] == "structural-fallback"
        assert deg_trans["engine"] == "clif2ontologic-structural"

        deg_pki = MgTLSConfig.from_mgtls_store(tmp_path / "nonexistent")
        assert deg_pki.ca_cert is None

        deg_bus = PostOfficeTransport(loopback_mode=True)
        status = deg_bus.get_status()
        assert status["active_bus_provider"] is None
        assert status["active_pki_provider"] is None

    finally:
        SubstrateRegistry.reset()


@pytest.mark.live
def test_live_wire_ecosystem_substrates_execution(tmp_path: Path):
    """Executes live wire integrations against sibling repositories under CRMA zero-write immunity."""
    mutex_path = darkos_paths().ecosystem_root / "ontologies-semantics" / "bil" / "examples" / "mutex_protocol.bil"
    if not mutex_path.is_file():
        pytest.skip(f"sibling ontologies-semantics checkout missing: {mutex_path}")
    # 1. MadRouterBridge live execution
    native_route = MadRouterBridge.invoke_native_route("architect security raft")
    if native_route is not None:
        assert isinstance(native_route, dict)
        assert "agent" in native_route or "model" in native_route

    okf = MadRouterBridge.assemble_okf_context("semantic", max_items=3)
    assert isinstance(okf, dict)
    assert okf.get("item_count", 0) >= 1
    assert "okf_markdown" in okf

    # 2. BilLogicBridge live compilation and verification
    bil_bin = BilLogicBridge.get_bil_binary()
    if bil_bin:
        inv_res = BilLogicBridge.check_invariants(mutex_path)
        assert inv_res["valid"] is True
        assert "[OK]" in inv_res.get("native_output", "")

    # 3. clif2OntoLogic live translation
    clif_sample = "(cl-text LiveMod (forall (x) (if (Agent x) (Entity x))))"
    trans_res = BilLogicBridge.translate_clif_to_ontologic(clif_sample)
    assert trans_res["success"] is True
    translator_prov = SubstrateRegistry.resolve_primary(SubstrateRole.ONTOLOGY_TRANSLATOR, only_available=True)
    if translator_prov and translator_prov.python_src_dir:
        assert trans_res["engine"] == "clif2ontologic-native"

    # 4. MgTLS and PostOffice signed transport roundtrip
    pki_store = tmp_path / "mgtls_live"
    pki_cfg = MgTLSConfig.from_mgtls_store(pki_store)
    transport = PostOfficeTransport(mgtls_config=pki_cfg, loopback_mode=True)

    test_frame = DAWPFrame(
        topic="darkos.control.live",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        causality_token=uuid.uuid4(),
        payload=b"live-substrate-envelope-payload",
    )
    assert transport.send(test_frame) is True

    received = transport.receive(timeout=2.0)
    assert received is not None
    assert received.payload == b"live-substrate-envelope-payload"

    # Verify signature tamper rejection
    raw_env = transport.format_envelope(test_frame)
    parsed = json.loads(raw_env.decode("utf-8"))
    parsed["frame_hex"] = b"tampered_data".hex()
    tampered_env = json.dumps(parsed).encode("utf-8")
    assert transport.verify_envelope(tampered_env) is None


def test_live_marker_registered(request):
    """The `live` marker is registered so `-m live` / `-m "not live"` are valid selectors."""
    markers = request.config.getini("markers")
    assert any(m.startswith("live") for m in markers)


def test_loc_budgets():
    """Standard 31: tracked substrate files stay <= 250 LOC (Inv-Onto-Bind-01 lives in test_architecture_paths)."""
    tracked_files = [
        Path("src/darkos/control/substrate_registry.py"),
        Path("src/darkos/control/mad_router.py"),
        Path("src/darkos/control/bil_bridge.py"),
        Path("src/darkos/control/mgtls_pki.py"),
        Path("src/darkos/control/mesh_postoffice.py"),
        Path("src/darkos/control/postoffice_signing.py"),
        *sorted(Path("src/darkos/substrates").glob("*.py")),
        Path("src/darkos/commands/substrate_cmd.py"),
        Path("src/darkos/discovery.py"),
        Path("test/test_substrate_live_wire.py"),
    ]
    for f in tracked_files:
        assert f.is_file(), f"Target file does not exist: {f}"
        loc = len(f.read_text(encoding="utf-8").splitlines())
        assert loc <= 250, f"{f} exceeds 250 LOC budget: {loc}"


@pytest.fixture(autouse=True)
def _isolated_keystore(tmp_path, monkeypatch):
    """Keep the generated PostOffice signing secret out of the real ~/.darkos keystore."""
    monkeypatch.setenv("DARKOS_KEYSTORE_DIR", str(tmp_path / "keystore"))
