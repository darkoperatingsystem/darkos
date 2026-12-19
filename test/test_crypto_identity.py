"""
Unit & Integration Tests for DarkOS Component PKI & Cryptographic Identity Engine.
Validates Ed25519 signatures, X25519 keypairs, CID validation, LocalKeyStore POSIX 0600, and CLI.
"""

from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

import pytest
from darkos.crypto.identity import (
    CIDValidationError,
    ComponentPKIEngine,
    CryptoError,
    SignatureVerificationError,
)
from darkos.crypto.keystore import KeyStoreError, LocalKeyStore
from darkos.crypto.models import (
    ComponentIdentityDocument,
    KeyPair,
    KeyType,
    TrustAnchor,
)


def test_ed25519_sign_and_verify():
    """Verify Ed25519 signature generation, verification, and tamper rejection."""
    kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    assert kp.key_type == KeyType.ED25519
    assert len(kp.public_bytes) == 32
    assert kp.private_bytes is not None and len(kp.private_bytes) == 32

    data = b"DarkOS Sovereign Mesh Cryptographic Attestation Payload"
    sig = ComponentPKIEngine.sign(kp.private_bytes, data)
    assert len(sig) == 64

    # Positive verification
    assert ComponentPKIEngine.verify(kp.public_bytes, data, sig) is True

    # Tampered data rejection
    tampered_data = b"DarkOS Sovereign Mesh Cryptographic Attestation Payloae"
    assert ComponentPKIEngine.verify(kp.public_bytes, tampered_data, sig) is False

    # Tampered signature rejection
    corrupted_sig = bytearray(sig)
    corrupted_sig[0] ^= 0xFF
    assert ComponentPKIEngine.verify(kp.public_bytes, data, bytes(corrupted_sig)) is False

    # Wrong public key rejection
    wrong_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    assert ComponentPKIEngine.verify(wrong_kp.public_bytes, data, sig) is False


def test_x25519_key_generation_and_derivation():
    """Verify X25519 key generation and public key derivation."""
    kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    assert kp.key_type == KeyType.X25519
    assert len(kp.public_bytes) == 32
    assert kp.private_bytes is not None and len(kp.private_bytes) == 32

    derived_pub = ComponentPKIEngine.derive_public_key(kp.private_bytes, KeyType.X25519)
    assert derived_pub == kp.public_bytes

    ed_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    derived_ed_pub = ComponentPKIEngine.derive_public_key(ed_kp.private_bytes, KeyType.ED25519)
    assert derived_ed_pub == ed_kp.public_bytes


def test_cid_self_signed_lifecycle():
    """Verify CID creation, canonicalization, and self-signed verification."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    cid = ComponentPKIEngine.create_cid(
        component_id="swarm-worker-42",
        name="Speculative Worker 42",
        domain="darkos.swarm",
        stratum=2,
        signing_keypair=signing_kp,
        exchange_keypair=exchange_kp,
        capabilities=["CAP-SWARM-SPECULATIVE", "CAP-CRYPTO-MESH"],
    )

    assert cid.component_id == "swarm-worker-42"
    assert cid.stratum == 2
    assert cid.issuer_id == "swarm-worker-42"
    assert len(cid.issuer_signature) == 128  # 64 bytes in hex

    valid, errors = ComponentPKIEngine.verify_cid(cid)
    assert valid is True
    assert len(errors) == 0

    # Test serialization round-trip
    json_str = cid.to_json()
    recovered_cid = ComponentIdentityDocument.from_json(json_str)
    assert recovered_cid.component_id == cid.component_id
    assert recovered_cid.signing_public_key == cid.signing_public_key
    assert recovered_cid.exchange_public_key == cid.exchange_public_key
    assert recovered_cid.issuer_signature == cid.issuer_signature

    valid_rec, _ = ComponentPKIEngine.verify_cid(recovered_cid)
    assert valid_rec is True


def test_cid_tamper_detection():
    """Verify that any modification of CID fields invalidates the cryptographic signature."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    cid = ComponentPKIEngine.create_cid(
        component_id="agent-legit",
        name="Legitimate Agent",
        domain="darkos.core",
        stratum=1,
        signing_keypair=signing_kp,
        exchange_keypair=exchange_kp,
    )

    # Tamper with stratum
    tampered = ComponentIdentityDocument.from_dict(cid.to_dict())
    tampered.stratum = 0  # Privilege escalation attempt
    valid, errors = ComponentPKIEngine.verify_cid(tampered)
    assert valid is False
    assert any("Signature verification failed" in e for e in errors)

    # Tamper with name
    tampered_name = ComponentIdentityDocument.from_dict(cid.to_dict())
    tampered_name.name = "Malicious Impersonator"
    valid, errors = ComponentPKIEngine.verify_cid(tampered_name)
    assert valid is False

    # Tamper with exchange key
    tampered_key = ComponentIdentityDocument.from_dict(cid.to_dict())
    new_exchange = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    tampered_key.exchange_public_key = new_exchange.public_hex()
    valid, errors = ComponentPKIEngine.verify_cid(tampered_key)
    assert valid is False


