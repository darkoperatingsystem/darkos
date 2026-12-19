"""
DarkOS PASETO (Platform-Agnostic Security Tokens) v4 Implementation.
Implements RFC-standardized v4.public (Ed25519) and v4.local (ChaCha20-Poly1305) tokens.
"""

from __future__ import annotations

import base64
from datetime import datetime, timezone
import json
import os
import struct
import time
from typing import Any, Dict, List, Optional, Tuple
import uuid

from cryptography.exceptions import InvalidSignature, InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import ChaCha20Poly1305

from .identity import ComponentPKIEngine, CryptoError


class PasetoError(CryptoError):
    """Raised when PASETO token creation, formatting, or verification fails."""


def pae(pieces: List[bytes]) -> bytes:
    """PASETO Pre-Authentication Encoding (PAE)."""
    res = struct.pack("<Q", len(pieces))
    for p in pieces:
        res += struct.pack("<Q", len(p)) + p
    return res


def b64url_encode(data: bytes) -> str:
    """Encode bytes into unpadded URL-safe Base64."""
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def b64url_decode(s: str) -> bytes:
    """Decode unpadded URL-safe Base64 string into raw bytes."""
    rem = len(s) % 4
    if rem:
        s += "=" * (4 - rem)
    return base64.urlsafe_b64decode(s.encode("ascii"))


class PasetoTokenEngine:
    """Stateless cryptographic bearer token manager implementing PASETO v4."""

    @staticmethod
    def mint_public(
        claims: Dict[str, Any],
        signing_priv_bytes: bytes,
        footer: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Mint an asymmetric v4.public signed token using Ed25519."""
        claims_copy = dict(claims)
        now = datetime.now(timezone.utc)
        if "iat" not in claims_copy:
            claims_copy["iat"] = now.isoformat()
        if "jti" not in claims_copy:
            claims_copy["jti"] = uuid.uuid4().hex

        m = json.dumps(claims_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        f = (
            json.dumps(footer, sort_keys=True, separators=(",", ":")).encode("utf-8")
            if footer
            else b""
        )
        header = b"v4.public."
        auth_data = pae([header, m, f])
        sig = ComponentPKIEngine.sign(signing_priv_bytes, auth_data)

        payload_b64 = b64url_encode(m + sig)
        if f:
            return f"v4.public.{payload_b64}.{b64url_encode(f)}"
        return f"v4.public.{payload_b64}"

    @staticmethod
    def verify_public(
        token: str, signing_pub_bytes: bytes
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """Verify an asymmetric v4.public Ed25519 token and validate temporal claims."""
        parts = token.split(".")
        if len(parts) not in (3, 4) or parts[0] != "v4" or parts[1] != "public":
            return False, {}, "Invalid PASETO v4.public token header"

        try:
            raw = b64url_decode(parts[2])
            if len(raw) < 64:
                return False, {}, "Token payload truncated: signature missing"
            m = raw[:-64]
            sig = raw[-64:]
            f = b64url_decode(parts[3]) if len(parts) == 4 else b""

            auth_data = pae([b"v4.public.", m, f])
            if not ComponentPKIEngine.verify(signing_pub_bytes, auth_data, sig):
                return False, {}, "Ed25519 signature verification failed"

            claims = json.loads(m.decode("utf-8"))
            valid_time, err = PasetoTokenEngine._verify_temporal_claims(claims)
            if not valid_time:
                return False, claims, err

            return True, claims, None
        except Exception as e:
            return False, {}, f"PASETO verification error: {e}"

    @staticmethod
    def mint_local(
        claims: Dict[str, Any],
        symmetric_key: bytes,
        footer: Optional[Dict[str, Any]] = None,
    ) -> str:
        """Mint a symmetric v4.local encrypted token using ChaCha20-Poly1305."""
        if len(symmetric_key) != 32:
            raise PasetoError(f"Symmetric key must be 32 bytes, got {len(symmetric_key)}")

        claims_copy = dict(claims)
        now = datetime.now(timezone.utc)
        if "iat" not in claims_copy:
            claims_copy["iat"] = now.isoformat()
        if "jti" not in claims_copy:
            claims_copy["jti"] = uuid.uuid4().hex

        nonce = os.urandom(12)
        m = json.dumps(claims_copy, sort_keys=True, separators=(",", ":")).encode("utf-8")
        f = (
            json.dumps(footer, sort_keys=True, separators=(",", ":")).encode("utf-8")
            if footer
            else b""
        )
        header = b"v4.local."
        aad = pae([header, nonce, f])

        cipher = ChaCha20Poly1305(symmetric_key)
        ciphertext = cipher.encrypt(nonce, m, aad)

        payload_b64 = b64url_encode(nonce + ciphertext)
        if f:
            return f"v4.local.{payload_b64}.{b64url_encode(f)}"
        return f"v4.local.{payload_b64}"

    @staticmethod
    def verify_local(
        token: str, symmetric_key: bytes
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """Decrypt and verify a symmetric v4.local token using ChaCha20-Poly1305."""
        if len(symmetric_key) != 32:
            raise PasetoError(f"Symmetric key must be 32 bytes, got {len(symmetric_key)}")

        parts = token.split(".")
        if len(parts) not in (3, 4) or parts[0] != "v4" or parts[1] != "local":
            return False, {}, "Invalid PASETO v4.local token header"

        try:
            raw = b64url_decode(parts[2])
            if len(raw) < 12 + 16:
                return False, {}, "Token payload truncated: nonce or ciphertext missing"
            nonce = raw[:12]
            ciphertext = raw[12:]
            f = b64url_decode(parts[3]) if len(parts) == 4 else b""

            aad = pae([b"v4.local.", nonce, f])
            cipher = ChaCha20Poly1305(symmetric_key)
            plaintext = cipher.decrypt(nonce, ciphertext, aad)

            claims = json.loads(plaintext.decode("utf-8"))
            valid_time, err = PasetoTokenEngine._verify_temporal_claims(claims)
            if not valid_time:
                return False, claims, err

            return True, claims, None
        except InvalidTag:
            return False, {}, "Authentication tag mismatch: token ciphertext or AAD tampered"
        except Exception as e:
            return False, {}, f"PASETO local decryption error: {e}"

    @staticmethod
    def _verify_temporal_claims(claims: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """Validate standard exp (expiration) and nbf (not before) claims."""
        now = datetime.now(timezone.utc)
        if "exp" in claims:
            exp_val = claims["exp"]
            if isinstance(exp_val, (int, float)):
                if time.time() >= exp_val:
                    return False, f"Token expired at timestamp {exp_val}"
            elif isinstance(exp_val, str):
                try:
                    exp_dt = datetime.fromisoformat(exp_val)
                    if exp_dt.tzinfo is None:
                        exp_dt = exp_dt.replace(tzinfo=timezone.utc)
                    if now >= exp_dt:
                        return False, f"Token expired at {exp_val}"
                except ValueError:
                    return False, f"Invalid exp timestamp format: {exp_val}"

        if "nbf" in claims:
            nbf_val = claims["nbf"]
            if isinstance(nbf_val, (int, float)):
                if time.time() < nbf_val:
                    return False, f"Token not valid before timestamp {nbf_val}"
            elif isinstance(nbf_val, str):
                try:
                    nbf_dt = datetime.fromisoformat(nbf_val)
                    if nbf_dt.tzinfo is None:
                        nbf_dt = nbf_dt.replace(tzinfo=timezone.utc)
                    if now < nbf_dt:
                        return False, f"Token not valid before {nbf_val}"
                except ValueError:
                    return False, f"Invalid nbf timestamp format: {nbf_val}"

        return True, None
