"""
DarkOS Cryptographic Models & Schemas.
Implements Standard 01, Standard 29, and Standard 43 for Component PKI.
"""

from __future__ import annotations

import base64
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from enum import Enum
import json
from typing import Any, Dict, List, Optional


class KeyType(str, Enum):
    """Supported cryptographic asymmetric key primitives."""
    ED25519 = "ed25519"
    X25519 = "x25519"


@dataclass
class KeyPair:
    """Asymmetric keypair container with serialization and zeroization helpers."""
    key_type: KeyType
    public_bytes: bytes
    private_bytes: Optional[bytes] = None

    def public_hex(self) -> str:
        """Hexadecimal encoded public key."""
        return self.public_bytes.hex()

    def private_hex(self) -> Optional[str]:
        """Hexadecimal encoded private key."""
        return self.private_bytes.hex() if self.private_bytes else None

    def public_b64(self) -> str:
        """URL-safe Base64 encoded public key."""
        return base64.urlsafe_b64encode(self.public_bytes).decode("ascii")

    def private_b64(self) -> Optional[str]:
        """URL-safe Base64 encoded private key."""
        return (
            base64.urlsafe_b64encode(self.private_bytes).decode("ascii")
            if self.private_bytes
            else None
        )

    def zeroize(self) -> None:
        """Zeroize in-memory private key bytes to mitigate memory scraping."""
        if self.private_bytes and isinstance(self.private_bytes, bytearray):
            for i in range(len(self.private_bytes)):
                self.private_bytes[i] = 0
        self.private_bytes = None


@dataclass
class ComponentIdentityDocument:
    """Formal Component Identity Document (CID) for sovereign mesh actors."""
    component_id: str
    name: str
    domain: str
    stratum: int
    signing_public_key: str
    exchange_public_key: str
    issued_at: str
    expires_at: str
    capabilities: List[str] = field(default_factory=list)
    issuer_id: str = ""
    issuer_signature: str = ""

    def canonical_dict(self) -> Dict[str, Any]:
        """Deterministic dictionary representation excluding signature for signing."""
        return {
            "capabilities": sorted(self.capabilities),
            "component_id": self.component_id,
            "domain": self.domain,
            "exchange_public_key": self.exchange_public_key,
            "expires_at": self.expires_at,
            "issued_at": self.issued_at,
            "issuer_id": self.issuer_id,
            "name": self.name,
            "signing_public_key": self.signing_public_key,
            "stratum": self.stratum,
        }

    def canonical_payload(self) -> bytes:
        """Deterministic canonical UTF-8 JSON payload used for signature generation/verification."""
        return json.dumps(
            self.canonical_dict(),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")

    def to_dict(self) -> Dict[str, Any]:
        """Serialize complete document with signature to dictionary."""
        d = self.canonical_dict()
        d["issuer_signature"] = self.issuer_signature
        return d

    def to_json(self, indent: Optional[int] = 2) -> str:
        """Serialize complete document to JSON string."""
        return json.dumps(self.to_dict(), indent=indent, sort_keys=True)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ComponentIdentityDocument:
        """Instantiate document from dictionary."""
        return cls(
            component_id=data["component_id"],
            name=data["name"],
            domain=data["domain"],
            stratum=int(data["stratum"]),
            signing_public_key=data["signing_public_key"],
            exchange_public_key=data["exchange_public_key"],
            issued_at=data["issued_at"],
            expires_at=data["expires_at"],
            capabilities=data.get("capabilities", []),
            issuer_id=data.get("issuer_id", ""),
            issuer_signature=data.get("issuer_signature", ""),
        )

    @classmethod
    def from_json(cls, json_str: str) -> ComponentIdentityDocument:
        """Instantiate document from JSON string."""
        return cls.from_dict(json.loads(json_str))

    def is_expired(self, reference_time: Optional[datetime] = None) -> bool:
        """Evaluate if the identity document has expired."""
        ref = reference_time or datetime.now(timezone.utc)
        try:
            exp = datetime.fromisoformat(self.expires_at)
            if exp.tzinfo is None:
                exp = exp.replace(tzinfo=timezone.utc)
            return ref >= exp
        except (TypeError, ValueError):
            return True  # unparseable expiry is treated as expired (fail closed)


@dataclass
class TrustAnchor:
    """Genesis root trust anchor public credentials."""
    root_id: str
    name: str
    signing_public_key: str
    created_at: str

    def to_dict(self) -> Dict[str, Any]:
        """Serialize trust anchor to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> TrustAnchor:
        """Instantiate trust anchor from dictionary."""
        return cls(
            root_id=data["root_id"],
            name=data["name"],
            signing_public_key=data["signing_public_key"],
            created_at=data["created_at"],
        )
