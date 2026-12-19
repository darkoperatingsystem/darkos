"""
DarkOS SLSA Level 3 Provenance Verifier Engine.
Validates cryptographic DSSE envelope signatures, subject digest binding, and source git invariants.
"""

from __future__ import annotations

import base64
import json
from typing import Any, Dict, Optional, Tuple

from ..crypto.identity import ComponentPKIEngine
from .provenance_models import (
    IN_TOTO_STATEMENT_V1,
    SLSA_PREDICATE_V1,
    DSSEEnvelope,
    InTotoStatement,
    dsse_pae,
)


class ProvenanceVerificationError(Exception):
    """Raised when provenance attestation fails integrity or signature checks."""


class ProvenanceVerifier:
    """Verifies in-toto Statement v1 and SLSA v1.0 provenance attestations."""

    @classmethod
    def verify_attestation(
        cls,
        envelope_dict: Dict[str, Any],
        expected_digest: str,
        expected_commit: Optional[str] = None,
        trusted_builder_pub: Optional[bytes] = None,
        allow_dirty: bool = False,
    ) -> Tuple[bool, str, Dict[str, Any]]:
        """Validate DSSE envelope signature, statement structure, digest, and git invariants."""
        try:
            envelope = DSSEEnvelope.from_dict(envelope_dict)
            payload_bytes = envelope.decode_payload()
        except Exception as e:
            return False, f"Malformed DSSE envelope structure: {e}", {}

        # 1. Cryptographic Signature Verification
        if trusted_builder_pub:
            pae_data = dsse_pae(envelope.payload_type, payload_bytes)
            verified = False
            for sig_entry in envelope.signatures:
                try:
                    sig_bytes = base64.b64decode(sig_entry.sig.encode("ascii"))
                    if ComponentPKIEngine.verify(trusted_builder_pub, pae_data, sig_bytes):
                        verified = True
                        break
                except (ValueError, TypeError):
                    continue  # malformed signature entry; try the next one (fail closed if none verify)
            if not verified:
                return False, "Cryptographic signature verification failed for builder public key", {}

        # 2. In-toto Statement Parsing & Type Invariants
        try:
            raw_statement = json.loads(payload_bytes.decode("utf-8"))
            statement = InTotoStatement.from_dict(raw_statement)
        except Exception as e:
            return False, f"Failed to parse in-toto statement JSON: {e}", {}

        if statement._type != IN_TOTO_STATEMENT_V1:
            return False, f"Unsupported statement type: {statement._type}", raw_statement

        if statement.predicate_type != SLSA_PREDICATE_V1:
            return False, f"Unsupported predicate type: {statement.predicate_type}", raw_statement

        # 3. Subject Digest Matching
        clean_expected = expected_digest.split(":", 1)[1] if ":" in expected_digest else expected_digest
        subject_matched = any(
            sub.digest.get("sha256") == clean_expected
            for sub in statement.subject
        )
        if not subject_matched:
            return False, f"Subject digest mismatch: expected sha256:{clean_expected}", raw_statement

        # 4. Source Commit Invariant Check
        predicate = statement.predicate
        build_def = predicate.get("buildDefinition", {})
        ext_params = build_def.get("externalParameters", {})
        src_info = ext_params.get("source", {})
        actual_commit = src_info.get("digest", {}).get("gitCommit")

        if expected_commit and actual_commit != expected_commit:
            return False, f"Git commit mismatch: expected {expected_commit}, got {actual_commit}", raw_statement

        # 5. Clean Workspace Invariant Check
        is_dirty = ext_params.get("dirty", False)
        if is_dirty and not allow_dirty:
            return False, "Workspace dirty invariant failed: build was created with uncommitted changes", raw_statement

        return True, "Provenance attestation verified successfully", raw_statement
