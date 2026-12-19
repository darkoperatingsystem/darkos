"""
DarkOS Embedded OCI Distribution Specification v1.0/v1.1 HTTP Server.
Pure Python, zero-daemon, content-addressable local registry server.
"""

from __future__ import annotations

import functools
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import threading
from typing import Any, Callable, Dict, Optional
from urllib.parse import parse_qs, urlparse

from .registry_models import OCI_MANIFEST_V1
from .registry_storage import RegistryStorageEngine, StorageSecurityError

PATH_V2 = re.compile(r"^/v2/?$")
PATH_TAGS = re.compile(r"^/v2/(?P<repo>.+)/tags/list$")
PATH_MANIFEST = re.compile(r"^/v2/(?P<repo>.+)/manifests/(?P<ref>[^/]+)$")
PATH_BLOB = re.compile(r"^/v2/(?P<repo>.+)/blobs/(?P<digest>sha256:[a-f0-9]{64})$")
PATH_UPLOAD_INIT = re.compile(r"^/v2/(?P<repo>.+)/blobs/uploads/?$")
PATH_UPLOAD_CHUNK = re.compile(r"^/v2/(?P<repo>.+)/blobs/uploads/(?P<uuid>[a-f0-9-]+)$")


def _storage_errors_to_400(method: Callable[[Any], None]) -> Callable[[Any], None]:
    """Answer 400 when storage rejects a repo name, tag or digest instead of dropping the connection."""

    @functools.wraps(method)
    def wrapper(self: Any) -> None:
        try:
            method(self)
        except StorageSecurityError:
            self._send_headers(400, {"Content-Type": "application/json"}, 0)

    return wrapper


