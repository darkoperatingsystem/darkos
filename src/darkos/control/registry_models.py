"""
DarkOS OCI Image Specification Data Models & Descriptors.
Adheres to OCI Image Format Specification v1.0 & v1.1.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import hashlib
import json
import re
from typing import Any, Dict, List, Optional

DIGEST_REGEX = re.compile(r"^sha256:[a-f0-9]{64}$")

OCI_MANIFEST_V1 = "application/vnd.oci.image.manifest.v1+json"
OCI_INDEX_V1 = "application/vnd.oci.image.index.v1+json"
OCI_LAYER_TAR_GZIP = "application/vnd.oci.image.layer.v1.tar+gzip"
OCI_LAYER_TAR = "application/vnd.oci.image.layer.v1.tar"
OCI_CONFIG_JSON = "application/vnd.oci.image.config.v1+json"
OCI_EMPTY_JSON = "application/vnd.oci.empty.v1+json"


def canonical_json(data: Any) -> bytes:
    """Serialize data into deterministic canonical JSON (RFC 8785)."""
    return json.dumps(data, sort_keys=True, separators=(",", ":")).encode("utf-8")


def compute_sha256_digest(data: bytes) -> str:
    """Calculate content-addressable SHA-256 digest string."""
    return f"sha256:{hashlib.sha256(data).hexdigest()}"


def validate_digest(digest: str) -> bool:
    """Verify that a digest conforms strictly to sha256 hex format."""
    return bool(DIGEST_REGEX.match(digest))


@dataclass
class Descriptor:
    """OCI Content Descriptor pointing to a content-addressable blob or manifest."""
    media_type: str
    digest: str
    size: int
    urls: Optional[List[str]] = None
    annotations: Optional[Dict[str, str]] = None
    data: Optional[str] = None
    artifact_type: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {
            "mediaType": self.media_type,
            "digest": self.digest,
            "size": self.size,
        }
        if self.urls:
            res["urls"] = self.urls
        if self.annotations:
            res["annotations"] = self.annotations
        if self.data:
            res["data"] = self.data
        if self.artifact_type:
            res["artifactType"] = self.artifact_type
        return res

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> Descriptor:
        return cls(
            media_type=data.get("mediaType", ""),
            digest=data.get("digest", ""),
            size=int(data.get("size", 0)),
            urls=data.get("urls"),
            annotations=data.get("annotations"),
            data=data.get("data"),
            artifact_type=data.get("artifactType"),
        )


@dataclass
class OCIManifest:
    """OCI Image Manifest describing layers, configuration, and annotations."""
    config: Descriptor
    layers: List[Descriptor] = field(default_factory=list)
    schema_version: int = 2
    media_type: str = OCI_MANIFEST_V1
    annotations: Optional[Dict[str, str]] = None
    artifact_type: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {
            "schemaVersion": self.schema_version,
            "mediaType": self.media_type,
            "config": self.config.to_dict(),
            "layers": [layer.to_dict() for layer in self.layers],
        }
        if self.annotations:
            res["annotations"] = self.annotations
        if self.artifact_type:
            res["artifactType"] = self.artifact_type
        return res

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict())

    def digest(self) -> str:
        return compute_sha256_digest(self.to_bytes())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> OCIManifest:
        config_desc = Descriptor.from_dict(data.get("config", {}))
        layers = [Descriptor.from_dict(l) for l in data.get("layers", [])]
        return cls(
            config=config_desc,
            layers=layers,
            schema_version=data.get("schemaVersion", 2),
            media_type=data.get("mediaType", OCI_MANIFEST_V1),
            annotations=data.get("annotations"),
            artifact_type=data.get("artifactType"),
        )

    @classmethod
    def from_bytes(cls, raw: bytes) -> OCIManifest:
        return cls.from_dict(json.loads(raw.decode("utf-8")))


@dataclass
class OCIIndex:
    """OCI Image Index referencing multiple architecture or platform manifests."""
    manifests: List[Descriptor] = field(default_factory=list)
    schema_version: int = 2
    media_type: str = OCI_INDEX_V1
    annotations: Optional[Dict[str, str]] = None

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {
            "schemaVersion": self.schema_version,
            "mediaType": self.media_type,
            "manifests": [m.to_dict() for m in self.manifests],
        }
        if self.annotations:
            res["annotations"] = self.annotations
        return res

    def to_bytes(self) -> bytes:
        return canonical_json(self.to_dict())

    def digest(self) -> str:
        return compute_sha256_digest(self.to_bytes())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> OCIIndex:
        manifests = [Descriptor.from_dict(m) for m in data.get("manifests", [])]
        return cls(
            manifests=manifests,
            schema_version=data.get("schemaVersion", 2),
            media_type=data.get("mediaType", OCI_INDEX_V1),
            annotations=data.get("annotations"),
        )
