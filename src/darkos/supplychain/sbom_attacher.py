"""
DarkOS OCI Registry SBOM Attacher.
Attaches and retrieves CycloneDX and SPDX SBOMs as content-addressed OCI artifacts.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..control.registry_client import RegistryClient, RegistryClientError
from ..control.registry_models import OCI_EMPTY_JSON, Descriptor, OCIManifest
from .sbom_generators import CYCLONEDX_MEDIA_TYPE, SPDX_MEDIA_TYPE


def parse_repo_tag(ref: str) -> Tuple[str, str]:
    """Parse repository and tag from reference."""
    if ":" in ref:
        parts = ref.rsplit(":", 1)
        return parts[0], parts[1]
    return ref, "latest"


def get_sbom_tag(manifest_digest: str, sbom_format: str = "cyclonedx") -> str:
    """Derive standard Cosign/OCI SBOM tag: sha256-<hex>.sbom."""
    raw_hex = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest
    suffix = "" if sbom_format.lower() in ("cyclonedx", "cdx") else f"-{sbom_format.lower()}"
    return f"sha256-{raw_hex}{suffix}.sbom"


class SBOMRegistryAttacher:
    """Attaches and retrieves Software Bill of Materials documents in OCI registries."""

    @classmethod
    def attach_sbom(
        cls,
        client: RegistryClient,
        image_ref: str,
        sbom_dict: Dict[str, Any],
        sbom_format: str = "cyclonedx",
    ) -> str:
        """Serialize and attach SBOM artifact to image manifest."""
        repo, tag = parse_repo_tag(image_ref)
        _, manifest_digest = client.pull_manifest(repo, tag)

        sbom_bytes = json.dumps(sbom_dict, indent=2).encode("utf-8")
        media_type = CYCLONEDX_MEDIA_TYPE if sbom_format.lower() in ("cyclonedx", "cdx") else SPDX_MEDIA_TYPE

        blob_digest = client.push_blob(repo, sbom_bytes)
        layer_desc = Descriptor(
            media_type=media_type,
            digest=blob_digest,
            size=len(sbom_bytes),
            annotations={
                "org.opencontainers.image.title": f"sbom.{sbom_format}.json",
                "org.opencontainers.image.format": sbom_format,
            },
        )

        empty_bytes = b"{}"
        cfg_digest = client.push_blob(repo, empty_bytes)
        cfg_desc = Descriptor(
            media_type=OCI_EMPTY_JSON,
            digest=cfg_digest,
            size=len(empty_bytes),
        )

        sbom_manifest = OCIManifest(
            config=cfg_desc,
            layers=[layer_desc],
            annotations={"dev.cosignproject.cosign/target": manifest_digest},
        )

        sbom_tag = get_sbom_tag(manifest_digest, sbom_format)
        client.push_manifest(repo, sbom_tag, sbom_manifest)
        return sbom_tag

    @classmethod
    def fetch_sbom(
        cls,
        client: RegistryClient,
        image_ref: str,
        sbom_format: str = "cyclonedx",
    ) -> Optional[Dict[str, Any]]:
        """Retrieve attached SBOM document for image reference."""
        repo, tag = parse_repo_tag(image_ref)
        try:
            _, manifest_digest = client.pull_manifest(repo, tag)
            sbom_tag = get_sbom_tag(manifest_digest, sbom_format)
            sbom_manifest, _ = client.pull_manifest(repo, sbom_tag)
            if not sbom_manifest.layers:
                return None
            blob_bytes = client.pull_blob(repo, sbom_manifest.layers[0].digest)
            return json.loads(blob_bytes.decode("utf-8"))
        except (RegistryClientError, Exception):
            return None
