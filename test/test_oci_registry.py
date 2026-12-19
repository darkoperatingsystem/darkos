"""
End-to-End Multi-Artifact Supply-Chain Verification Suite & Adversarial Scenarios (Phase 50.5).
Validates full lifecycle: OCI Storage -> Cosign Signing -> SBOM -> SLSA Provenance -> Verification Gates.
"""

from __future__ import annotations

from pathlib import Path
import time

from cryptography.hazmat.primitives.asymmetric import ed25519
import pytest

from darkos.supplychain.provenance_attacher import ProvenanceRegistryAttacher
from darkos.supplychain.provenance_builder import ProvenanceBuilder
from darkos.supplychain.provenance_verifier import ProvenanceVerifier
from darkos.control.registry_client import RegistryClient
from darkos.control.registry_models import Descriptor, OCIManifest, compute_sha256_digest
from darkos.control.registry_storage import RegistryStorageEngine, StorageSecurityError
from darkos.supplychain.sbom_attacher import SBOMRegistryAttacher
from darkos.supplychain.sbom_extractors import ComponentInfo
from darkos.supplychain.sbom_generators import CycloneDXGenerator, SPDXGenerator
from darkos.supplychain.signing_engine import ArtifactSigningEngine, get_cosign_tag
from darkos.supplychain.signing_gate import ArtifactSignatureGate, SignatureGateError


@pytest.fixture
def e2e_registry(tmp_path: Path) -> tuple[RegistryStorageEngine, RegistryClient]:
    reg_dir = tmp_path / "e2e-registry"
    reg_dir.mkdir(parents=True, exist_ok=True)
    storage = RegistryStorageEngine(reg_dir)
    client = RegistryClient(storage=storage)
    return storage, client


def _create_and_push_image(client: RegistryClient, repo: str, tag: str, content: bytes = b"layer-data") -> str:
    blob_digest = client.push_blob(repo, content)
    cfg_bytes = b'{"architecture": "amd64", "os": "linux"}'
    cfg_digest = client.push_blob(repo, cfg_bytes)
    manifest = OCIManifest(
        config=Descriptor(media_type="application/vnd.oci.image.config.v1+json", digest=cfg_digest, size=len(cfg_bytes)),
        layers=[Descriptor(media_type="application/vnd.oci.image.layer.v1.tar+gzip", digest=blob_digest, size=len(content))],
    )
    return client.push_manifest(repo, tag, manifest)


