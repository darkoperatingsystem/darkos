"""Canonical PostOffice event signing (HMAC-SHA256, domain-separated) plus replay-guard helpers.

Wire format: sig = hex(HMAC-SHA256(secret, b"event\\x00" + payload)); envelope = {kid, sig, payload}.
This is byte-compatible with the PostOffice provider's own signer (see test_postoffice_signing_contract.py).
"""

from collections import OrderedDict
import hashlib
import hmac
import time
from typing import Any, Mapping, Optional

_DOMAIN = b"event\x00"


def _mac(payload: str, secret: str) -> str:
    return hmac.new(str(secret).encode("utf-8"), _DOMAIN + str(payload).encode("utf-8"), hashlib.sha256).hexdigest()


def sign_event(payload: str, kid: str, secret: str) -> dict:
    """Returns the signed envelope {kid, sig, payload} for `payload`."""
    return {"kid": kid, "sig": _mac(payload, secret), "payload": payload}


def verify_event(envelope: Mapping[str, Any], kid: str, secret: str) -> bool:
    """Constant-time verification. Any malformed input (missing/non-str fields, wrong kid) returns False."""
    try:
        if str(envelope.get("kid")) != str(kid):
            return False
        sig, payload = envelope.get("sig"), envelope.get("payload")
        if not isinstance(sig, str) or not isinstance(payload, str):
            return False
        return hmac.compare_digest(_mac(payload, secret), sig)
    except (AttributeError, TypeError, ValueError, UnicodeError):
        return False


class ReplayGuard:
    """Rejects stale timestamps and already-seen nonces; bounded memory (oldest nonces evicted)."""

    def __init__(self, window_s: int = 300, max_nonces: int = 4096) -> None:
        self.window_s = window_s
        self.max_nonces = max_nonces
        self._seen: "OrderedDict[str, None]" = OrderedDict()

    def accept(self, ts: Any, nonce: Any, now: Optional[float] = None) -> bool:
        if isinstance(ts, bool) or not isinstance(ts, int) or not isinstance(nonce, str) or not nonce:
            return False
        if abs((time.time() if now is None else now) - ts) > self.window_s or nonce in self._seen:
            return False
        self._seen[nonce] = None
        while len(self._seen) > self.max_nonces:
            self._seen.popitem(last=False)
        return True
