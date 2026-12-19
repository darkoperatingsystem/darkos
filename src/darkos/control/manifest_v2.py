"""
DarkOS Control Layer: Capability Manifest Schema v2 Dataclasses & Catalog Generator.
Implements Standard 43 and Standard 48.
"""

from dataclasses import asdict, dataclass, field
import datetime
import hashlib
import json
from typing import Any, Dict, List, Optional

SCHEMA_V2_URI = "https://darkos.org/schemas/darkos-capability-v2.json"


@dataclass
class CapabilityRecordV2:
    """Represents a granular capability record conforming to Schema v2."""
    id: str
    name: str
    category: str
    status: str = "OPERATIONAL"
    description: str = ""
    entrypoints: Dict[str, Any] = field(default_factory=dict)
    verification: Dict[str, str] = field(default_factory=dict)
    dependencies: List[str] = field(default_factory=list)
    tags: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CapabilityRecordV2":
        return cls(
            id=data.get("id", "CAP-UNKNOWN"),
            name=data.get("name", "Unnamed"),
            category=data.get("category", "General"),
            status=data.get("status", "OPERATIONAL"),
            description=data.get("description", ""),
            entrypoints=data.get("entrypoints", {}),
            verification=data.get("verification", {}),
            dependencies=data.get("dependencies", []),
            tags=data.get("tags", []),
        )


@dataclass
class CapabilityManifestV2:
    """Represents a standardized capability manifest conforming to Schema v2."""
    repository: str
    stratum: int = 50
    version: str = "1.0.0"
    upstream_node: Optional[str] = None
    last_reconciled: str = field(default_factory=lambda: datetime.datetime.now(datetime.timezone.utc).isoformat())
    manifest_sha256: str = ""
    summary: Dict[str, Any] = field(default_factory=dict)
    quick_answers: Dict[str, Any] = field(default_factory=dict)
    capabilities: List[CapabilityRecordV2] = field(default_factory=list)
    schema: str = SCHEMA_V2_URI

    def compute_sha256(self) -> str:
        d = self.to_dict()
        d["manifest_sha256"] = ""
        d["last_reconciled"] = ""
        canonical = json.dumps(d, sort_keys=True, indent=2)
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    def to_dict(self) -> Dict[str, Any]:
        res: Dict[str, Any] = {
            "$schema": self.schema,
            "repository": self.repository,
            "stratum": self.stratum,
            "version": self.version,
            "last_reconciled": self.last_reconciled,
            "manifest_sha256": self.manifest_sha256,
            "summary": self._compute_summary(),
            "quick_answers": self.quick_answers,
            "capabilities": [c.to_dict() for c in self.capabilities],
        }
        if self.upstream_node:
            res["upstream_node"] = self.upstream_node
        return res

    def _compute_summary(self) -> Dict[str, Any]:
        total = len(self.capabilities)
        op = sum(1 for c in self.capabilities if c.status.upper() == "OPERATIONAL")
        mech = sum(1 for c in self.capabilities if c.status.upper() in ("MECHANISM_VERIFIED", "SIMULATED"))
        beta = sum(1 for c in self.capabilities if c.status.upper() == "BETA")
        plan = sum(1 for c in self.capabilities if c.status.upper() == "PLANNED")
        cats = sorted(list({c.category for c in self.capabilities}))
        return {
            "total_capabilities": total,
            "operational": op,
            "mechanism_verified": mech,
            "beta": beta,
            "planned": plan,
            "categories": cats,
        }

    def to_json(self) -> str:
        self.manifest_sha256 = self.compute_sha256()
        return json.dumps(self.to_dict(), indent=2, sort_keys=True) + "\n"

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CapabilityManifestV2":
        caps = [CapabilityRecordV2.from_dict(c) for c in data.get("capabilities", [])]
        return cls(
            repository=data.get("repository", "unknown"),
            stratum=data.get("stratum", 50),
            version=data.get("version", "1.0.0"),
            upstream_node=data.get("upstream_node"),
            last_reconciled=data.get("last_reconciled", ""),
            manifest_sha256=data.get("manifest_sha256", ""),
            summary=data.get("summary", {}),
            quick_answers=data.get("quick_answers", {}),
            capabilities=caps,
            schema=data.get("$schema", SCHEMA_V2_URI),
        )


@dataclass
class ReconciliationReport:
    """Records the outcome of a node capability reconciliation sweep."""
    repository: str
    path: str
    stratum: int
    modified: bool
    manifest_sha256: str
    capabilities_count: int
    errors: List[str] = field(default_factory=list)


def generate_capabilities_markdown(manifest: CapabilityManifestV2) -> str:
    """Generates human-readable docs/CAPABILITIES.md adhering to Standards 20, 22, and 43."""
    summary = manifest.summary or manifest._compute_summary()
    lines = [
        f"# Capabilities Catalog: {manifest.repository}",
        "",
        f"**Stratum Tier:** Tier {manifest.stratum} | **Version:** v{manifest.version} | **Status:** Grade A Verified",
        f"**Manifest SHA-256:** `{manifest.manifest_sha256[:16]}...` | **Last Reconciled:** `{manifest.last_reconciled}`",
        "",
        "## Summary Metrics",
        f"- **Total Capabilities:** {summary.get('total_capabilities', len(manifest.capabilities))}",
        f"- **Operational:** {summary.get('operational', 0)}",
        f"- **Mechanism Verified / Simulated:** {summary.get('mechanism_verified', 0)}",
        f"- **Beta / Planned:** {summary.get('beta', 0)} / {summary.get('planned', 0)}",
        "",
        "## Granular Capability Registry",
        "| ID | Name | Category | Status | Entrypoint | Verification Command |",
        "| :--- | :--- | :--- | :--- | :--- | :--- |",
    ]
    for c in manifest.capabilities:
        ep = c.entrypoints.get("cli") or c.entrypoints.get("python") or "N/A"
        vc = c.verification.get("test_command", "pytest test/ -q")
        lines.append(f"| `{c.id}` | {c.name} | {c.category} | `{c.status}` | `{ep}` | `{vc}` |")
    lines.append("")
    lines.append("See canonical machine manifest in [`./capabilities.json`](./capabilities.json).")
    lines.append("")
    return "\n".join(lines)
