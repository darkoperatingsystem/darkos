"""
DarkOS Sigstore Simple Signing Payload Codec.
Implements RFC 8785 canonical JSON container signature format.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import time
from typing import Any, Dict, Optional

from ..control.registry_models import canonical_json, validate_digest

COSIGN_SIG_TYPE = "atomic container signature"


class SigningPayloadError(Exception):
    """Raised when signing payload construction or parsing fails."""


@dataclass
class CosignCritical:
    """Critical identity and image binding in Cosign Simple Signing format."""
    identity: str
    image_digest: str
    sig_type: str = COSIGN_SIG_TYPE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "identity": {"docker-reference": self.identity},
            "image": {"docker-manifest-digest": self.image_digest},
            "type": self.sig_type,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CosignCritical:
        identity = data.get("identity", {}).get("docker-reference")
        image_digest = data.get("image", {}).get("docker-manifest-digest")
        sig_type = data.get("type", COSIGN_SIG_TYPE)
        if not identity or not image_digest:
            raise SigningPayloadError("Missing required critical identity or image digest.")
        if not validate_digest(image_digest):
            raise SigningPayloadError(f"Invalid image digest format: {image_digest}")
        return cls(identity=identity, image_digest=image_digest, sig_type=sig_type)


@dataclass
class CosignPayload:
    """Full Sigstore Simple Signing payload envelope."""
    critical: CosignCritical
    optional: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {"critical": self.critical.to_dict()}
        if self.optional:
            res["optional"] = self.optional
        return res

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> CosignPayload:
        critical_data = data.get("critical")
        if not critical_data:
            raise SigningPayloadError("Payload missing critical block.")
        critical = CosignCritical.from_dict(critical_data)
        optional = data.get("optional", {})
        return cls(critical=critical, optional=optional)

    @classmethod
    def from_bytes(cls, raw: bytes) -> CosignPayload:
        try:
            data = json.loads(raw.decode("utf-8"))
            return cls.from_dict(data)
        except Exception as e:
            raise SigningPayloadError(f"Failed to parse Cosign payload: {e}") from e


def build_cosign_payload(
    image_ref: str,
    manifest_digest: str,
    optional: Optional[Dict[str, Any]] = None,
) -> bytes:
    """Construct deterministic canonical JSON payload binding reference to digest."""
    opt = optional.copy() if optional else {}
    if "timestamp" not in opt:
        opt["timestamp"] = int(time.time())
    if "creator" not in opt:
        opt["creator"] = "DarkOS-Component-PKI"
    critical = CosignCritical(identity=image_ref, image_digest=manifest_digest)
    payload = CosignPayload(critical=critical, optional=opt)
    return payload.to_bytes()


def parse_cosign_payload(raw: bytes) -> CosignPayload:
    """Parse raw bytes into CosignPayload."""
    return CosignPayload.from_bytes(raw)
