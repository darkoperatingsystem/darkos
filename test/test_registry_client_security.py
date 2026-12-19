"""Security tests for OCIRegistryClient SSRF hardening (Phase 64.1 / CWE-918)."""

from io import BytesIO
import http.server
import json
import threading
from unittest.mock import MagicMock, patch
import urllib.error
import urllib.request

import pytest

from darkos.control.registry_client import (
    DEFAULT_REGISTRY_TIMEOUT,
    RegistryClient,
    RegistryClientError,
    validate_registry_endpoint,
)


def _mock_response(status: int = 200, headers: dict = None, body: bytes = b"{}"):
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {}
    resp.read.return_value = body
    resp.__enter__.return_value = resp
    resp.__exit__.return_value = False
    return resp


class TestRegistryEndpointValidation:
    """Tests for base URL and endpoint validation against SSRF."""

    def test_valid_http_and_https_endpoints(self):
        assert validate_registry_endpoint("http://localhost:5000") == "http://localhost:5000"
        assert validate_registry_endpoint("https://registry.hub.docker.com/") == "https://registry.hub.docker.com"
        assert validate_registry_endpoint("http://127.0.0.1:8080") == "http://127.0.0.1:8080"

    @pytest.mark.parametrize(
        "invalid_url,reason",
        [
            ("file:///etc/passwd", "scheme"),
            ("gopher://127.0.0.1:6379", "scheme"),
            ("ftp://ftp.example.com", "scheme"),
            ("javascript:alert(1)", "scheme"),
            ("http://", "Missing host"),
            ("", "scheme"),
        ],
    )
    def test_invalid_scheme_or_empty_rejected(self, invalid_url, reason):
        with pytest.raises(RegistryClientError, match=reason):
            validate_registry_endpoint(invalid_url)

    @pytest.mark.parametrize(
        "metadata_endpoint",
        [
            "http://169.254.169.254",
            "http://169.254.169.254:80",
            "http://169.254.1.1",
            "http://metadata.google.internal",
            "http://metadata.packet.net",
            "http://100.100.100.200",
        ],
    )
    def test_cloud_metadata_endpoints_blocked(self, metadata_endpoint):
        with pytest.raises(RegistryClientError, match="Prohibited"):
            validate_registry_endpoint(metadata_endpoint)

    @pytest.mark.parametrize(
        "bypass_url",
        [
            "http://2852039166",
            "http://0xa9fea9fe",
            "http://169.254.43518",
            "http://metadata.google.internal.",
            "http://[fd00:ec2::254]",
            "http://[::ffff:169.254.169.254]",
            "http://0.0.0.0:5000",
            "http://224.0.0.1",
        ],
    )
    def test_metadata_encodings_blocked(self, bypass_url):
        with pytest.raises(RegistryClientError, match="Prohibited"):
            validate_registry_endpoint(bypass_url)

    @pytest.mark.parametrize(
        "allowed_url",
        ["http://10.0.0.5:5000", "http://[::1]:5000", "https://reg.example.com.", "http://127.1:5000"],
    )
    def test_private_and_loopback_allowed(self, allowed_url):
        assert validate_registry_endpoint(allowed_url) == allowed_url

    def test_non_numeric_port_rejected(self):
        with pytest.raises(RegistryClientError, match="Invalid port"):
            validate_registry_endpoint("http://reg.example.com:abc")

    def test_registry_client_init_enforces_validation(self):
        with pytest.raises(RegistryClientError, match="Prohibited"):
            RegistryClient(base_url="http://169.254.169.254/v2")


