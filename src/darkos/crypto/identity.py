"""
DarkOS Component PKI Engine.
Implements Ed25519 Digital Signatures, X25519 ECDH Keys, and CID Verification.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519, x25519

from .models import ComponentIdentityDocument, KeyPair, KeyType, TrustAnchor


class CryptoError(Exception):
    """Base exception for DarkOS cryptographic operations."""


class SignatureVerificationError(CryptoError):
    """Raised when signature verification fails or data was tampered."""


class CIDValidationError(CryptoError):
    """Raised when a Component Identity Document fails structural or cryptographic checks."""


class ComponentPKIEngine:
    """Core cryptographic engine for Component Identity & PKI operations."""

    @staticmethod
    def generate_keypair(key_type: KeyType) -> KeyPair:
        """Generate a new asymmetric keypair for the specified algorithm."""
        if key_type == KeyType.ED25519:
            priv = ed25519.Ed25519PrivateKey.generate()
            pub_bytes = priv.public_key().public_bytes_raw()
            priv_bytes = priv.private_bytes_raw()
            return KeyPair(key_type=key_type, public_bytes=pub_bytes, private_bytes=priv_bytes)
        elif key_type == KeyType.X25519:
            priv = x25519.X25519PrivateKey.generate()
            pub_bytes = priv.public_key().public_bytes_raw()
            priv_bytes = priv.private_bytes_raw()
            return KeyPair(key_type=key_type, public_bytes=pub_bytes, private_bytes=priv_bytes)
        raise CryptoError(f"Unsupported key type: {key_type}")

    @staticmethod
    def sign(private_key_bytes: bytes, data: bytes) -> bytes:
        """Generate a 64-byte Ed25519 digital signature over raw data bytes."""
        try:
            priv = ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)
            return priv.sign(data)
        except Exception as e:
            raise CryptoError(f"Failed to sign data: {e}") from e

    @staticmethod
    def verify(public_key_bytes: bytes, data: bytes, signature: bytes) -> bool:
        """Verify an Ed25519 signature against data. Returns True if valid, False otherwise."""
        try:
            pub = ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)
            pub.verify(signature, data)
            return True
        except (InvalidSignature, ValueError, TypeError):
            return False

    @staticmethod
    def derive_public_key(private_key_bytes: bytes, key_type: KeyType) -> bytes:
        """Derive the corresponding 32-byte public key from raw private key bytes."""
        try:
            if key_type == KeyType.ED25519:
                priv_ed = ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)
                return priv_ed.public_key().public_bytes_raw()
            elif key_type == KeyType.X25519:
                priv_x = x25519.X25519PrivateKey.from_private_bytes(private_key_bytes)
                return priv_x.public_key().public_bytes_raw()
            raise CryptoError(f"Unsupported key type: {key_type}")
        except Exception as e:
            raise CryptoError(f"Public key derivation failed: {e}") from e

    @classmethod
    def create_cid(
        cls,
        component_id: str,
        name: str,
        domain: str,
        stratum: int,
        signing_keypair: KeyPair,
        exchange_keypair: KeyPair,
        issuer_keypair: Optional[KeyPair] = None,
        issuer_id: Optional[str] = None,
        capabilities: Optional[List[str]] = None,
        validity_seconds: int = 86400 * 30,
    ) -> ComponentIdentityDocument:
        """Synthesize and sign a new Component Identity Document (CID)."""
        now = datetime.now(timezone.utc)
        expires = now + timedelta(seconds=validity_seconds)

        signer = issuer_keypair or signing_keypair
        signer_id = issuer_id if issuer_id else (
            signer.public_hex()[:16] if issuer_keypair else component_id
        )

        cid = ComponentIdentityDocument(
            component_id=component_id,
            name=name,
            domain=domain,
            stratum=stratum,
            signing_public_key=signing_keypair.public_hex(),
            exchange_public_key=exchange_keypair.public_hex(),
            issued_at=now.isoformat(),
            expires_at=expires.isoformat(),
            capabilities=capabilities or [],
            issuer_id=signer_id,
            issuer_signature="",
        )

        if not signer.private_bytes:
            raise CryptoError("Signing keypair must contain private bytes to sign CID.")

        sig = cls.sign(signer.private_bytes, cid.canonical_payload())
        cid.issuer_signature = sig.hex()
        return cid

    @classmethod
    def verify_cid(
        cls,
        cid: ComponentIdentityDocument,
        trust_anchor: Optional[TrustAnchor] = None,
        check_expiry: bool = True,
    ) -> Tuple[bool, List[str]]:
        """Validate structural integrity, schema, expiration, and cryptographic signature of a CID."""
        errors: List[str] = []

        if not (0 <= cid.stratum <= 5):
            errors.append(f"Invalid stratum {cid.stratum}: must be between 0 and 5.")

        try:
            signing_pub = bytes.fromhex(cid.signing_public_key)
            if len(signing_pub) != 32:
                errors.append(f"Signing public key has invalid length: {len(signing_pub)} (expected 32 bytes).")
        except ValueError:
            errors.append("Signing public key is not valid hex.")
            signing_pub = b""

        try:
            exchange_pub = bytes.fromhex(cid.exchange_public_key)
            if len(exchange_pub) != 32:
                errors.append(f"Exchange public key has invalid length: {len(exchange_pub)} (expected 32 bytes).")
        except ValueError:
            errors.append("Exchange public key is not valid hex.")

        try:
            sig_bytes = bytes.fromhex(cid.issuer_signature)
            if len(sig_bytes) != 64:
                errors.append(f"Issuer signature has invalid length: {len(sig_bytes)} (expected 64 bytes).")
        except ValueError:
            errors.append("Issuer signature is not valid hex.")
            sig_bytes = b""

        if check_expiry and cid.is_expired():
            errors.append(f"Component Identity Document expired at {cid.expires_at}.")

        if not errors and sig_bytes:
            canonical_data = cid.canonical_payload()
            if trust_anchor:
                if cid.issuer_id != trust_anchor.root_id:
                    errors.append(
                        f"Issuer mismatch: CID issuer '{cid.issuer_id}' != trust anchor root '{trust_anchor.root_id}'."
                    )
                anchor_pub = bytes.fromhex(trust_anchor.signing_public_key)
                if not cls.verify(anchor_pub, canonical_data, sig_bytes):
                    errors.append("Signature verification failed against root trust anchor.")
            else:
                if not cls.verify(signing_pub, canonical_data, sig_bytes):
                    errors.append("Signature verification failed against self-signing public key.")

        return (len(errors) == 0, errors)