class RegistryRequestHandler(BaseHTTPRequestHandler):
    """Handles OCI Distribution v1.0/v1.1 registry HTTP requests."""

    storage: RegistryStorageEngine

    def _send_headers(self, status: int, headers: Dict[str, str], body_len: int = 0) -> None:
        self.send_response(status)
        self.send_header("Docker-Distribution-API-Version", "registry/2.0")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(body_len))
        self.end_headers()

    @_storage_errors_to_400
    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        query = parse_qs(parsed.query)

        if PATH_V2.match(path):
            self._send_headers(200, {"Content-Type": "application/json"}, 2)
            self.wfile.write(b"{}")
            return

        m_blob = PATH_BLOB.match(path)
        if m_blob:
            digest = m_blob.group("digest")
            data = self.storage.get_blob(digest)
            if data is None:
                self._send_headers(404, {"Content-Type": "application/json"}, 0)
                return
            self._send_headers(200, {"Content-Type": "application/octet-stream", "Docker-Content-Digest": digest}, len(data))
            self.wfile.write(data)
            return

        m_man = PATH_MANIFEST.match(path)
        if m_man:
            repo, ref = m_man.group("repo"), m_man.group("ref")
            data, digest = self.storage.get_manifest(repo, ref)
            if data is None:
                self._send_headers(404, {"Content-Type": "application/json"}, 0)
                return
            self._send_headers(200, {"Content-Type": OCI_MANIFEST_V1, "Docker-Content-Digest": digest or ""}, len(data))
            self.wfile.write(data)
            return

        m_tags = PATH_TAGS.match(path)
        if m_tags:
            repo = m_tags.group("repo")
            tags = self.storage.list_tags(repo)
            resp = json.dumps({"name": repo, "tags": tags}).encode("utf-8")
            self._send_headers(200, {"Content-Type": "application/json"}, len(resp))
            # flowscope: ignore[CWE-079] - JSON serialized OCI tags response; repo validated by storage
            self.wfile.write(resp)
            return

        self._send_headers(404, {"Content-Type": "application/json"}, 0)

    @_storage_errors_to_400
    def do_HEAD(self) -> None:
        parsed = urlparse(self.path)
        m_blob = PATH_BLOB.match(parsed.path)
        if m_blob:
            digest = m_blob.group("digest")
            if not self.storage.blob_exists(digest):
                self._send_headers(404, {}, 0)
                return
            size = self.storage.blob_size(digest)
            self._send_headers(200, {"Content-Type": "application/octet-stream", "Docker-Content-Digest": digest}, size)
            return

        m_man = PATH_MANIFEST.match(parsed.path)
        if m_man:
            repo, ref = m_man.group("repo"), m_man.group("ref")
            data, digest = self.storage.get_manifest(repo, ref)
            if data is None:
                self._send_headers(404, {}, 0)
                return
            self._send_headers(200, {"Content-Type": OCI_MANIFEST_V1, "Docker-Content-Digest": digest or ""}, len(data))
            return

        self._send_headers(404, {}, 0)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        m_up = PATH_UPLOAD_INIT.match(parsed.path)
        if m_up:
            repo = m_up.group("repo")
            try:
                up_id = self.storage.init_upload(repo)
                loc = f"/v2/{repo}/blobs/uploads/{up_id}"
                self._send_headers(202, {"Location": loc, "Range": "bytes=0-0"}, 0)
            except StorageSecurityError:
                self._send_headers(400, {}, 0)
            return
        self._send_headers(404, {}, 0)

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        m_up = PATH_UPLOAD_CHUNK.match(parsed.path)
        if m_up:
            repo, up_id = m_up.group("repo"), m_up.group("uuid")
            length = int(self.headers.get("Content-Length", 0))
            chunk = self.rfile.read(length) if length > 0 else b""
            try:
                new_size = self.storage.append_upload(up_id, chunk)
                loc = f"/v2/{repo}/blobs/uploads/{up_id}"
                self._send_headers(202, {"Location": loc, "Range": f"bytes=0-{new_size}"}, 0)
            except StorageSecurityError:
                self._send_headers(404, {}, 0)
            return
        self._send_headers(404, {}, 0)

    @_storage_errors_to_400
    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        query = parse_qs(parsed.query)

        m_up = PATH_UPLOAD_CHUNK.match(parsed.path)
        if m_up:
            repo, up_id = m_up.group("repo"), m_up.group("uuid")
            digest = query.get("digest", [""])[0]
            if not digest:
                self._send_headers(400, {}, 0)
                return
            length = int(self.headers.get("Content-Length", 0))
            if length > 0:
                self.storage.append_upload(up_id, self.rfile.read(length))
            ok, actual = self.storage.commit_upload(up_id, digest)
            if not ok:
                self._send_headers(400, {"Content-Type": "application/json"}, 0)
                return
            loc = f"/v2/{repo}/blobs/{actual}"
            self._send_headers(201, {"Location": loc, "Docker-Content-Digest": actual}, 0)
            return

        m_man = PATH_MANIFEST.match(parsed.path)
        if m_man:
            repo, ref = m_man.group("repo"), m_man.group("ref")
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length) if length > 0 else b""
            try:
                digest = self.storage.put_manifest(repo, ref, body)
                loc = f"/v2/{repo}/manifests/{digest}"
                self._send_headers(201, {"Location": loc, "Docker-Content-Digest": digest}, 0)
            except StorageSecurityError:
                self._send_headers(400, {}, 0)
            return

        self._send_headers(404, {}, 0)

    def log_message(self, format: str, *args: Any) -> None:
        pass  # Suppress default server access logs


class EmbeddedRegistryServer:
    """Manages lifecycle of in-process OCI registry daemon."""

    def __init__(self, storage: RegistryStorageEngine, host: str = "127.0.0.1", port: int = 5000) -> None:
        self.storage = storage
        self.host = host
        self.port = port
        self.httpd: Optional[ThreadingHTTPServer] = None
        self.thread: Optional[threading.Thread] = None

    def start(self) -> None:
        handler = type("CustomRegistryHandler", (RegistryRequestHandler,), {"storage": self.storage})
        self.httpd = ThreadingHTTPServer((self.host, self.port), handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None
        if self.thread and self.thread.is_alive():
            self.thread.join(timeout=1.0)
            self.thread = None

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}"
