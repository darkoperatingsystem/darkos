"""
DarkOS DAWP-2 Binary Wire Packet Codec.
Implements Authenticated Envelope Encryption, AAD Binding, and Asymmetric Signatures.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import struct
import time
from typing import Any, Dict, Optional, Tuple
import uuid

from cryptography.hazmat.primitives.asymmetric import x25519
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from .cipher import AEADCipher, AEADCipherError
from .identity import ComponentPKIEngine, CryptoError

MAGIC_BYTES = b"DAW2"
PROTOCOL_VERSION = 2
HEADER_FORMAT = ">4sHHQQH16s16s16s32s12sH"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 118 bytes
TAG_SIZE = 16
SIGNATURE_SIZE = 64
MIN_FRAME_SIZE = HEADER_SIZE + 4 + TAG_SIZE + SIGNATURE_SIZE  # 202 bytes


class WireSecurityError(CryptoError):
    """Raised when wire packet authentication, integrity, or framing fails."""


@dataclass
class DAWP2Frame:
    """Represents a DAWP-2 encrypted, authenticated binary wire packet."""
    topic: str
    source_id: uuid.UUID
    target_id: uuid.UUID
    causality_token: uuid.UUID
    timestamp_us: int
    seq_num: int
    priority: int
    flags: int
    ephemeral_public_key: bytes
    nonce: bytes
    ciphertext: bytes
    signature: bytes
    decrypted_payload: Optional[bytes] = None
    toulmin_evidence: Optional[Dict[str, Any]] = None

    def compute_aad(self) -> bytes:
        """Compute Associated Authenticated Data (AAD) encompassing routing metadata."""
        topic_bytes = self.topic.encode("utf-8")
        hdr = struct.pack(
            HEADER_FORMAT,
            MAGIC_BYTES,
            PROTOCOL_VERSION,
            self.flags,
            self.timestamp_us,
            self.seq_num,
            self.priority,
            self.causality_token.bytes,
            self.source_id.bytes,
            self.target_id.bytes,
            self.ephemeral_public_key,
            self.nonce,
            len(topic_bytes),
        )
        return hdr + topic_bytes + struct.pack(">I", len(self.ciphertext))

    def pack(self) -> bytes:
        """Serialize frame into binary DAWP-2 packet."""
        aad = self.compute_aad()
        return aad + self.ciphertext + self.signature

    @classmethod
    def unpack(cls, raw: bytes) -> DAWP2Frame:
        """Deserialize raw binary bytes into a DAWP2Frame."""
        if len(raw) < MIN_FRAME_SIZE:
            raise WireSecurityError(f"Frame length {len(raw)} below minimum {MIN_FRAME_SIZE} bytes.")

        header_data = raw[:HEADER_SIZE]
        magic, ver, flags, ts_us, seq, prio, caus_b, src_b, tgt_b, ephem_pub, nonce, topic_len = (
            struct.unpack(HEADER_FORMAT, header_data)
        )

        if magic != MAGIC_BYTES:
            raise WireSecurityError(f"Invalid magic {magic!r}, expected {MAGIC_BYTES!r}")
        if ver != PROTOCOL_VERSION:
            raise WireSecurityError(f"Unsupported protocol version {ver}, expected {PROTOCOL_VERSION}")

        topic_end = HEADER_SIZE + topic_len
        if len(raw) < topic_end + 4 + TAG_SIZE + SIGNATURE_SIZE:
            raise WireSecurityError("Frame truncated in topic or length fields.")

        topic = raw[HEADER_SIZE:topic_end].decode("utf-8")
        cipher_len = struct.unpack(">I", raw[topic_end : topic_end + 4])[0]
        cipher_start = topic_end + 4
        cipher_end = cipher_start + cipher_len

        if len(raw) != cipher_end + SIGNATURE_SIZE:
            raise WireSecurityError(
                f"Frame size mismatch: expected {cipher_end + SIGNATURE_SIZE} bytes, got {len(raw)}."
            )

        ciphertext = raw[cipher_start:cipher_end]
        sig = raw[cipher_end : cipher_end + SIGNATURE_SIZE]

        return cls(
            topic=topic,
            source_id=uuid.UUID(bytes=src_b),
            target_id=uuid.UUID(bytes=tgt_b),
            causality_token=uuid.UUID(bytes=caus_b),
            timestamp_us=ts_us,
            seq_num=seq,
            priority=prio,
            flags=flags,
            ephemeral_public_key=ephem_pub,
            nonce=nonce,
            ciphertext=ciphertext,
            signature=sig,
        )

    def verify_signature(self, sender_signing_pub: bytes) -> bool:
        """Verify the Ed25519 origin signature over the frame."""
        aad = self.compute_aad()
        pre_sig = aad + self.ciphertext
        return ComponentPKIEngine.verify(sender_signing_pub, pre_sig, self.signature)

    def decrypt(
        self, recipient_exchange_priv: bytes
    ) -> Tuple[bytes, Optional[Dict[str, Any]]]:
        """Decrypt payload envelope and unpack Toulmin evidence."""
        aad = self.compute_aad()
        plaintext = AEADCipher.decrypt_payload(
            self.ciphertext,
            recipient_exchange_priv,
            self.ephemeral_public_key,
            self.nonce,
            aad,
        )
        try:
            bundle = json.loads(plaintext.decode("utf-8"))
            payload = base64.b64decode(bundle["p"])
            evidence = bundle.get("e")
            self.decrypted_payload = payload
            self.toulmin_evidence = evidence
            return payload, evidence
        except Exception as e:
            raise WireSecurityError(f"Failed to unpack decrypted payload bundle: {e}") from e

    @classmethod
    def create(
        cls,
        topic: str,
        payload: bytes,
        source_id: uuid.UUID,
        target_id: uuid.UUID,
        recipient_exchange_pub: bytes,
        sender_signing_priv: bytes,
        toulmin_evidence: Optional[Dict[str, Any]] = None,
        causality_token: Optional[uuid.UUID] = None,
        seq_num: int = 1,
        priority: int = 100,
        flags: int = 0,
    ) -> DAWP2Frame:
        """Construct, encrypt, sign, and return a complete DAWP2Frame."""
        caus_tok = causality_token or uuid.uuid4()
        now_us = int(time.time() * 1_000_000)
        nonce = AEADCipher.generate_nonce(seq_num)

        # 1. Ephemeral X25519 keypair
        ephem_priv = x25519.X25519PrivateKey.generate()
        ephem_pub = ephem_priv.public_key().public_bytes_raw()

        # 2. Bundle payload and evidence
        bundle = {
            "p": base64.b64encode(payload).decode("ascii"),
            "e": toulmin_evidence or {},
        }
        plaintext = json.dumps(bundle, separators=(",", ":")).encode("utf-8")
        expected_cipher_len = len(plaintext) + TAG_SIZE

        # 3. Construct AAD
        topic_bytes = topic.encode("utf-8")
        hdr = struct.pack(
            HEADER_FORMAT,
            MAGIC_BYTES,
            PROTOCOL_VERSION,
            flags,
            now_us,
            seq_num,
            priority,
            caus_tok.bytes,
            source_id.bytes,
            target_id.bytes,
            ephem_pub,
            nonce,
            len(topic_bytes),
        )
        aad = hdr + topic_bytes + struct.pack(">I", expected_cipher_len)

        # 4. Derive AEAD key & Encrypt
        peer_pub = x25519.X25519PublicKey.from_public_bytes(recipient_exchange_pub)
        shared_secret = ephem_priv.exchange(peer_pub)
        symm_key = AEADCipher.derive_aead_key(shared_secret, salt=nonce)
        cipher = ChaCha20Poly1305(symm_key)
        ciphertext = cipher.encrypt(nonce, plaintext, aad)

        # 5. Sign pre-signature packet
        pre_sig = aad + ciphertext
        sig = ComponentPKIEngine.sign(sender_signing_priv, pre_sig)

        frame = cls(
            topic=topic,
            source_id=source_id,
            target_id=target_id,
            causality_token=caus_tok,
            timestamp_us=now_us,
            seq_num=seq_num,
            priority=priority,
            flags=flags,
            ephemeral_public_key=ephem_pub,
            nonce=nonce,
            ciphertext=ciphertext,
            signature=sig,
            decrypted_payload=payload,
            toulmin_evidence=toulmin_evidence,
        )
        return frame
