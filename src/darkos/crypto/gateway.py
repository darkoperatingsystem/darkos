"""
DarkOS Microservice Security Gateway & Bearer Authentication Middleware.
Implements Standard 05, Standard 28, and Standard 43 for Sidecars and HTTP/gRPC APIs.
"""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from .identity import CryptoError
from .models import TrustAnchor
from .paseto import PasetoTokenEngine


class GatewayAuthenticationError(CryptoError):
    """Raised when request authorization fails at the gateway boundary."""


class SecurityGateway:
    """Authentication and capability authorization gateway for microservices and sidecars."""

    def __init__(
        self,
        trust_anchor: Optional[TrustAnchor] = None,
        signing_pub_bytes: Optional[bytes] = None,
        symmetric_key: Optional[bytes] = None,
    ) -> None:
        self.trust_anchor = trust_anchor
        if signing_pub_bytes:
            self.signing_pub_bytes = signing_pub_bytes
        elif trust_anchor:
            self.signing_pub_bytes = bytes.fromhex(trust_anchor.signing_public_key)
        else:
            self.signing_pub_bytes = None
        self.symmetric_key = symmetric_key

    @staticmethod
    def extract_bearer_token(auth_header: Optional[str]) -> Optional[str]:
        """Extract token string from 'Bearer <token>' HTTP Authorization header."""
        if not auth_header:
            return None
        parts = auth_header.strip().split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            return parts[1].strip()
        return None

    def authenticate_token(
        self,
        token: str,
        required_capability: Optional[str] = None,
        max_stratum: Optional[int] = None,
    ) -> Tuple[bool, Dict[str, Any], Optional[str]]:
        """
        Verify token validity, expiration, stratum bounds, and capability authorizations.
        Returns: (is_authenticated, claims_dict, error_reason)
        """
        if token.startswith("v4.public."):
            if not self.signing_pub_bytes:
                return False, {}, "Gateway has no public key configured for v4.public tokens"
            valid, claims, err = PasetoTokenEngine.verify_public(token, self.signing_pub_bytes)
        elif token.startswith("v4.local."):
            if not self.symmetric_key:
                return False, {}, "Gateway has no symmetric key configured for v4.local tokens"
            valid, claims, err = PasetoTokenEngine.verify_local(token, self.symmetric_key)
        else:
            return False, {}, f"Unsupported token prefix in token: {token[:12]}..."

        if not valid:
            return False, claims, err

        # Capability authorization
        if required_capability:
            granted_caps = claims.get("capabilities", [])
            if required_capability not in granted_caps:
                return False, claims, f"Forbidden: missing required capability '{required_capability}'"

        # Stratum privilege check
        if max_stratum is not None:
            token_stratum = claims.get("stratum")
            if token_stratum is not None and token_stratum > max_stratum:
                return False, claims, f"Forbidden: stratum {token_stratum} exceeds max allowed {max_stratum}"

        return True, claims, None

    def handle_http_headers(
        self,
        headers: Dict[str, str],
        required_capability: Optional[str] = None,
        max_stratum: Optional[int] = None,
    ) -> Tuple[int, Dict[str, Any]]:
        """
        Evaluate HTTP request headers for Bearer authentication.
        Returns (http_status_code, response_payload_or_claims).
        """
        auth_header = headers.get("Authorization") or headers.get("authorization")
        if not auth_header:
            return 401, {"error": "Unauthorized", "detail": "Missing Authorization header"}

        token = self.extract_bearer_token(auth_header)
        if not token:
            return 401, {"error": "Unauthorized", "detail": "Invalid Authorization header: expected 'Bearer <token>'"}

        valid, claims, err = self.authenticate_token(
            token=token,
            required_capability=required_capability,
            max_stratum=max_stratum,
        )

        if not valid:
            if err and "forbidden" in err.lower():
                return 403, {"error": "Forbidden", "detail": err}
            return 401, {"error": "Unauthorized", "detail": err}

        return 200, claims
