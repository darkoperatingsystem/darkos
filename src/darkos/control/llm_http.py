"""
DarkOS Control Layer: Shared JSON-over-HTTP transport for LLM drivers.
All LLM drivers post through here so scheme checks, headers, and secret masking
of error messages stay consistent (docs/ARCHITECTURE_REVIEW.md P1.4).
"""

import json
from typing import Any, Dict, Optional
import urllib.error
import urllib.request

from .llm import strip_secrets


class LLMTransportError(RuntimeError):
    """Raised when an LLM endpoint is unreachable or returns something other than a JSON object."""


class _RefuseRedirects(urllib.request.HTTPRedirectHandler):
    """LLM APIs never redirect a POST; following one would replay the Authorization header to another host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise urllib.error.HTTPError(req.full_url, code, f"refusing redirect to {newurl}", headers, fp)


_open = urllib.request.build_opener(_RefuseRedirects).open


def post_json(
    url: str,
    payload: Dict[str, Any],
    timeout: float,
    headers: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """POST ``payload`` as JSON and return the decoded JSON object response."""
    if not url.startswith(("http://", "https://")):
        raise LLMTransportError(f"Refusing non-HTTP LLM endpoint: {url}")
    all_headers = {"Content-Type": "application/json"}
    all_headers.update(headers or {})
    # flowscope: ignore[CWE-918] - url is operator configuration (CLI flag, env var or built-in default), never input data; redirects are refused
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=all_headers, method="POST"
    )
    try:
        with _open(req, timeout=timeout) as resp:  # nosec B310 - scheme checked above
            body = json.loads(resp.read().decode("utf-8"))
    except Exception as exc:
        raise LLMTransportError(strip_secrets(f"LLM request to {url} failed: {exc}")) from exc
    if not isinstance(body, dict):
        raise LLMTransportError(f"LLM endpoint {url} returned a non-object JSON body")
    return body