class TestRegistryRedirectAuthorityContainment:
    """Tests ensuring blob upload redirects cannot target foreign authorities."""

    def test_relative_redirect_location_allowed(self):
        client = RegistryClient(base_url="http://localhost:5000")
        assert (
            client._resolve_upload_location("/v2/test/blobs/uploads/123")
            == "http://localhost:5000/v2/test/blobs/uploads/123"
        )
        assert (
            client._resolve_upload_location("v2/test/blobs/uploads/123")
            == "http://localhost:5000/v2/test/blobs/uploads/123"
        )

    def test_same_origin_absolute_redirect_allowed(self):
        client = RegistryClient(base_url="http://localhost:5000")
        assert (
            client._resolve_upload_location("http://localhost:5000/v2/test/blobs/uploads/123")
            == "http://localhost:5000/v2/test/blobs/uploads/123"
        )

    def test_foreign_authority_redirect_blocked(self):
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="differs from registry"):
            client._resolve_upload_location("http://evil-server.internal/v2/test/blobs/uploads/123")

    def test_metadata_authority_redirect_blocked(self):
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="differs from registry"):
            client._resolve_upload_location("http://169.254.169.254/latest/meta-data")

    def test_port_mismatch_redirect_blocked(self):
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="differs from registry"):
            client._resolve_upload_location("http://localhost:9000/v2/test/blobs/uploads/123")

    def test_disallowed_scheme_redirect_blocked(self):
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="Invalid redirect scheme"):
            client._resolve_upload_location("file:///etc/shadow")

    def test_https_to_http_upload_location_blocked(self):
        client = RegistryClient(base_url="https://reg.example.com")
        with pytest.raises(RegistryClientError, match="differs from registry"):
            client._resolve_upload_location("http://reg.example.com/v2/x/blobs/uploads/1")

    @pytest.mark.parametrize(
        "base,loc",
        [
            ("https://reg.example.com", "https://reg.example.com:443/v2/x/blobs/uploads/1"),
            ("http://reg.example.com", "http://reg.example.com:80/v2/x/blobs/uploads/1"),
            ("https://reg.example.com:443", "https://reg.example.com/v2/x/blobs/uploads/1"),
            ("http://localhost:5000", "http://LOCALHOST:5000/v2/x/blobs/uploads/1"),
        ],
    )
    def test_same_origin_with_explicit_default_port_allowed(self, base, loc):
        assert RegistryClient(base_url=base)._resolve_upload_location(loc) == loc

    def test_non_numeric_upload_port_raises_client_error(self):
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="Invalid port"):
            client._resolve_upload_location("http://localhost:abc/v2/x/blobs/uploads/1")


class TestRegistryClientTimeoutAndCalls:
    """Tests ensuring timeout is passed to all urllib requests."""

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_check_v2_passes_timeout(self, mock_opener):
        mock_opener.open.return_value = _mock_response(200)
        client = RegistryClient(base_url="http://localhost:5000", timeout=12.5)
        assert client.check_v2() is True
        mock_opener.open.assert_called_once()
        assert mock_opener.open.call_args.kwargs["timeout"] == 12.5

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_push_blob_validates_and_uploads_safely(self, mock_opener):
        mock_opener.open.side_effect = [
            _mock_response(202, headers={"Location": "/v2/repo/blobs/uploads/uuid-1"}),
            _mock_response(201),
        ]
        client = RegistryClient(base_url="http://localhost:5000")
        digest = client.push_blob("repo", b"hello world")
        assert digest.startswith("sha256:")
        assert mock_opener.open.call_count == 2
        for call in mock_opener.open.call_args_list:
            assert call.kwargs["timeout"] == DEFAULT_REGISTRY_TIMEOUT


class _FakeSock:
    def __init__(self, peer):
        self.peer, self.closed = peer, False

    def setsockopt(self, *_a):
        pass

    def getpeername(self):
        return self.peer

    def close(self):
        self.closed = True


def _serve(handler_cls):
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler_cls)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


class TestRegistryEgressGuards:
    """Peer-address and redirect checks applied to every registry connection (CWE-918)."""

    def test_peer_resolving_to_metadata_rejected(self):
        from darkos.control.registry_egress import _GuardedHTTPConnection

        sock = _FakeSock(("169.254.169.254", 80))
        conn = _GuardedHTTPConnection("169.254.169.254.nip.io", 80)
        conn._create_connection = lambda *_a, **_k: sock
        with pytest.raises(RegistryClientError, match="Prohibited registry peer"):
            conn.connect()
        assert sock.closed

    def test_peer_ipv6_imds_rejected(self):
        from darkos.control.registry_egress import _GuardedHTTPConnection

        conn = _GuardedHTTPConnection("imds.example", 80)
        conn._create_connection = lambda *_a, **_k: _FakeSock(("fd00:ec2::254", 80, 0, 0))
        with pytest.raises(RegistryClientError, match="Prohibited registry peer"):
            conn.connect()

    def test_redirect_to_metadata_refused(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header("Location", "http://169.254.169.254/latest/meta-data/")
                self.end_headers()

            def log_message(self, *_a):
                pass

        srv, url = _serve(H)
        try:
            client = RegistryClient(base_url=url)
            with pytest.raises(RegistryClientError, match="Prohibited"):
                client.pull_blob("repo", "sha256:" + "0" * 64)
        finally:
            srv.shutdown()

    def test_redirect_to_allowed_target_followed(self):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path.startswith("/v2/"):
                    self.send_response(307)
                    self.send_header("Location", "/cdn/blob")
                    self.end_headers()
                    return
                body = b"blob-bytes"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *_a):
                pass

        srv, url = _serve(H)
        try:
            client = RegistryClient(base_url=url)
            assert client.pull_blob("repo", "sha256:" + "0" * 64) == b"blob-bytes"
        finally:
            srv.shutdown()

    def test_https_to_http_redirect_refused(self):
        from darkos.control.registry_egress import _GuardedRedirectHandler

        req = urllib.request.Request("https://reg.example.com/v2/repo/blobs/x")
        fp = MagicMock()
        with pytest.raises(RegistryClientError, match="https->http"):
            _GuardedRedirectHandler().redirect_request(
                req, fp, 302, "Found", {}, "http://reg.example.com/v2/repo/blobs/x"
            )
        fp.close.assert_called_once()

    def test_all_client_calls_use_guarded_opener(self):
        import inspect
        from darkos.control import registry_client

        assert "urllib.request.urlopen" not in inspect.getsource(registry_client)