def test_cid_expiration():
    """Verify that expired identity documents fail validation."""
    signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    past = (datetime.now(timezone.utc) - timedelta(days=2)).isoformat()
    cid = ComponentPKIEngine.create_cid(
        component_id="agent-expired",
        name="Expired Agent",
        domain="darkos.mesh",
        stratum=3,
        signing_keypair=signing_kp,
        exchange_keypair=exchange_kp,
        validity_seconds=-10,
    )

    assert cid.is_expired() is True
    valid, errors = ComponentPKIEngine.verify_cid(cid, check_expiry=True)
    assert valid is False
    assert any("expired" in e.lower() for e in errors)


def test_anchored_cid_verification():
    """Verify hierarchical trust anchor issuance and verification."""
    root_signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    anchor = TrustAnchor(
        root_id="genesis-anchor-root",
        name="Genesis Root Trust Anchor",
        signing_public_key=root_signing_kp.public_hex(),
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    child_signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    child_exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    child_cid = ComponentPKIEngine.create_cid(
        component_id="child-agent-01",
        name="Child Worker Node",
        domain="darkos.worker",
        stratum=2,
        signing_keypair=child_signing_kp,
        exchange_keypair=child_exchange_kp,
        issuer_keypair=root_signing_kp,
        issuer_id=anchor.root_id,
        capabilities=["CAP-DARKLANG-V3"],
    )

    assert child_cid.issuer_id == anchor.root_id

    # Passes anchored verification
    valid, errors = ComponentPKIEngine.verify_cid(child_cid, trust_anchor=anchor)
    assert valid is True
    assert len(errors) == 0

    # Fails against wrong trust anchor
    impostor_root = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    fake_anchor = TrustAnchor(
        root_id="fake-root",
        name="Fake Root",
        signing_public_key=impostor_root.public_hex(),
        created_at=datetime.now(timezone.utc).isoformat(),
    )
    valid_fake, errors_fake = ComponentPKIEngine.verify_cid(child_cid, trust_anchor=fake_anchor)
    assert valid_fake is False


def test_local_keystore_permissions_and_io():
    """Verify LocalKeyStore directory creation, atomic saves, POSIX permissions, and permission enforcement."""
    with tempfile.TemporaryDirectory() as tmpdir:
        keystore_dir = Path(tmpdir) / "test_keystore"
        keystore = LocalKeyStore(root_dir=keystore_dir, enforce_permissions=True)

        if os.name == "posix":
            st_dir = keystore_dir.stat()
            assert st_dir.st_mode & 0o777 == 0o700

        # Save keypair
        signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
        priv_path = keystore.save_key("agent-alpha", signing_kp)
        pub_path = keystore_dir / "agent-alpha.ed25519.pub"

        assert priv_path.exists()
        assert pub_path.exists()

        if os.name == "posix":
            assert priv_path.stat().st_mode & 0o777 == 0o600
            assert pub_path.stat().st_mode & 0o777 == 0o644

        # Load keypair
        loaded_kp = keystore.load_key("agent-alpha", KeyType.ED25519)
        assert loaded_kp.public_bytes == signing_kp.public_bytes
        assert loaded_kp.private_bytes == signing_kp.private_bytes

        # Test insecure permissions enforcement
        if os.name == "posix":
            os.chmod(priv_path, 0o666)
            with pytest.raises(KeyStoreError) as exc_info:
                keystore.load_key("agent-alpha", KeyType.ED25519)
            assert "Insecure private key permissions" in str(exc_info.value)
            # Restore 0600
            os.chmod(priv_path, 0o600)

        # Save and load CID
        exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)
        cid = ComponentPKIEngine.create_cid(
            component_id="agent-alpha",
            name="Agent Alpha",
            domain="darkos.core",
            stratum=1,
            signing_keypair=signing_kp,
            exchange_keypair=exchange_kp,
        )
        keystore.save_cid(cid)
        loaded_cid = keystore.load_cid("agent-alpha")
        assert loaded_cid.component_id == "agent-alpha"
        assert loaded_cid.signing_public_key == cid.signing_public_key

        # List identities
        assert keystore.list_identities() == ["agent-alpha"]

        # Save and load TrustAnchor
        anchor = TrustAnchor(
            root_id="root-node",
            name="Root Node",
            signing_public_key=signing_kp.public_hex(),
            created_at="2026-09-19T00:00:00Z",
        )
        keystore.save_trust_anchor(anchor)
        loaded_anchor = keystore.load_trust_anchor()
        assert loaded_anchor is not None
        assert loaded_anchor.root_id == "root-node"