def test_e2e_full_artifact_supply_chain_lifecycle(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    _, client = e2e_registry
    image_ref = "darkos/appliance:1.0.0"
    repo, tag = "darkos/appliance", "1.0.0"
    manifest_digest = _create_and_push_image(client, repo, tag)

    # 1. Cosign Signature
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_bytes = priv.public_key().public_bytes_raw()
    payload, sig = ArtifactSigningEngine.sign_manifest(
        manifest_digest=manifest_digest,
        image_ref=image_ref,
        private_key_bytes=priv.private_bytes_raw(),
        optional={"signer": "darkos-builder"},
    )
    sig_tag = ArtifactSigningEngine.push_signature_artifact(
        client=client,
        repo=repo,
        manifest_digest=manifest_digest,
        payload_bytes=payload,
        sig_bytes=sig,
        public_key_bytes=pub_bytes,
    )
    assert sig_tag == get_cosign_tag(manifest_digest)

    # 2. SBOM Attachment (CycloneDX & SPDX)
    sample_components = [
        ComponentInfo(name="cryptography", version="43.0.0", ecosystem="pypi", purl="pkg:pypi/cryptography@43.0.0"),
        ComponentInfo(name="darklang", version="1.0.0", ecosystem="cargo", purl="pkg:cargo/darklang@1.0.0"),
    ]
    cdx_doc = CycloneDXGenerator.generate(sample_components, {"name": repo, "version": tag})
    spdx_doc = SPDXGenerator.generate(sample_components, {"name": repo, "version": tag})

    cdx_tag = SBOMRegistryAttacher.attach_sbom(client, image_ref, cdx_doc, sbom_format="cyclonedx")
    spdx_tag = SBOMRegistryAttacher.attach_sbom(client, image_ref, spdx_doc, sbom_format="spdx")
    assert cdx_tag.endswith(".sbom")
    assert spdx_tag.endswith("-spdx.sbom")

    # 3. SLSA Level 3 Provenance Attestation
    meta = {
        "git": {"commit": "feedface0123456789", "tree": "deadbeef9876", "origin": "https://git.darkos/factory", "dirty": False},
        "host": {"os": "linux", "arch": "x86_64", "python": "3.13.7", "uv": "0.4.1"},
    }
    stmt = ProvenanceBuilder.build_statement(image_ref, manifest_digest, meta)
    envelope = ProvenanceBuilder.sign_statement(stmt, priv.private_bytes_raw())
    att_tag = ProvenanceRegistryAttacher.attach_attestation(client, image_ref, envelope.to_dict())
    assert att_tag.endswith(".att")

    # 4. Verify all components
    gate = ArtifactSignatureGate(client=client, allowed_public_keys=[pub_bytes])
    rep = gate.assert_valid(image_ref)
    assert rep["verified"] is True

    fetched_att = ProvenanceRegistryAttacher.fetch_attestation(client, image_ref)
    assert fetched_att is not None
    valid, msg, _ = ProvenanceVerifier.verify_attestation(
        fetched_att, manifest_digest, expected_commit="feedface0123456789", trusted_builder_pub=pub_bytes
    )
    assert valid is True

    fetched_cdx = SBOMRegistryAttacher.fetch_sbom(client, image_ref, sbom_format="cyclonedx")
    assert fetched_cdx is not None
    assert len(fetched_cdx["components"]) == 2


def test_e2e_unsigned_image_blocked(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    _, client = e2e_registry
    _create_and_push_image(client, "darkos/unsigned", "latest")
    gate = ArtifactSignatureGate(client=client)
    with pytest.raises(SignatureGateError) as exc_info:
        gate.assert_valid("darkos/unsigned:latest")
    assert "No cryptographic signatures found" in str(exc_info.value)


def test_e2e_layer_tampering_detected(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    storage, _ = e2e_registry
    valid_data = b"pristine-rootfs-data"
    valid_digest = compute_sha256_digest(valid_data)
    ok, actual = storage.put_blob(valid_data, expected_digest=valid_digest)
    assert ok is True and actual == valid_digest

    tampered_data = b"tampered-rootfs-data"
    ok_tamper, msg = storage.put_blob(tampered_data, expected_digest=valid_digest)
    assert ok_tamper is False
    assert "Digest mismatch" in msg


def test_e2e_counterfeit_provenance_rejected(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    _, client = e2e_registry
    image_ref = "darkos/counterfeit:1.0.0"
    digest = _create_and_push_image(client, "darkos/counterfeit", "1.0.0")

    priv = ed25519.Ed25519PrivateKey.generate()
    meta = {
        "git": {"commit": "legit-commit", "tree": "tree", "origin": "repo", "dirty": False},
        "host": {"os": "linux", "arch": "x86_64", "python": "3.11", "uv": "0.4.0"},
    }
    stmt = ProvenanceBuilder.build_statement(image_ref, digest, meta)
    env = ProvenanceBuilder.sign_statement(stmt, priv.private_bytes_raw())

    # Verify against mismatched commit
    valid, msg, _ = ProvenanceVerifier.verify_attestation(env.to_dict(), digest, expected_commit="fake-commit")
    assert valid is False
    assert "Git commit mismatch" in msg

    # Verify against unanchored builder key
    other_pub = ed25519.Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    valid, msg, _ = ProvenanceVerifier.verify_attestation(env.to_dict(), digest, trusted_builder_pub=other_pub)
    assert valid is False
    assert "signature verification failed" in msg


def test_e2e_registry_path_traversal_blocked(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    storage, _ = e2e_registry
    with pytest.raises(StorageSecurityError):
        storage.get_blob("../../../etc/shadow")
    with pytest.raises(StorageSecurityError):
        storage.init_upload("../../etc/shadow")


def test_e2e_performance_benchmarks(e2e_registry: tuple[RegistryStorageEngine, RegistryClient]) -> None:
    storage, _ = e2e_registry
    # 1. Throughput benchmark (5MB payload)
    payload_5mb = b"X" * (5 * 1024 * 1024)
    start_time = time.perf_counter()
    ok, blob_digest = storage.put_blob(payload_5mb)
    assert ok is True
    read_back = storage.get_blob(blob_digest)
    elapsed = time.perf_counter() - start_time
    assert read_back is not None
    throughput_mb_s = (10.0) / elapsed  # 5MB write + 5MB read
    assert throughput_mb_s > 50.0  # Target > 50 MB/s

    # 2. Cosign signature latency benchmark (100 rounds)
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key().public_bytes_raw()
    priv_bytes = priv.private_bytes_raw()

    start_crypto = time.perf_counter()
    for _ in range(100):
        p, s = ArtifactSigningEngine.sign_manifest(blob_digest, "bench:tag", priv_bytes)
        ok, _ = ArtifactSigningEngine.verify_signature(p, s, pub, blob_digest, "bench:tag")
        assert ok is True
    crypto_elapsed = time.perf_counter() - start_crypto
    avg_crypto_ms = (crypto_elapsed / 100.0) * 1000.0
    assert avg_crypto_ms < 5.0  # Target < 5ms per sign+verify cycle
