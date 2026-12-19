"""
Unit and Integration Tests for DarkOS SLSA Level 3 Provenance Engine (Phase 50.4).
Validates in-toto Statement v1, SLSA v1.0, DSSE signing, attestation registry attachment, and CLI.
"""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
import tempfile
from typing import Any, Dict

from cryptography.hazmat.primitives.asymmetric import ed25519
import pytest

from darkos.commands.provenance import ProvenanceCommand
from darkos.supplychain.provenance_attacher import ProvenanceRegistryAttacher, get_attestation_tag
from darkos.supplychain.provenance_builder import ProvenanceBuilder
from darkos.supplychain.provenance_models import (
    IN_TOTO_STATEMENT_V1,
    SLSA_PREDICATE_V1,
    DSSEEnvelope,
    InTotoStatement,
    ResourceDescriptor,
    dsse_pae,
)
from darkos.supplychain.provenance_verifier import ProvenanceVerifier
from darkos.control.registry_client import RegistryClient
from darkos.control.registry_models import Descriptor, OCIManifest, compute_sha256_digest
from darkos.control.registry_storage import RegistryStorageEngine


@pytest.fixture
def temp_registry_dir(tmp_path: Path) -> Path:
    reg_dir = tmp_path / "registry"
    reg_dir.mkdir(parents=True, exist_ok=True)
    return reg_dir


@pytest.fixture
def dummy_image_ref(temp_registry_dir: Path) -> tuple[str, str, RegistryClient]:
    client = RegistryClient(storage=RegistryStorageEngine(temp_registry_dir))
    blob_bytes = b"rootfs-layer-content"
    blob_digest = client.push_blob("myorg/app", blob_bytes)
    cfg_bytes = b'{"architecture": "amd64"}'
    cfg_digest = client.push_blob("myorg/app", cfg_bytes)
    manifest = OCIManifest(
        config=Descriptor(media_type="application/vnd.oci.image.config.v1+json", digest=cfg_digest, size=len(cfg_bytes)),
        layers=[Descriptor(media_type="application/vnd.oci.image.layer.v1.tar+gzip", digest=blob_digest, size=len(blob_bytes))],
    )
    manifest_digest = client.push_manifest("myorg/app", "v1.0.0", manifest)
    return "myorg/app:v1.0.0", manifest_digest, client


def test_in_toto_and_slsa_models() -> None:
    subject = ResourceDescriptor(name="app:1.0", digest={"sha256": "abc123def456"})
    statement = InTotoStatement(
        subject=[subject],
        predicate={"buildDefinition": {"buildType": "test-build"}},
    )
    statement_dict = statement.to_dict()
    assert statement_dict["_type"] == IN_TOTO_STATEMENT_V1
    assert statement_dict["predicateType"] == SLSA_PREDICATE_V1
    assert statement_dict["subject"][0]["name"] == "app:1.0"

    canonical_bytes = statement.to_canonical_bytes()
    assert isinstance(canonical_bytes, bytes)
    restored = InTotoStatement.from_dict(json.loads(canonical_bytes.decode("utf-8")))
    assert restored.subject[0].digest["sha256"] == "abc123def456"


def test_provenance_builder_and_dsse_signing() -> None:
    meta = ProvenanceBuilder.collect_build_metadata()
    assert "git" in meta and "host" in meta

    fake_digest = "sha256:11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff"
    fake_meta = {
        "git": {"commit": "abcdef123456", "tree": "fedcba654321", "origin": "https://github.com/org/repo", "dirty": False},
        "host": {"os": "linux", "arch": "x86_64", "python": "3.11", "uv": "0.4.0"},
    }

    statement = ProvenanceBuilder.build_statement("test-img:tag", fake_digest, metadata=fake_meta)
    assert statement.subject[0].digest["sha256"] == "11223344556677889900aabbccddeeff11223344556677889900aabbccddeeff"

    priv = ed25519.Ed25519PrivateKey.generate()
    envelope = ProvenanceBuilder.sign_statement(statement, priv.private_bytes_raw())
    assert envelope.payload_type == "application/vnd.in-toto+json"
    assert len(envelope.signatures) == 1
    assert envelope.signatures[0].sig != ""


