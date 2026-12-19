"""
Unit & Security Tests for DarkOS DAWP-2 Binary Wire Packet & AEAD Cipher.
Validates ChaCha20-Poly1305 envelope encryption, AAD binding, zero plaintext leakage, and tamper detection.
"""

import base64
import os
import struct
import uuid

import pytest
from darkos.crypto.cipher import AEADCipher, AEADCipherError
from darkos.crypto.identity import ComponentPKIEngine
from darkos.crypto.models import KeyType
from darkos.crypto.wire import (
    HEADER_SIZE,
    MAGIC_BYTES,
    PROTOCOL_VERSION,
    DAWP2Frame,
    WireSecurityError,
)


def test_aead_cipher_encrypt_and_decrypt():
    """Verify raw AEADCipher encryption, decryption, and authentication tag enforcement."""
    recipient_priv = ComponentPKIEngine.generate_keypair(KeyType.X25519)
    plaintext = b"Sensitive Autonomous Agent Swarm Instruction"
    aad = b"routing_metadata_aad_header"

    ciphertext, ephem_pub, nonce = AEADCipher.encrypt_payload(
        plaintext=plaintext,
        recipient_x25519_pub=recipient_priv.public_bytes,
        aad=aad,
    )

    assert len(nonce) == 12
    assert len(ephem_pub) == 32
    assert ciphertext != plaintext

    # Positive decryption
    decrypted = AEADCipher.decrypt_payload(
        ciphertext_with_tag=ciphertext,
        recipient_x25519_priv=recipient_priv.private_bytes,
        ephemeral_x25519_pub=ephem_pub,
        nonce=nonce,
        aad=aad,
    )
    assert decrypted == plaintext

    # Tampered ciphertext rejection
    tampered_cipher = bytearray(ciphertext)
    tampered_cipher[0] ^= 0x01
    with pytest.raises(AEADCipherError) as exc_info:
        AEADCipher.decrypt_payload(
            bytes(tampered_cipher),
            recipient_priv.private_bytes,
            ephem_pub,
            nonce,
            aad,
        )
    assert "tampered" in str(exc_info.value).lower()

    # Tampered AAD rejection
    with pytest.raises(AEADCipherError):
        AEADCipher.decrypt_payload(
            ciphertext,
            recipient_priv.private_bytes,
            ephem_pub,
            nonce,
            aad=b"altered_aad_metadata",
        )

    # Tampered nonce rejection
    tampered_nonce = bytearray(nonce)
    tampered_nonce[0] ^= 0x01
    with pytest.raises(AEADCipherError):
        AEADCipher.decrypt_payload(
            ciphertext,
            recipient_priv.private_bytes,
            ephem_pub,
            bytes(tampered_nonce),
            aad,
        )


def test_dawp2_frame_pack_unpack_roundtrip():
    """Verify complete DAWP-2 frame lifecycle: create, pack, unpack, verify signature, and decrypt."""
    sender_signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    recipient_exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    src_id = uuid.uuid4()
    tgt_id = uuid.uuid4()
    caus_id = uuid.uuid4()
    topic = "darkos.agent.dispatch.v2"
    payload = b"EXECUTE_TRANSACTION_SYNTHESIS_TASK_001"
    evidence = {
        "claim": "Wave 1 tasks satisfy Poset semi-lattice monotonicity.",
        "grounds": "Observed dependency matrix L = [(A, B), (B, C)].",
        "warrant": "Standard 47 topological sort invariant holds.",
    }

    frame = DAWP2Frame.create(
        topic=topic,
        payload=payload,
        source_id=src_id,
        target_id=tgt_id,
        recipient_exchange_pub=recipient_exchange_kp.public_bytes,
        sender_signing_priv=sender_signing_kp.private_bytes,
        toulmin_evidence=evidence,
        causality_token=caus_id,
        seq_num=42,
        priority=10,
    )

    raw = frame.pack()
    assert len(raw) > 202
    assert raw[:4] == MAGIC_BYTES

    # Unpack frame
    unpacked = DAWP2Frame.unpack(raw)
    assert unpacked.topic == topic
    assert unpacked.source_id == src_id
    assert unpacked.target_id == tgt_id
    assert unpacked.causality_token == caus_id
    assert unpacked.seq_num == 42
    assert unpacked.priority == 10
    assert unpacked.ephemeral_public_key == frame.ephemeral_public_key
    assert unpacked.nonce == frame.nonce
    assert unpacked.ciphertext == frame.ciphertext
    assert unpacked.signature == frame.signature

    # Verify signature
    assert unpacked.verify_signature(sender_signing_kp.public_bytes) is True

    # Decrypt payload
    dec_payload, dec_evidence = unpacked.decrypt(recipient_exchange_kp.private_bytes)
    assert dec_payload == payload
    assert dec_evidence == evidence
    assert unpacked.decrypted_payload == payload


