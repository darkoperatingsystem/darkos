"""
DarkOS Cosign Cryptographic Artifact Signing Engine.
Implements Sigstore Cosign-compatible detached signature publication and verification.
"""

from __future__ import annotations

import base64
import logging
from typing import Any, Dict, List, Optional, Tuple

from ..crypto.identity import ComponentPKIEngine, CryptoError
from ..control.registry_client import RegistryClient, RegistryClientError
from ..control.registry_net import RegistryNotFoundError
from ..control.registry_models import (
    OCI_EMPTY_JSON,
    Descriptor,
    OCIManifest,
)
from .signing_payload import build_cosign_payload, parse_cosign_payload

COSIGN_LAYER_MEDIA_TYPE = "application/vnd.dev.cosign.simplesigning.v1+json"
COSIGN_SIG_ANNOTATION = "dev.cosignproject.cosign/signature"
COSIGN_PUBKEY_ANNOTATION = "dev.cosignproject.cosign/pubkey"

logger = logging.getLogger(__name__)


class SigningError(CryptoError):
    """Raised when signature creation or validation fails."""


def get_cosign_tag(manifest_digest: str) -> str:
    """Format standard Cosign tag: sha256-<hex>.sig."""
    raw_hex = manifest_digest.split(":", 1)[1] if ":" in manifest_digest else manifest_digest
    return f"sha256-{raw_hex}.sig"


class ArtifactSigningEngine:
    """Signs OCI manifests and publishes/verifies detached signatures in registries."""

    @staticmethod
    def sign_manifest(
        manifest_digest: str,
        image_ref: str,
        private_key_bytes: bytes,
        optional: Optional[Dict[str, Any]] = None,
    ) -> Tuple[bytes, bytes]:
        """Construct payload and generate Ed25519 signature."""
        payload_bytes = build_cosign_payload(
            image_ref=image_ref,
            manifest_digest=manifest_digest,
            optional=optional,
        )
        sig_bytes = ComponentPKIEngine.sign(private_key_bytes, payload_bytes)
        return payload_bytes, sig_bytes

    @staticmethod
    def verify_signature(
        payload_bytes: bytes,
        sig_bytes: bytes,
        public_key_bytes: bytes,
        expected_digest: str,
        expected_ref: str,
    ) -> Tuple[bool, Optional[str]]:
        """Verify Ed25519 signature and payload consistency."""
        if not ComponentPKIEngine.verify(public_key_bytes, payload_bytes, sig_bytes):
            return False, "Cryptographic signature mismatch for provided public key"

        try:
            payload = parse_cosign_payload(payload_bytes)
        except Exception as e:
            return False, f"Invalid payload structure: {e}"

        if payload.critical.image_digest != expected_digest:
            return False, f"Digest mismatch: payload {payload.critical.image_digest} != {expected_digest}"

        expected_repo = expected_ref.split(":", 1)[0]
        actual_repo = payload.critical.identity.split(":", 1)[0]
        if expected_repo != actual_repo:
            return False, f"Repository mismatch: payload {actual_repo} != {expected_repo}"

        return True, None

    @classmethod
    def push_signature_artifact(
        cls,
        client: RegistryClient,
        repo: str,
        manifest_digest: str,
        payload_bytes: bytes,
        sig_bytes: bytes,
        public_key_bytes: Optional[bytes] = None,
    ) -> str:
        """Publish detached signature layer and manifest to OCI registry."""
        payload_digest = client.push_blob(repo, payload_bytes)
        annotations: Dict[str, str] = {
            COSIGN_SIG_ANNOTATION: base64.b64encode(sig_bytes).decode("ascii"),
        }
        if public_key_bytes:
            annotations[COSIGN_PUBKEY_ANNOTATION] = public_key_bytes.hex()

        layer_desc = Descriptor(
            media_type=COSIGN_LAYER_MEDIA_TYPE,
            digest=payload_digest,
            size=len(payload_bytes),
            annotations=annotations,
        )

        empty_config_bytes = b"{}"
        cfg_digest = client.push_blob(repo, empty_config_bytes)
        cfg_desc = Descriptor(
            media_type=OCI_EMPTY_JSON,
            digest=cfg_digest,
            size=len(empty_config_bytes),
        )

        sig_manifest = OCIManifest(
            config=cfg_desc,
            layers=[layer_desc],
            annotations={"dev.cosignproject.cosign/target": manifest_digest},
        )
        sig_tag = get_cosign_tag(manifest_digest)
        client.push_manifest(repo, sig_tag, sig_manifest)
        return sig_tag

    @classmethod
    def pull_signatures(
        cls,
        client: RegistryClient,
        repo: str,
        manifest_digest: str,
    ) -> List[Dict[str, Any]]:
        """Retrieve all published signature bundles for a given manifest digest."""
        sig_tag = get_cosign_tag(manifest_digest)
        try:
            manifest, _ = client.pull_manifest(repo, sig_tag)
        except RegistryNotFoundError:
            return []

        results: List[Dict[str, Any]] = []
        for layer in manifest.layers:
            annotations = layer.annotations or {}
            sig_b64 = annotations.get(COSIGN_SIG_ANNOTATION)
            if not sig_b64:
                continue
            try:
                sig_bytes = base64.b64decode(sig_b64)
                payload_bytes = client.pull_blob(repo, layer.digest)
                pub_hex = annotations.get(COSIGN_PUBKEY_ANNOTATION)
                pub_bytes = bytes.fromhex(pub_hex) if pub_hex else None
                results.append({
                    "payload_bytes": payload_bytes,
                    "sig_bytes": sig_bytes,
                    "public_key_bytes": pub_bytes,
                    "annotations": annotations,
                })
            except (ValueError, TypeError, RegistryClientError) as exc:
                logger.warning("Skipping unreadable signature layer %s: %s", layer.digest, exc)
                continue
        return results
