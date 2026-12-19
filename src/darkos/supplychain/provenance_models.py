"""
DarkOS in-toto Statement v1 and SLSA Provenance v1.0 Data Models.
Implements RFC 8785 canonical JSON serialization and DSSE PAE encoding.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
import json
from typing import Any, Dict, List, Optional

from ..control.registry_models import canonical_json

IN_TOTO_STATEMENT_V1 = "https://in-toto.io/Statement/v1"
SLSA_PREDICATE_V1 = "https://slsa.dev/provenance/v1"
DSSE_PAYLOAD_TYPE = "application/vnd.in-toto+json"


def dsse_pae(payload_type: str, payload_bytes: bytes) -> bytes:
    """Pre-Authentication Encoding for DSSE v1 envelope signature generation."""
    pt_bytes = payload_type.encode("utf-8")
    header = f"DSSEv1 {len(pt_bytes)} ".encode("utf-8") + pt_bytes
    return header + f" {len(payload_bytes)} ".encode("utf-8") + payload_bytes


@dataclass
class ResourceDescriptor:
    """Descriptor for an artifact, dependency, or source repository."""
    name: str
    uri: Optional[str] = None
    digest: Dict[str, str] = field(default_factory=dict)
    content: Optional[str] = None
    annotations: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {"name": self.name}
        if self.uri:
            res["uri"] = self.uri
        if self.digest:
            res["digest"] = self.digest
        if self.content:
            res["content"] = self.content
        if self.annotations:
            res["annotations"] = self.annotations
        return res

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> ResourceDescriptor:
        return cls(
            name=data.get("name", ""),
            uri=data.get("uri"),
            digest=data.get("digest", {}),
            content=data.get("content"),
            annotations=data.get("annotations", {}),
        )


@dataclass
class BuildDefinition:
    """SLSA v1.0 BuildDefinition specifying how the artifact was produced."""
    build_type: str
    external_parameters: Dict[str, Any] = field(default_factory=dict)
    internal_parameters: Dict[str, Any] = field(default_factory=dict)
    resolved_dependencies: List[ResourceDescriptor] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "buildType": self.build_type,
            "externalParameters": self.external_parameters,
            "internalParameters": self.internal_parameters,
            "resolvedDependencies": [d.to_dict() for d in self.resolved_dependencies],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> BuildDefinition:
        deps = [ResourceDescriptor.from_dict(d) for d in data.get("resolvedDependencies", [])]
        return cls(
            build_type=data.get("buildType", ""),
            external_parameters=data.get("externalParameters", {}),
            internal_parameters=data.get("internalParameters", {}),
            resolved_dependencies=deps,
        )


@dataclass
class RunDetails:
    """SLSA v1.0 RunDetails containing invocation metadata and builder identity."""
    builder: Dict[str, Any] = field(default_factory=dict)
    metadata: Dict[str, Any] = field(default_factory=dict)
    byproducts: List[ResourceDescriptor] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {
            "builder": self.builder,
            "metadata": self.metadata,
        }
        if self.byproducts:
            res["byproducts"] = [b.to_dict() for b in self.byproducts]
        return res

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> RunDetails:
        byproducts = [ResourceDescriptor.from_dict(b) for b in data.get("byproducts", [])]
        return cls(
            builder=data.get("builder", {}),
            metadata=data.get("metadata", {}),
            byproducts=byproducts,
        )


@dataclass
class InTotoStatement:
    """in-toto Statement v1 enclosing an SLSA Provenance v1.0 predicate."""
    subject: List[ResourceDescriptor]
    predicate: Dict[str, Any]
    _type: str = IN_TOTO_STATEMENT_V1
    predicate_type: str = SLSA_PREDICATE_V1

    def to_dict(self) -> Dict[str, Any]:
        return {
            "_type": self._type,
            "subject": [s.to_dict() for s in self.subject],
            "predicateType": self.predicate_type,
            "predicate": self.predicate,
        }

    def to_canonical_bytes(self) -> bytes:
        return canonical_json(self.to_dict())

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> InTotoStatement:
        subjects = [ResourceDescriptor.from_dict(s) for s in data.get("subject", [])]
        return cls(
            subject=subjects,
            predicate=data.get("predicate", {}),
            _type=data.get("_type", IN_TOTO_STATEMENT_V1),
            predicate_type=data.get("predicateType", SLSA_PREDICATE_V1),
        )


@dataclass
class DSSESignature:
    """Individual signature entry inside a DSSE envelope."""
    keyid: str
    sig: str

    def to_dict(self) -> Dict[str, str]:
        return {"keyid": self.keyid, "sig": self.sig}


@dataclass
class DSSEEnvelope:
    """Dead Simple Signing Envelope (DSSE) wrapping an in-toto statement."""
    payload: str
    signatures: List[DSSESignature] = field(default_factory=list)
    payload_type: str = DSSE_PAYLOAD_TYPE

    def to_dict(self) -> Dict[str, Any]:
        return {
            "payloadType": self.payload_type,
            "payload": self.payload,
            "signatures": [s.to_dict() for s in self.signatures],
        }

    def decode_payload(self) -> bytes:
        return base64.b64decode(self.payload.encode("ascii"))

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> DSSEEnvelope:
        sigs = [DSSESignature(keyid=s.get("keyid", ""), sig=s.get("sig", "")) for s in data.get("signatures", [])]
        return cls(
            payload=data.get("payload", ""),
            signatures=sigs,
            payload_type=data.get("payloadType", DSSE_PAYLOAD_TYPE),
        )
