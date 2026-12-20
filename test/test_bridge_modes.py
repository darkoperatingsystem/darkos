"""Unit tests verifying `mode: "stub" | "live"` across bridge and client modules."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from darkos.control.bil_bridge import BilLogicBridge
from darkos.control.image import BirthLifecycle, CVMImageBuilder, CVMISOBuilder, UpdateClient
from darkos.control.kvm import CVMDiskImageBuilder
from darkos.control.mad_router import MadRouterBridge
from darkos.control.substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole
from darkos.daemon.k8s_client import K8sApiClient, K8sClientConfig


def test_mad_router_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty_eco = tmp_path / "empty_eco"
    empty_eco.mkdir()
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(empty_eco))
    reg = SubstrateRegistry()

    # Stub status, route, and context when no providers exist
    assert MadRouterBridge.get_status(registry=reg)["mode"] == "stub"
    stub_decision = MadRouterBridge.route_task("lint files", registry=reg)
    assert stub_decision.mode == "stub"
    assert stub_decision.to_dict()["mode"] == "stub"
    assert MadRouterBridge.assemble_okf_context("query", registry=reg)["mode"] == "stub"

    # Live status, route, and context when adapter and context root are registered
    ctx_root = tmp_path / "ctx_repo"
    (ctx_root / "docs").mkdir(parents=True)
    (ctx_root / "docs" / "note.md").write_text("# Note\nsemantic query match\n", encoding="utf-8")
    reg.register(
        SubstrateProvider(
            provider_id="live-router",
            role_iri=SubstrateRole.COGNITIVE_ROUTER,
            root_path=tmp_path / "router_repo",
            priority=500,
            adapter=lambda task: {"agent_runtime": "claude-code", "model_tier": "pro", "model": "opus"},
        )
    )
    reg.register(
        SubstrateProvider(
            provider_id="live-ctx",
            role_iri=SubstrateRole.SEMANTIC_CONTEXT_PROVIDER,
            root_path=ctx_root,
            priority=500,
        )
    )
    assert MadRouterBridge.get_status(registry=reg)["mode"] == "live"
    live_decision = MadRouterBridge.route_task("architect system", registry=reg)
    assert live_decision.mode == "live"
    assert live_decision.to_dict()["mode"] == "live"
    assert MadRouterBridge.assemble_okf_context("semantic", registry=reg)["mode"] == "live"


def test_bil_bridge_modes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    empty_eco = tmp_path / "empty_eco"
    empty_eco.mkdir()
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(empty_eco))
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    reg = SubstrateRegistry()

    # Stub status, verification, and translation without native substrates
    assert BilLogicBridge.get_status(registry=reg)["mode"] == "stub"
    assert BilLogicBridge.check_invariants("(invariant (forall (x A) (P x)))", registry=reg)["mode"] == "stub"
    assert BilLogicBridge.translate_clif_to_ontologic("(cl-text M (forall (x) (P x)))", registry=reg)["mode"] == "stub"
    assert BilLogicBridge.translate_clif_to_ontologic("", registry=reg)["mode"] == "stub"

    # Live status, verification, and translation with registered adapters
    reg.register(
        SubstrateProvider(
            provider_id="live-verifier",
            role_iri=SubstrateRole.FORMAL_LOGIC_VERIFIER,
            root_path=tmp_path / "bil",
            priority=500,
            adapter=lambda spec, max_bound=16: {"valid": True, "provider_id": "live-verifier", "errors": []},
        )
    )
    reg.register(
        SubstrateProvider(
            provider_id="live-translator",
            role_iri=SubstrateRole.ONTOLOGY_TRANSLATOR,
            root_path=tmp_path / "clif",
            priority=500,
            adapter=lambda clif: "// live lowered",
        )
    )
    assert BilLogicBridge.get_status(registry=reg)["mode"] == "live"
    assert BilLogicBridge.check_invariants("concept A {}", registry=reg)["mode"] == "live"
    assert BilLogicBridge.translate_clif_to_ontologic("(cl-text M (forall (x) (P x)))", registry=reg)["mode"] == "live"


def test_image_builder_and_lifecycle_modes(tmp_path: Path) -> None:
    # Image build: dry_run=True -> stub; subprocess -> live
    dry_img = CVMImageBuilder.build_image(tag="darkos/test:stub", dry_run=True)
    assert dry_img.mode == "stub"
    assert dry_img.to_dict()["mode"] == "stub"

    with patch("darkos.control.image.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="ok", stderr="")), \
            patch("darkos.control.image.warm_image", return_value="warmed (stub)"):
        live_img = CVMImageBuilder.build_image(tag="darkos/test:live", dry_run=False)
    assert live_img.mode == "live"
    assert live_img.to_dict()["mode"] == "live"

    # ISO build: allow_stub without xorriso -> stub; with xorriso + subprocess -> live
    with patch("darkos.control.image.shutil.which", return_value=None):
        stub_iso = CVMISOBuilder.build_iso(output_path=tmp_path / "stub.iso", allow_stub=True)
        err_iso = CVMISOBuilder.build_iso(output_path=tmp_path / "err.iso", allow_stub=False)
    assert stub_iso.mode == "stub"
    assert stub_iso.to_dict()["mode"] == "stub"
    assert err_iso.mode == "stub"

    with patch("darkos.control.image.shutil.which", return_value="/usr/bin/xorriso"), \
         patch("darkos.control.image.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="ok", stderr="")):
        live_iso = CVMISOBuilder.build_iso(output_path=tmp_path / "live.iso")
    assert live_iso.mode == "live"
    assert live_iso.to_dict()["mode"] == "live"

    # UpdateClient: dry_run -> stub; empty factory_dir check_updates -> stub
    assert UpdateClient.check_updates(factory_dir=tmp_path / "missing").mode == "stub"
    target = tmp_path / "node"
    target.mkdir()
    dry_sync = UpdateClient.sync_updates(target_path=target, factory_dir=tmp_path / "missing", dry_run=True)
    assert dry_sync.mode == "stub"
    assert dry_sync.to_dict()["mode"] == "stub"

    # BirthLifecycle: initial scaffold -> live; pre-initialized with no update/script -> stub
    ws = tmp_path / "birth_ws"
    live_birth = BirthLifecycle.execute_birth(workspace_path=ws, auto_update=False)
    assert live_birth.mode == "live"
    assert live_birth.to_dict()["mode"] == "live"

    comp_script = ws / "scripts" / "verify_factory_compliance.sh"
    if comp_script.exists():
        comp_script.unlink()
    stub_birth = BirthLifecycle.execute_birth(workspace_path=ws, auto_update=False)
    assert stub_birth.mode == "stub"


def test_kvm_builder_modes(tmp_path: Path) -> None:
    rootfs = tmp_path / "rootfs"
    rootfs.mkdir()
    (rootfs / "hello.txt").write_text("hi", encoding="utf-8")

    # Stub mode when toolchain is absent and allow_stub=True
    with patch("darkos.control.kvm.shutil.which", return_value=None):
        assert CVMDiskImageBuilder.get_status()["mode"] == "stub"
        stub_res = CVMDiskImageBuilder.build_disk_image(
            rootfs_dir=rootfs,
            output_path=tmp_path / "stub.qcow2",
            format="qcow2",
            allow_stub=True,
        )
    assert stub_res.success is True
    assert stub_res.mode == "stub"
    assert stub_res.to_dict()["mode"] == "stub"

    # Live mode when mke2fs and qemu-img are present and invoked
    def _fake_which(name: str) -> str | None:
        return f"/usr/bin/{name}" if name in ("mke2fs", "qemu-img") else None

    with patch("darkos.control.kvm.shutil.which", side_effect=_fake_which), \
         patch("darkos.control.kvm.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="", stderr="")):
        assert CVMDiskImageBuilder.get_status()["mode"] == "live"
        live_res = CVMDiskImageBuilder.build_disk_image(
            rootfs_dir=rootfs,
            output_path=tmp_path / "live.qcow2",
            format="qcow2",
            size_mb=16,
        )
    assert live_res.success is True
    assert live_res.mode == "live"
    assert live_res.to_dict()["mode"] == "live"


def test_k8s_client_modes() -> None:
    stub_mock = K8sApiClient(config=K8sClientConfig(in_cluster=True), mock_mode=True)
    assert stub_mock.mode == "stub"
    assert stub_mock.get_status()["mode"] == "stub"

    stub_out_cluster = K8sApiClient(config=K8sClientConfig(in_cluster=False), mock_mode=False)
    assert stub_out_cluster.mode == "stub"
    st_out = stub_out_cluster.get_status()
    assert st_out["mode"] == "stub"
    assert st_out["watch_mode"] == "stub"

    live_client = K8sApiClient(config=K8sClientConfig(api_server="https://k8s:443", in_cluster=True), mock_mode=False)
    assert live_client.mode == "live"
    st_live = live_client.get_status()
    assert st_live["mode"] == "live"
    assert st_live["api_mode"] == "live"
    assert st_live["watch_mode"] == "live"