def test_zero_plaintext_leakage():
    """Security Invariant: Assert sensitive strings never appear in the raw packed byte stream."""
    sender_signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    recipient_exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    secret_key = "sk_live_999999999999999999999999999999"
    secret_code = "def backdoor_exploit(): os.system('cat /etc/shadow')"
    sensitive_evidence = "Grounds: Password is supersecret12345"

    frame = DAWP2Frame.create(
        topic="darkos.security.confidential",
        payload=f"{secret_key}\n{secret_code}".encode("utf-8"),
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=recipient_exchange_kp.public_bytes,
        sender_signing_priv=sender_signing_kp.private_bytes,
        toulmin_evidence={"backing": sensitive_evidence},
    )

    raw_bytes = frame.pack()

    # Zero plaintext leakage checks
    assert secret_key.encode("utf-8") not in raw_bytes
    assert b"sk_live" not in raw_bytes
    assert b"backdoor_exploit" not in raw_bytes
    assert b"/etc/shadow" not in raw_bytes
    assert b"supersecret12345" not in raw_bytes


def test_dawp2_header_tamper_detection():
    """Verify that tampering with any routing header metadata invalidates the Poly1305 MAC."""
    sender_signing_kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
    recipient_exchange_kp = ComponentPKIEngine.generate_keypair(KeyType.X25519)

    frame = DAWP2Frame.create(
        topic="darkos.control.state",
        payload=b"CRITICAL_SYSTEM_STATE_TRANSITION",
        source_id=uuid.uuid4(),
        target_id=uuid.uuid4(),
        recipient_exchange_pub=recipient_exchange_kp.public_bytes,
        sender_signing_priv=sender_signing_kp.private_bytes,
        seq_num=100,
    )

    raw = bytearray(frame.pack())

    # Alter sequence number (offset 16-24)
    raw[16] ^= 0x01
    tampered_frame = DAWP2Frame.unpack(bytes(raw))

    # Signature verification fails
    assert tampered_frame.verify_signature(sender_signing_kp.public_bytes) is False

    # Decryption fails due to AAD mismatch
    with pytest.raises(AEADCipherError):
        tampered_frame.decrypt(recipient_exchange_kp.private_bytes)


def test_dawp2_framing_errors():
    """Verify rejection of malformed, truncated, or invalid magic frames."""
    # Truncated
    with pytest.raises(WireSecurityError) as exc_info:
        DAWP2Frame.unpack(b"DAW2\x00\x02")
    assert "below minimum" in str(exc_info.value)

    # Wrong magic bytes
    bogus = bytearray(b"\x00" * 210)
    bogus[:4] = b"BADM"
    bogus[4:6] = struct.pack(">H", 2)
    with pytest.raises(WireSecurityError) as exc_info:
        DAWP2Frame.unpack(bytes(bogus))
    assert "Invalid magic" in str(exc_info.value)

    # Wrong version
    bogus[:4] = MAGIC_BYTES
    bogus[4:6] = struct.pack(">H", 1)  # Version 1 instead of 2
    with pytest.raises(WireSecurityError) as exc_info:
        DAWP2Frame.unpack(bytes(bogus))
    assert "Unsupported protocol version" in str(exc_info.value)


def test_nonce_generation_uniqueness():
    """Verify that generated 12-byte nonces are monotonic and non-colliding."""
    nonces = set()
    for i in range(100):
        n = AEADCipher.generate_nonce(seq=i + 1)
        assert len(n) == 12
        seq_part = struct.unpack(">Q", n[:8])[0]
        assert seq_part == i + 1
        nonces.add(n)
    assert len(nonces) == 100
