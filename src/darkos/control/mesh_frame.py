"""
DarkOS Control Layer: DarkAgent Binary Wire Packet (DAWP-1) Codec.
Implements Standard 47 (DarkAgent Comms Protocol & Wire DSL).
"""

from dataclasses import dataclass
import hashlib
import hmac
import struct
import time
from typing import Optional
import uuid


class WireProtocolError(Exception):
    """Raised when DAWP frame binary serialization, deserialization, or validation fails."""
    pass


HEADER_FORMAT = ">4sHHQB3sHH16s16s16s"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)  # 72 bytes
MAGIC_BYTES = b"DAWP"
PROTOCOL_VERSION = 1


@dataclass
class DAWPFrame:
    """Represents a structured binary DarkAgent Wire Packet (DAWP-1)."""
    topic: str
    payload: bytes
    source_id: uuid.UUID
    target_id: uuid.UUID
    causality_token: uuid.UUID = None
    timestamp_us: int = 0
    priority: int = 100
    flags: int = 0
    compression: int = 0
    toulmin_hash: bytes = b"\x00" * 32
    signature: bytes = b"\x00" * 32

    def __post_init__(self) -> None:
        if self.causality_token is None:
            self.causality_token = uuid.uuid4()
        if self.timestamp_us == 0:
            self.timestamp_us = int(time.time() * 1_000_000)
        if len(self.toulmin_hash) != 32:
            raise WireProtocolError("Toulmin backing hash must be exactly 32 bytes")
        if len(self.signature) != 32:
            raise WireProtocolError("Signature must be exactly 32 bytes")

    @staticmethod
    def compute_toulmin_hash(evidence: str) -> bytes:
        """Computes a SHA-256 binary digest of empirical Toulmin backing evidence."""
        return hashlib.sha256(evidence.encode("utf-8")).digest()

    def pack(self, secret: bytes = b"") -> bytes:
        """Serializes the frame into a binary DAWP-1 packet."""
        topic_bytes = self.topic.encode("utf-8")
        if len(topic_bytes) > 65535:
            raise WireProtocolError("Topic string exceeds maximum length of 65535 bytes")

        header_bytes = struct.pack(
            HEADER_FORMAT,
            MAGIC_BYTES,
            PROTOCOL_VERSION,
            self.flags,
            self.timestamp_us,
            self.priority,
            b"\x00\x00\x00",
            len(topic_bytes),
            self.compression,
            self.causality_token.bytes,
            self.source_id.bytes,
            self.target_id.bytes,
        )

        payload_len_bytes = struct.pack(">I", len(self.payload))
        pre_sig = header_bytes + topic_bytes + payload_len_bytes + self.payload + self.toulmin_hash

        if secret:
            sig = hmac.new(secret, pre_sig, hashlib.sha256).digest()
        else:
            sig = self.signature

        return pre_sig + sig

    @classmethod
    def unpack(cls, raw: bytes, secret: bytes = b"") -> "DAWPFrame":
        """Deserializes a binary DAWP-1 packet into a DAWPFrame."""
        if len(raw) < HEADER_SIZE + 4 + 32 + 32:  # Min 140 bytes
            raise WireProtocolError(f"Raw frame length {len(raw)} is below minimum 140 bytes")

        header_fields = struct.unpack(HEADER_FORMAT, raw[:HEADER_SIZE])
        magic, ver, flags, ts_us, prio, _, topic_len, comp, caus_b, src_b, tgt_b = header_fields

        if magic != MAGIC_BYTES:
            raise WireProtocolError(f"Invalid magic bytes {magic!r}, expected {MAGIC_BYTES!r}")
        if ver != PROTOCOL_VERSION:
            raise WireProtocolError(f"Unsupported protocol version {ver}, expected {PROTOCOL_VERSION}")

        offset = HEADER_SIZE
        if len(raw) < offset + topic_len + 4 + 32 + 32:
            raise WireProtocolError("Truncated frame while reading topic")

        topic = raw[offset:offset + topic_len].decode("utf-8", errors="replace")
        offset += topic_len

        payload_len = struct.unpack(">I", raw[offset:offset + 4])[0]
        offset += 4

        expected_total = offset + payload_len + 32 + 32
        if len(raw) != expected_total:
            raise WireProtocolError(f"Frame length mismatch: expected {expected_total}, got {len(raw)}")

        payload = raw[offset:offset + payload_len]
        offset += payload_len

        toulmin_hash = raw[offset:offset + 32]
        offset += 32

        sig = raw[offset:offset + 32]

        if secret:
            pre_sig = raw[:offset]
            expected_sig = hmac.new(secret, pre_sig, hashlib.sha256).digest()
            if not hmac.compare_digest(sig, expected_sig):
                raise WireProtocolError("HMAC signature verification failed")

        return cls(
            topic=topic,
            payload=payload,
            source_id=uuid.UUID(bytes=src_b),
            target_id=uuid.UUID(bytes=tgt_b),
            causality_token=uuid.UUID(bytes=caus_b),
            timestamp_us=ts_us,
            priority=prio,
            flags=flags,
            compression=comp,
            toulmin_hash=toulmin_hash,
            signature=sig,
        )
