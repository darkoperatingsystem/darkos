"""Guarded urllib opener for OCI registry traffic (CWE-918).

Every connection is checked against the peer address it reached, which
catches DNS names that resolve to metadata endpoints. Once a request's first
peer is public, later redirect hops may not reach loopback/private addresses.
Redirect targets are re-validated with the registry_net URL policy.
Residual risk: behind an HTTP proxy the peer is the proxy.
"""

from __future__ import annotations

import functools
import http.client
import socket
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Optional

from .registry_net import (
    RegistryClientError,
    is_blocked_ip,
    is_internal_ip,
    parse_ip,
    url_origin,
    validate_registry_endpoint,
)


def _check_peer(sock: socket.socket, host: str) -> None:
    peer = parse_ip(str(sock.getpeername()[0]))
    if peer is not None and is_blocked_ip(peer):
        sock.close()
        raise RegistryClientError(f"Prohibited registry peer address {peer} for host {host!r}")


@dataclass
class _EgressState:
    """Shared by every hop of one request: was the first peer (the registry) internal?"""

    origin_internal: Optional[bool] = None


def _peer_is_internal(sock: socket.socket) -> bool:
    peer = parse_ip(str(sock.getpeername()[0]))
    return peer is not None and is_internal_ip(peer)


def _egress_state(req: urllib.request.Request) -> _EgressState:
    state = getattr(req, "_darkos_egress", None)
    if state is None:
        state = _EgressState()
        setattr(req, "_darkos_egress", state)
    return state


class _GuardedConnectionMixin:
    """Peer checks: no blocked addresses, and no internal hop after a public registry."""

    def __init__(self, *args, egress: Optional[_EgressState] = None, **kwargs) -> None:
        super().__init__(*args, **kwargs)  # type: ignore[call-arg]
        self.egress = egress or _EgressState()

    def connect(self) -> None:
        super().connect()  # type: ignore[misc]
        _check_peer(self.sock, self.host)  # type: ignore[attr-defined]
        internal = _peer_is_internal(self.sock)  # type: ignore[attr-defined]
        if self.egress.origin_internal is None:
            self.egress.origin_internal = internal
        elif internal and not self.egress.origin_internal:
            self.sock.close()  # type: ignore[attr-defined]
            raise RegistryClientError(f"Refusing redirect from a public registry to internal host {self.host!r}")  # type: ignore[attr-defined]


class _GuardedHTTPConnection(_GuardedConnectionMixin, http.client.HTTPConnection):
    pass


class _GuardedHTTPSConnection(_GuardedConnectionMixin, http.client.HTTPSConnection):
    pass


class _GuardedHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req: urllib.request.Request):  # type: ignore[override]
        conn = functools.partial(_GuardedHTTPConnection, egress=_egress_state(req))
        return self.do_open(conn, req)


class _GuardedHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req: urllib.request.Request):  # type: ignore[override]
        conn = functools.partial(_GuardedHTTPSConnection, egress=_egress_state(req))
        return self.do_open(conn, req, context=self._context)


def _is_internal_host(host: str) -> bool:
    ip = parse_ip(host)
    return host == "localhost" or host.endswith(".localhost") or (ip is not None and is_internal_ip(ip))


class _GuardedRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Re-validate every redirect target; refuse https->http and public->internal hops."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        state = _egress_state(req)
        try:
            validate_registry_endpoint(newurl)
            old_scheme = urllib.parse.urlparse(req.full_url).scheme
            if old_scheme == "https" and urllib.parse.urlparse(newurl).scheme != "https":
                raise RegistryClientError(f"Refusing https->http redirect to {newurl!r}")
            if state.origin_internal is False and _is_internal_host(url_origin(newurl)[1]):
                raise RegistryClientError(f"Refusing redirect from a public registry to internal host {newurl!r}")
        except RegistryClientError:
            fp.close()
            raise
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is not None:
            setattr(new_req, "_darkos_egress", state)
        return new_req


def build_registry_opener() -> urllib.request.OpenerDirector:
    """Opener whose every hop (including redirects) passes the egress policy."""
    return urllib.request.build_opener(
        _GuardedHTTPHandler, _GuardedHTTPSHandler, _GuardedRedirectHandler
    )


REGISTRY_OPENER = build_registry_opener()