def test_zeroize_buffer():
    """Verify secret zeroization wipes memory buffer."""
    buf = bytearray(b"\xAA\xBB\xCC\xDD\xEE\xFF")
    LocalKeyStore.zeroize_buffer(buf)
    assert all(b == 0 for b in buf)

    kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    kp_buf = bytearray(kp.private_bytes)
    kp.private_bytes = kp_buf
    kp.zeroize()
    assert kp.private_bytes is None
    assert all(b == 0 for b in kp_buf)


def test_crypto_cli_integration():
    """Verify darkos crypto CLI subcommands (init, id, verify, list)."""
    with tempfile.TemporaryDirectory() as tmpdir:
        env = os.environ.copy()
        env["DARKOS_KEYSTORE_DIR"] = tmpdir

        # 1. Initialize root anchor
        cmd_init_root = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "init",
            "--component-id",
            "root-anchor",
            "--name",
            "DarkOS Genesis Root",
            "--root",
            "--json",
        ]
        res = subprocess.run(cmd_init_root, env=env, capture_output=True, text=True)
        assert res.returncode == 0, f"stdout: {res.stdout}, stderr: {res.stderr}"
        data = json.loads(res.stdout)
        assert data["component_id"] == "root-anchor"
        assert data["stratum"] == 0

        # 2. Display ID
        cmd_id = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "id",
            "--component-id",
            "root-anchor",
            "--json",
        ]
        res_id = subprocess.run(cmd_id, env=env, capture_output=True, text=True)
        assert res_id.returncode == 0
        cid_data = json.loads(res_id.stdout)
        assert cid_data["component_id"] == "root-anchor"

        # 3. Verify CID
        cid_file = Path(tmpdir) / "root-anchor.cid.json"
        cmd_verify = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "verify",
            str(cid_file),
            "--json",
        ]
        res_ver = subprocess.run(cmd_verify, env=env, capture_output=True, text=True)
        assert res_ver.returncode == 0
        ver_data = json.loads(res_ver.stdout)
        assert ver_data["valid"] is True

        # 4. List identities
        cmd_list = [
            sys.executable,
            "-m",
            "darkos.cli",
            "crypto",
            "list",
            "--json",
        ]
        res_list = subprocess.run(cmd_list, env=env, capture_output=True, text=True)
        assert res_list.returncode == 0
        id_list = json.loads(res_list.stdout)
        assert id_list == ["root-anchor"]