class TestRegistryTransportErrors:
    """Every transport failure surfaces as RegistryClientError (finding 9)."""

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_connect_timeout_wrapped(self, mock_opener):
        mock_opener.open.side_effect = TimeoutError("timed out")
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="failed"):
            client.pull_manifest("repo", "latest")

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_read_timeout_wrapped(self, mock_opener):
        resp = _mock_response(200)
        resp.read.side_effect = TimeoutError("timed out")
        mock_opener.open.return_value = resp
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="failed"):
            client.pull_blob("repo", "sha256:" + "0" * 64)

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_url_error_on_list_tags_wrapped(self, mock_opener):
        mock_opener.open.side_effect = urllib.error.URLError("connection refused")
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match="failed"):
            client.list_tags("repo")

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_http_error_on_push_is_registry_http_error(self, mock_opener):
        from darkos.control.registry_net import RegistryHTTPError

        mock_opener.open.side_effect = urllib.error.HTTPError(
            "http://localhost:5000/v2/repo/blobs/uploads/", 401, "Unauthorized", {}, None
        )
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryHTTPError) as exc_info:
            client.push_blob("repo", b"data")
        assert exc_info.value.code == 401

    @patch("darkos.control.registry_client.REGISTRY_OPENER")
    def test_pull_blob_404_message_unchanged(self, mock_opener):
        mock_opener.open.side_effect = urllib.error.HTTPError("u", 404, "Not Found", {}, None)
        client = RegistryClient(base_url="http://localhost:5000")
        with pytest.raises(RegistryClientError, match=r"not found \(HTTP 404\)"):
            client.pull_blob("repo", "sha256:" + "0" * 64)


class TestRegistryServerOutputSanitization:
    """Tests verifying OCI registry server output sanitization and headers (Phase 64.3 / CWE-079)."""

    def test_server_nosniff_header_and_repo_validation(self, tmp_path):
        from darkos.control.registry_server import EmbeddedRegistryServer
        from darkos.control.registry_storage import REPO_REGEX, RegistryStorageEngine

        assert REPO_REGEX.match("valid-repo/sub.name") is not None
        assert REPO_REGEX.match("<script>alert(1)</script>") is None
        assert REPO_REGEX.match("../traversal") is None

        storage = RegistryStorageEngine(tmp_path)
        server = EmbeddedRegistryServer(storage, host="127.0.0.1", port=0)
        server.start()
        try:
            req = urllib.request.Request(f"{server.url}/v2/")
            with urllib.request.urlopen(req) as resp:
                assert resp.headers.get("X-Content-Type-Options") == "nosniff"

            # Invalid repo name returns HTTP 400
            req_bad = urllib.request.Request(f"{server.url}/v2/<bad_repo>/tags/list")
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(req_bad)
            assert exc_info.value.code == 400
        finally:
            server.stop()

    @pytest.mark.parametrize("method", ["GET", "HEAD"])
    def test_invalid_repo_on_manifest_route_returns_400(self, tmp_path, method):
        from darkos.control.registry_server import EmbeddedRegistryServer
        from darkos.control.registry_storage import RegistryStorageEngine

        server = EmbeddedRegistryServer(RegistryStorageEngine(tmp_path), host="127.0.0.1", port=0)
        server.start()
        try:
            req = urllib.request.Request(f"{server.url}/v2/Bad_Repo/manifests/latest", method=method)
            with pytest.raises(urllib.error.HTTPError) as exc_info:
                urllib.request.urlopen(req, timeout=5)
            assert exc_info.value.code == 400
        finally:
            server.stop()

    def test_server_repo_regex_is_storage_regex(self):
        import inspect
        from darkos.control import registry_server

        # re.compile caches identical patterns, so `is` alone can't detect a duplicated copy.
        assert "re.compile(r\"^[a-z0-9]+" not in inspect.getsource(registry_server)
