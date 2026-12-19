"""
Unit & Integration Tests for DarkOS Cosign Cryptographic Artifact Signing.
Tests payload codec, signing engine, signature gate, and CLI commands.
"""

import argparse
import json
from pathlib import Path
import tempfile
import pytest

from darkos.control.registry_client import RegistryClient
from darkos.control.registry_storage import RegistryStorageEngine
from darkos.supplychain.signing_payload import (
    CosignCritical,
    CosignPayload,
    build_cosign_payload,
    parse_cosign_payload,
    SigningPayloadError,
)
from darkos.supplychain.signing_engine import ArtifactSigningEngine, get_cosign_tag
from darkos.supplychain.signing_gate import (
    ArtifactSignatureGate,
    SignatureGateError,
    parse_repo_tag,
)
from darkos.commands.sign import SignCommand, VerifyImageCommand
from darkos.crypto.identity import ComponentPKIEngine
from darkos.crypto.models import KeyType, TrustAnchor


def test_cosign_payload_codec() -> None:
    ref = "darkos/app:v1.0"
    digest = "sha256:" + "a" * 64
    payload_bytes = build_cosign_payload(ref, digest, {"test_attr": "value"})

    payload = parse_cosign_payload(payload_bytes)
    assert payload.critical.identity == ref
    assert payload.critical.image_digest == digest
    assert payload.optional.get("test_attr") == "value"

    with pytest.raises(SigningPayloadError):
        parse_cosign_payload(b'{"critical": {}}')

    with pytest.raises(SigningPayloadError):
        CosignCritical.from_dict({"identity": {"docker-reference": "app"}, "image": {"docker-manifest-digest": "bad"}})


def test_artifact_signing_and_verification() -> None:
    kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    kp_wrong = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    ref = "darkos/test:latest"
    digest = "sha256:" + "b" * 64

    payload_bytes, sig_bytes = ArtifactSigningEngine.sign_manifest(
        manifest_digest=digest,
        image_ref=ref,
        private_key_bytes=kp.private_bytes,
        optional={"creator": "tester"},
    )

    # Valid verification
    ok, err = ArtifactSigningEngine.verify_signature(
        payload_bytes=payload_bytes,
        sig_bytes=sig_bytes,
        public_key_bytes=kp.public_bytes,
        expected_digest=digest,
        expected_ref=ref,
    )
    assert ok and err is None

    # Mismatched public key
    ok_bad_key, err = ArtifactSigningEngine.verify_signature(
        payload_bytes=payload_bytes,
        sig_bytes=sig_bytes,
        public_key_bytes=kp_wrong.public_bytes,
        expected_digest=digest,
        expected_ref=ref,
    )
    assert not ok_bad_key and "mismatch" in str(err)

    # Mismatched digest
    ok_bad_dig, err = ArtifactSigningEngine.verify_signature(
        payload_bytes=payload_bytes,
        sig_bytes=sig_bytes,
        public_key_bytes=kp.public_bytes,
        expected_digest="sha256:" + "c" * 64,
        expected_ref=ref,
    )
    assert not ok_bad_dig and "Digest mismatch" in str(err)

    # Mismatched repository
    ok_bad_repo, err = ArtifactSigningEngine.verify_signature(
        payload_bytes=payload_bytes,
        sig_bytes=sig_bytes,
        public_key_bytes=kp.public_bytes,
        expected_digest=digest,
        expected_ref="other/repo:latest",
    )
    assert not ok_bad_repo and "Repository mismatch" in str(err)


def test_signature_artifact_registry_roundtrip() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        client = RegistryClient(storage=storage)
        kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)

        # Push base image
        cfg = b'{"os":"linux"}'
        layer = b"layer content"
        _, img_digest = client.push_image("prod/app", "v2.0", cfg, [layer])

        # Sign and push signature
        payload, sig = ArtifactSigningEngine.sign_manifest(
            manifest_digest=img_digest,
            image_ref="prod/app:v2.0",
            private_key_bytes=kp.private_bytes,
        )
        sig_tag = ArtifactSigningEngine.push_signature_artifact(
            client=client,
            repo="prod/app",
            manifest_digest=img_digest,
            payload_bytes=payload,
            sig_bytes=sig,
            public_key_bytes=kp.public_bytes,
        )
        assert sig_tag == get_cosign_tag(img_digest)

        # Pull signatures
        bundles = ArtifactSigningEngine.pull_signatures(client, "prod/app", img_digest)
        assert len(bundles) == 1
        assert bundles[0]["payload_bytes"] == payload
        assert bundles[0]["sig_bytes"] == sig
        assert bundles[0]["public_key_bytes"] == kp.public_bytes


def test_artifact_signature_gate() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        storage = RegistryStorageEngine(Path(tmpdir))
        client = RegistryClient(storage=storage)
        kp_trusted = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
        kp_untrusted = ComponentPKIEngine.generate_keypair(KeyType.ED25519)

        # Push signed image
        cfg = b'{"os":"linux"}'
        _, digest = client.push_image("secure/service", "1.0", cfg, [b"data"])
        payload, sig = ArtifactSigningEngine.sign_manifest(
            manifest_digest=digest,
            image_ref="secure/service:1.0",
            private_key_bytes=kp_trusted.private_bytes,
        )
        ArtifactSigningEngine.push_signature_artifact(
            client=client,
            repo="secure/service",
            manifest_digest=digest,
            payload_bytes=payload,
            sig_bytes=sig,
            public_key_bytes=kp_trusted.public_bytes,
        )

        # Gate with allowed key
        gate = ArtifactSignatureGate(client=client, allowed_public_keys=[kp_trusted.public_bytes])
        ok, rep = gate.verify_image("secure/service:1.0")
        assert ok and rep["verified"]
        rep_assert = gate.assert_valid("secure/service:1.0")
        assert rep_assert["verified"]

        # Gate with untrusted key only
        gate_untrusted = ArtifactSignatureGate(client=client, allowed_public_keys=[kp_untrusted.public_bytes])
        ok_fail, _ = gate_untrusted.verify_image("secure/service:1.0")
        assert not ok_fail
        with pytest.raises(SignatureGateError):
            gate_untrusted.assert_valid("secure/service:1.0")

        # Unsigned image
        client.push_image("secure/service", "unsigned", cfg, [b"unsigned distinct payload"])
        with pytest.raises(SignatureGateError):
            gate.assert_valid("secure/service:unsigned")

        # Mock executor hook
        class MockExecutor:
            pass
        gate.gate_executor(MockExecutor(), "secure/service:1.0")


def test_cli_sign_and_verify_commands() -> None:
    with tempfile.TemporaryDirectory() as tmpdir:
        reg_dir = Path(tmpdir) / "reg"
        storage = RegistryStorageEngine(reg_dir)
        client = RegistryClient(storage=storage)

        cfg = b'{"os":"linux"}'
        client.push_image("test/target", "v1", cfg, [b"bytes"])

        # CLI Sign
        sign_cmd = SignCommand()
        parser = argparse.ArgumentParser()
        sub = parser.add_subparsers(dest="command")
        sign_cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))
        verify_cmd = VerifyImageCommand()
        verify_cmd.register_parser(sub, argparse.ArgumentParser(add_help=False))

        args_sign = parser.parse_args(["sign", "test/target:v1", "--dir", str(reg_dir)])
        assert sign_cmd.execute(args_sign) == 0

        # CLI Verify
        args_verify = parser.parse_args(["verify-image", "test/target:v1", "--dir", str(reg_dir), "--json"])
        assert verify_cmd.execute(args_verify) == 0
