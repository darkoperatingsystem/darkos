"""A public registry must not redirect the client into loopback/private services (round-2 R2-12)."""

import http.server
import threading

import pytest

import darkos.control.registry_egress as egress
from darkos.control.registry_client import RegistryClient, RegistryClientError

DIGEST = "sha256:" + "0" * 64


def _serve(location=None, body=b"blob-bytes"):
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if location:
                self.send_response(302)
                self.send_header("Location", location)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *_a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


class _Sock:
    def __init__(self, ip):
        self.ip, self.closed = ip, False

    def setsockopt(self, *_a):
        pass

    def getpeername(self):
        return (self.ip, 80)

    def close(self):
        self.closed = True


@pytest.mark.parametrize("target", ["http://127.0.0.1:{port}/x", "http://localhost:{port}/x"])
def test_public_origin_redirect_to_internal_literal_refused(monkeypatch, target):
    internal, iport = _serve()
    origin, oport = _serve(location=target.format(port=iport))
    monkeypatch.setattr(egress, "_peer_is_internal", lambda sock: sock.getpeername()[1] != oport)
    try:
        with pytest.raises(RegistryClientError, match="internal"):
            RegistryClient(base_url=f"http://127.0.0.1:{oport}").pull_blob("repo", DIGEST)
    finally:
        origin.shutdown()
        internal.shutdown()


def test_internal_origin_may_redirect_within_lan():
    internal, iport = _serve()
    origin, oport = _serve(location=f"http://127.0.0.1:{iport}/blob")
    try:
        assert RegistryClient(base_url=f"http://127.0.0.1:{oport}").pull_blob("repo", DIGEST) == b"blob-bytes"
    finally:
        origin.shutdown()
        internal.shutdown()


@pytest.mark.parametrize("peer,refused", [("10.0.0.5", True), ("192.168.1.2", True), ("93.184.216.34", False)])
def test_peer_check_after_public_origin(peer, refused):
    state = egress._EgressState(origin_internal=False)
    sock = _Sock(peer)
    conn = egress._GuardedHTTPConnection("cdn.example", 80, egress=state)
    conn._create_connection = lambda *_a, **_k: sock
    if refused:
        with pytest.raises(RegistryClientError, match="internal"):
            conn.connect()
        assert sock.closed
    else:
        conn.connect()


def test_first_connection_records_origin_class():
    state = egress._EgressState()
    conn = egress._GuardedHTTPConnection("reg.lan", 80, egress=state)
    conn._create_connection = lambda *_a, **_k: _Sock("10.1.2.3")
    conn.connect()
    assert state.origin_internal is True
