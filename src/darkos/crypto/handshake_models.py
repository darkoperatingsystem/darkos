"""
DarkOS Handshake Data Models & Protocol Messages.
Defines ClientHello, ServerChallenge, ClientAuth, and SessionContext for mutual attestation.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Dict

from .identity import CryptoError
from .models import ComponentIdentityDocument


class HandshakeError(CryptoError):
    """Raised when mutual authentication, attestation, or handshake negotiation fails."""


class StratumPrivilegeError(HandshakeError):
    """Raised when an unapproved lower stratum component attempts unauthorized attestation."""


class HandshakeState(str, Enum):
    """Lifecycle states of the mutual attestation handshake."""
    INITIAL = "initial"
    HELLO_SENT = "hello_sent"
    CHALLENGE_SENT = "challenge_sent"
    AUTHENTICATED = "authenticated"
    FAILED = "failed"


@dataclass
class ClientHello:
    """Step 1: Client initiates handshake with ephemeral key, CID, and nonce."""
    ephemeral_public_key: str
    client_cid: ComponentIdentityDocument
    nonce_a: str
    timestamp_us: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ephemeral_public_key": self.ephemeral_public_key,
            "client_cid": self.client_cid.to_dict(),
            "nonce_a": self.nonce_a,
            "timestamp_us": self.timestamp_us,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ClientHello:
        return cls(
            ephemeral_public_key=data["ephemeral_public_key"],
            client_cid=ComponentIdentityDocument.from_dict(data["client_cid"]),
            nonce_a=data["nonce_a"],
            timestamp_us=data["timestamp_us"],
        )


@dataclass
class ServerChallenge:
    """Step 2: Server responds with challenge, server CID, and signed attestation."""
    ephemeral_public_key: str
    server_cid: ComponentIdentityDocument
    nonce_b: str
    timestamp_us: int
    server_signature: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "ephemeral_public_key": self.ephemeral_public_key,
            "server_cid": self.server_cid.to_dict(),
            "nonce_b": self.nonce_b,
            "timestamp_us": self.timestamp_us,
            "server_signature": self.server_signature,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ServerChallenge:
        return cls(
            ephemeral_public_key=data["ephemeral_public_key"],
            server_cid=ComponentIdentityDocument.from_dict(data["server_cid"]),
            nonce_b=data["nonce_b"],
            timestamp_us=data["timestamp_us"],
            server_signature=data["server_signature"],
        )


@dataclass
class ClientAuth:
    """Step 3: Client completes mutual attestation with signed response."""
    client_signature: str
    timestamp_us: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "client_signature": self.client_signature,
            "timestamp_us": self.timestamp_us,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ClientAuth:
        return cls(
            client_signature=data["client_signature"],
            timestamp_us=data["timestamp_us"],
        )


@dataclass
class SessionContext:
    """Active mutually authenticated cryptographic session."""
    session_id: str
    local_component_id: str
    peer_cid: ComponentIdentityDocument
    session_key: bytes
    outbound_seq: int = 1
    inbound_seq: int = 0
    established_at: float = 0.0

    def next_outbound_seq(self) -> int:
        seq = self.outbound_seq
        self.outbound_seq += 1
        return seq

    def zeroize(self) -> None:
        if isinstance(self.session_key, bytearray):
            for i in range(len(self.session_key)):
                self.session_key[i] = 0
        self.session_key = b""