def test_provenance_verifier_valid_and_tampered() -> None:
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_bytes = priv.public_key().public_bytes_raw()
    manifest_digest = "sha256:0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    fake_meta = {
        "git": {"commit": "commit-1234", "tree": "tree-1234", "origin": "git@git", "dirty": False},
        "host": {"os": "linux", "arch": "x86_64", "python": "3.11", "uv": "0.4.0"},
    }
    statement = ProvenanceBuilder.build_statement("app:1.0", manifest_digest, metadata=fake_meta)
    envelope = ProvenanceBuilder.sign_statement(statement, priv.private_bytes_raw())
    env_dict = envelope.to_dict()

    # 1. Valid verification
    valid, msg, _ = ProvenanceVerifier.verify_attestation(
        env_dict, manifest_digest, expected_commit="commit-1234", trusted_builder_pub=pub_bytes
    )
    assert valid is True

    # 2. Tampered builder public key
    wrong_pub = ed25519.Ed25519PrivateKey.generate().public_key().public_bytes_raw()
    valid, msg, _ = ProvenanceVerifier.verify_attestation(
        env_dict, manifest_digest, trusted_builder_pub=wrong_pub
    )
    assert valid is False
    assert "Cryptographic signature verification failed" in msg

    # 3. Subject digest mismatch
    valid, msg, _ = ProvenanceVerifier.verify_attestation(
        env_dict, "sha256:ffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffffff"
    )
    assert valid is False
    assert "Subject digest mismatch" in msg

    # 4. Commit mismatch
    valid, msg, _ = ProvenanceVerifier.verify_attestation(
        env_dict, manifest_digest, expected_commit="wrong-commit"
    )
    assert valid is False
    assert "Git commit mismatch" in msg

    # 5. Dirty workspace rejection
    dirty_meta = dict(fake_meta)
    dirty_meta["git"] = dict(fake_meta["git"])
    dirty_meta["git"]["dirty"] = True
    dirty_stmt = ProvenanceBuilder.build_statement("app:1.0", manifest_digest, metadata=dirty_meta)
    dirty_env = ProvenanceBuilder.sign_statement(dirty_stmt, priv.private_bytes_raw())
    valid, msg, _ = ProvenanceVerifier.verify_attestation(dirty_env.to_dict(), manifest_digest, allow_dirty=False)
    assert valid is False
    assert "dirty" in msg


def test_registry_attestation_attachment_and_fetch(dummy_image_ref: tuple[str, str, RegistryClient]) -> None:
    ref, digest, client = dummy_image_ref
    priv = ed25519.Ed25519PrivateKey.generate()
    meta = {
        "git": {"commit": "test-commit-sha", "tree": "tree-sha", "origin": "repo", "dirty": False},
        "host": {"os": "linux", "arch": "arm64", "python": "3.12", "uv": "0.4.1"},
    }
    stmt = ProvenanceBuilder.build_statement(ref, digest, meta)
    env = ProvenanceBuilder.sign_statement(stmt, priv.private_bytes_raw())

    att_tag = ProvenanceRegistryAttacher.attach_attestation(client, ref, env.to_dict())
    assert att_tag == get_attestation_tag(digest)

    fetched = ProvenanceRegistryAttacher.fetch_attestation(client, ref)
    assert fetched is not None
    assert fetched["payloadType"] == "application/vnd.in-toto+json"
    assert len(fetched["signatures"]) == 1


def test_cli_provenance_commands(dummy_image_ref: tuple[str, str, RegistryClient], temp_registry_dir: Path, tmp_path: Path) -> None:
    ref, digest, client = dummy_image_ref
    cmd = ProvenanceCommand()

    key_file = tmp_path / "builder.key"
    pub_file = tmp_path / "builder.pub"
    priv = ed25519.Ed25519PrivateKey.generate()
    key_file.write_bytes(priv.private_bytes_raw())
    pub_file.write_bytes(priv.public_key().public_bytes_raw())

    # 1. Attest
    att_args = argparse.Namespace(
        prov_action="attest",
        image_ref=ref,
        builder_key=key_file,
        build_type=None,
        allow_dirty=True,
        dir=temp_registry_dir,
        registry_url=None,
    )
    res = cmd.execute(att_args)
    assert res == 0

    # 2. Verify with correct public key
    ver_args = argparse.Namespace(
        prov_action="verify",
        image_ref=ref,
        builder_pub=pub_file,
        commit=None,
        allow_dirty=True,
        dir=temp_registry_dir,
        registry_url=None,
        json=False,
    )
    assert cmd.execute(ver_args) == 0

    # 3. Inspect
    ins_args = argparse.Namespace(
        prov_action="inspect",
        image_ref=ref,
        dir=temp_registry_dir,
        registry_url=None,
        json=True,
    )
    assert cmd.execute(ins_args) == 0
