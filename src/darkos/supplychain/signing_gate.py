"""
DarkOS Pre-Execution Cryptographic Artifact Signature Gate.
Blocks unverified, tampered, or untrusted container images prior to runtime execution.
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

from ..crypto.models import TrustAnchor
from ..control.registry_client import RegistryClient, RegistryClientError
from .signing_engine import ArtifactSigningEngine
from .signing_payload import parse_cosign_payload


class SignatureGateError(Exception):
    """Raised when an artifact fails signature gate verification."""


def parse_repo_tag(ref: str) -> Tuple[str, str]:
    """Extract repository and tag from reference."""
    if ":" in ref:
        parts = ref.rsplit(":", 1)
        return parts[0], parts[1]
    return ref, "latest"


class ArtifactSignatureGate:
    """Enforces Cosign/Component PKI signature verification on container and VM images."""

    def __init__(
        self,
        client: RegistryClient,
        trust_anchor: Optional[TrustAnchor] = None,
        allowed_public_keys: Optional[List[bytes]] = None,
        enforce: bool = True,
    ) -> None:
        self.client = client
        self.trust_anchor = trust_anchor
        self.allowed_public_keys = allowed_public_keys or []
        self.enforce = enforce

    def verify_image(
        self,
        image_ref: str,
        manifest_digest: Optional[str] = None,
    ) -> Tuple[bool, Dict[str, Any]]:
        """Verify image signatures against trusted anchor or allowed keys."""
        repo, tag = parse_repo_tag(image_ref)

        digest = manifest_digest
        if not digest:
            try:
                _, digest = self.client.pull_manifest(repo, tag)
            except RegistryClientError as e:
                return False, {"error": f"Failed to pull manifest for {image_ref}: {e}", "repo": repo}

        try:
            sig_bundles = ArtifactSigningEngine.pull_signatures(self.client, repo, digest)
        except RegistryClientError as e:
            return False, {"error": f"Failed to fetch signatures for {image_ref}: {e}", "digest": digest, "repo": repo}
        if not sig_bundles:
            return False, {
                "error": f"No cryptographic signatures found for {image_ref}",
                "digest": digest,
                "repo": repo,
            }

        trusted_keys = list(self.allowed_public_keys)
        if self.trust_anchor and self.trust_anchor.public_key_bytes not in trusted_keys:
            trusted_keys.append(self.trust_anchor.public_key_bytes)

        errors: List[str] = []
        for bundle in sig_bundles:
            payload_bytes = bundle["payload_bytes"]
            sig_bytes = bundle["sig_bytes"]
            embedded_pub = bundle.get("public_key_bytes")

            candidate_keys: List[bytes] = []
            if trusted_keys:
                candidate_keys.extend(trusted_keys)
            elif embedded_pub:
                candidate_keys.append(embedded_pub)

            for pub_key in candidate_keys:
                ok, err = ArtifactSigningEngine.verify_signature(
                    payload_bytes=payload_bytes,
                    sig_bytes=sig_bytes,
                    public_key_bytes=pub_key,
                    expected_digest=digest,
                    expected_ref=image_ref,
                )
                if ok:
                    payload = parse_cosign_payload(payload_bytes)
                    return True, {
                        "verified": True,
                        "digest": digest,
                        "repo": repo,
                        "signer_key": pub_key.hex(),
                        "payload": payload.to_dict(),
                    }
                if err:
                    errors.append(err)

        return False, {
            "error": "All signature verifications failed against trusted keys.",
            "details": errors,
            "digest": digest,
            "repo": repo,
        }

    def assert_valid(self, image_ref: str, manifest_digest: Optional[str] = None) -> Dict[str, Any]:
        """Assert signature is valid; raises SignatureGateError if invalid."""
        if not self.enforce:
            return {"verified": False, "enforce": False, "skipped": True}
        ok, report = self.verify_image(image_ref, manifest_digest=manifest_digest)
        if not ok:
            raise SignatureGateError(f"Signature gate rejected {image_ref}: {report.get('error')}")
        return report

    def gate_executor(self, executor: Any, image_ref: str) -> None:
        """Pre-execution validation hook for CVMExecutor or KVMExecutor."""
        if not self.enforce:
            return
        self.assert_valid(image_ref)
