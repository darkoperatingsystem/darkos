"""
DarkOS CycloneDX 1.5 & SPDX 2.3 SBOM Generators.
Generates schema-compliant, content-addressable software bill of materials.
"""

from __future__ import annotations

from datetime import datetime, timezone
import re
from typing import Any, Dict, List, Optional
import uuid

from .sbom_extractors import ComponentInfo

CYCLONEDX_MEDIA_TYPE = "application/vnd.cyclonedx+json"
SPDX_MEDIA_TYPE = "application/spdx+json"


def sanitize_spdx_id(val: str) -> str:
    """Sanitize string for use in SPDXRef identifiers."""
    return re.sub(r"[^a-zA-Z0-9.\-]", "-", val)


class CycloneDXGenerator:
    """Generates schema-valid CycloneDX 1.5 JSON documents."""

    @staticmethod
    def generate(
        components: List[ComponentInfo],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        meta = metadata or {}
        now_iso = datetime.now(timezone.utc).isoformat()
        main_comp = {
            "type": meta.get("type", "application"),
            "name": meta.get("name", "darkos-appliance"),
            "version": meta.get("version", "latest"),
            "bom-ref": f"{meta.get('name', 'darkos-appliance')}@{meta.get('version', 'latest')}",
        }

        cdx_components: List[Dict[str, Any]] = []
        for c in components:
            item: Dict[str, Any] = {
                "type": "library",
                "name": c.name,
                "version": c.version,
                "purl": c.purl,
                "bom-ref": c.purl,
            }
            if c.hashes:
                item["hashes"] = [
                    {"alg": alg.replace("-", "").upper() if alg != "SHA-256" else "SHA-256", "content": val}
                    for alg, val in c.hashes.items()
                ]
            if c.license:
                item["licenses"] = [{"license": {"id": c.license}}]
            if c.description:
                item["description"] = c.description
            cdx_components.append(item)

        return {
            "bomFormat": "CycloneDX",
            "specVersion": "1.5",
            "serialNumber": f"urn:uuid:{uuid.uuid4()}",
            "version": 1,
            "metadata": {
                "timestamp": now_iso,
                "tools": [{"vendor": "DarkOS", "name": "darkos-sbom", "version": "1.50.0"}],
                "component": main_comp,
            },
            "components": cdx_components,
        }


class SPDXGenerator:
    """Generates schema-valid SPDX 2.3 JSON documents."""

    @staticmethod
    def generate(
        components: List[ComponentInfo],
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        meta = metadata or {}
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        doc_name = meta.get("name", "darkos-appliance")

        packages: List[Dict[str, Any]] = []
        relationships: List[Dict[str, Any]] = []

        for c in components:
            pkg_id = f"SPDXRef-Package-{sanitize_spdx_id(c.name)}-{sanitize_spdx_id(c.version)}"
            checksums: List[Dict[str, str]] = []
            for alg, val in c.hashes.items():
                spdx_alg = alg.replace("-", "").upper()
                if spdx_alg == "SHA256":
                    spdx_alg = "SHA256"
                checksums.append({"algorithm": spdx_alg, "checksumValue": val})

            pkg: Dict[str, Any] = {
                "SPDXID": pkg_id,
                "name": c.name,
                "versionInfo": c.version,
                "downloadLocation": "NOASSERTION",
                "filesAnalyzed": False,
                "licenseConcluded": c.license or "NOASSERTION",
                "licenseDeclared": c.license or "NOASSERTION",
                "externalRefs": [
                    {
                        "referenceCategory": "PACKAGE-MANAGER",
                        "referenceType": "purl",
                        "referenceLocator": c.purl,
                    }
                ],
            }
            if checksums:
                pkg["checksums"] = checksums
            packages.append(pkg)

            relationships.append({
                "spdxElementId": "SPDXRef-DOCUMENT",
                "relationshipType": "DESCRIBES",
                "relatedSpdxElement": pkg_id,
            })

        return {
            "spdxVersion": "SPDX-2.3",
            "dataLicense": "CC0-1.0",
            "SPDXID": "SPDXRef-DOCUMENT",
            "name": doc_name,
            "documentNamespace": f"https://darkos.factory/spdx/{uuid.uuid4()}",
            "creationInfo": {
                "created": now_iso,
                "creators": ["Tool: darkos-sbom-1.50.0", "Organization: Dark Software Factory"],
            },
            "packages": packages,
            "relationships": relationships,
        }
