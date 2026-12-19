"""
DarkOS OCI Registry Provenance Attestation Attacher.
Stores and retrieves signed in-toto/DSSE build provenance envelopes as content-addressed OCI artifacts.
"""

from __future__ import annotations

import json
from typing import Any, Dict, Optional, Tuple

from ..control.registry_client import RegistryClient, RegistryClientError
from ..control.registry_models import OCI_EMPTY_JSON, Descriptor, OCIManifest

DSSE_MEDIA_TYPE = "application/vnd.dsse.envelope.v1+json"


def parse_repo_tag(ref: str) -> Tuple[str, str]:
    """Parse repository and tag from image reference."""
    if ":" in ref:
        parts = ref.rsplit(":", 1)
        return parts[0], parts[1]
    return ref, "latest"


def get_attestation_tag(manifest_digest: str) -> str:
    """Format standard Cosign/in-toto attestation tag: sha256-<hex>.att."""
    raw_hex = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest
    return f"sha256-{raw_hex}.att"


class ProvenanceRegistryAttacher:
    """Attaches and retrieves SLSA Provenance DSSE envelopes in OCI registries."""

    @classmethod
    def attach_attestation(
        cls,
        client: RegistryClient,
        image_ref: str,
        envelope_dict: Dict[str, Any],
    ) -> str:
        """Serialize and attach signed provenance envelope to image manifest in registry."""
        repo, tag = parse_repo_tag(image_ref)
        _, manifest_digest = client.pull_manifest(repo, tag)

        env_bytes = json.dumps(envelope_dict, indent=2).encode("utf-8")
        blob_digest = client.push_blob(repo, env_bytes)

        layer_desc = Descriptor(
            media_type=DSSE_MEDIA_TYPE,
            digest=blob_digest,
            size=len(env_bytes),
            annotations={"org.opencontainers.image.title": "provenance.att.json"},
        )

        empty_bytes = b"{}"
        cfg_digest = client.push_blob(repo, empty_bytes)
        cfg_desc = Descriptor(
            media_type=OCI_EMPTY_JSON,
            digest=cfg_digest,
            size=len(empty_bytes),
        )

        att_manifest = OCIManifest(
            config=cfg_desc,
            layers=[layer_desc],
            annotations={"dev.cosignproject.cosign/target": manifest_digest},
        )

        att_tag = get_attestation_tag(manifest_digest)
        client.push_manifest(repo, att_tag, att_manifest)
        return att_tag

    @classmethod
    def fetch_attestation(
        cls,
        client: RegistryClient,
        image_ref: str,
    ) -> Optional[Dict[str, Any]]:
        """Retrieve attached provenance DSSE envelope for image reference."""
        repo, tag = parse_repo_tag(image_ref)
        try:
            _, manifest_digest = client.pull_manifest(repo, tag)
            att_tag = get_attestation_tag(manifest_digest)
            att_manifest, _ = client.pull_manifest(repo, att_tag)
            if not att_manifest.layers:
                return None
            blob_bytes = client.pull_blob(repo, att_manifest.layers[0].digest)
            return json.loads(blob_bytes.decode("utf-8"))
        except (RegistryClientError, Exception):
            return None
