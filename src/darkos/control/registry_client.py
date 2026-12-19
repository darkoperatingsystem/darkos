"""
DarkOS OCI Registry Client.
Supports both in-process zero-copy storage interactions and standard HTTP v2 endpoints.
"""

from __future__ import annotations

import contextlib
import http.client
import json
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request

from .registry_models import (
    OCI_CONFIG_JSON,
    OCI_LAYER_TAR_GZIP,
    OCI_MANIFEST_V1,
    Descriptor,
    OCIManifest,
    compute_sha256_digest,
)
from .registry_egress import REGISTRY_OPENER
from .registry_net import (
    RegistryClientError,
    RegistryHTTPError,
    RegistryNotFoundError,
    url_origin,
    validate_registry_endpoint,
)
from .registry_storage import RegistryStorageEngine

DEFAULT_REGISTRY_TIMEOUT: float = 30.0


class RegistryClient:
    """Client for pushing, pulling, and querying OCI image manifests and layer blobs."""

    def __init__(
        self,
        base_url: Optional[str] = None,
        storage: Optional[RegistryStorageEngine] = None,
        timeout: float = DEFAULT_REGISTRY_TIMEOUT,
    ) -> None:
        self.storage = storage
        self.timeout = timeout
        self.base_url = validate_registry_endpoint(base_url) if base_url else None
        if not self.base_url and not self.storage:
            raise RegistryClientError("Either base_url or storage must be supplied to RegistryClient.")

    @contextlib.contextmanager
    def _open(self, req: urllib.request.Request | str) -> Iterator[Any]:
        """Open via the guarded opener; every transport failure becomes RegistryClientError."""
        url = req if isinstance(req, str) else req.full_url
        try:
            # flowscope: ignore[CWE-918] - validated endpoint, guarded redirects and peer address
            with REGISTRY_OPENER.open(req, timeout=self.timeout) as resp:
                yield resp
        except urllib.error.HTTPError as e:
            raise RegistryHTTPError(f"HTTP {e.code} from registry for {url}", e.code) from e
        except (OSError, http.client.HTTPException) as e:
            raise RegistryClientError(f"Registry request to {url} failed: {e}") from e

    def _resolve_upload_location(self, loc: str) -> str:
        """Resolve and validate upload redirect location against base_url origin."""
        parsed_loc = urllib.parse.urlparse(loc)
        if parsed_loc.scheme:
            if parsed_loc.scheme not in ("http", "https"):
                raise RegistryClientError(f"Invalid redirect scheme: {parsed_loc.scheme!r}")
            assert self.base_url
            loc_origin, base_origin = url_origin(loc), url_origin(self.base_url)
            if loc_origin != base_origin:
                raise RegistryClientError(
                    f"Redirect location origin {loc_origin} differs from registry {base_origin}"
                )
            return loc

        assert self.base_url
        prefix = "" if loc.startswith("/") else "/"
        return f"{self.base_url}{prefix}{loc}"

    def check_v2(self) -> bool:
        if self.storage:
            return True
        assert self.base_url
        req = urllib.request.Request(f"{self.base_url}/v2/")
        try:
            with self._open(req) as resp:
                return resp.status == 200
        except (OSError, ValueError):
            return False

    def push_blob(self, repo: str, data: bytes) -> str:
        digest = compute_sha256_digest(data)
        if self.storage:
            ok, msg = self.storage.put_blob(data, expected_digest=digest)
            if not ok:
                raise RegistryClientError(f"Failed to put blob: {msg}")
            return digest
        assert self.base_url
        url = f"{self.base_url}/v2/{repo}/blobs/uploads/"
        req_post = urllib.request.Request(url, data=b"", method="POST")
        with self._open(req_post) as resp_post:
            loc = resp_post.headers.get("Location")
            if not loc:
                raise RegistryClientError("Registry did not return Location for blob upload.")
        full_loc = self._resolve_upload_location(loc)
        sep = "&" if "?" in full_loc else "?"
        upload_url = f"{full_loc}{sep}digest={digest}"
        req_put = urllib.request.Request(upload_url, data=data, method="PUT")
        req_put.add_header("Content-Type", "application/octet-stream")
        with self._open(req_put) as resp_put:
            if resp_put.status not in (200, 201):
                raise RegistryClientError(f"Blob upload failed with status {resp_put.status}")
        return digest

    def pull_blob(self, repo: str, digest: str) -> bytes:
        if self.storage:
            b = self.storage.get_blob(digest)
            if b is None:
                raise RegistryClientError(f"Blob not found: {digest}")
            return b
        assert self.base_url
        url = f"{self.base_url}/v2/{repo}/blobs/{digest}"
        try:
            with self._open(url) as resp:
                return resp.read()
        except RegistryHTTPError as e:
            raise RegistryClientError(f"Blob {digest} not found (HTTP {e.code})") from e

    def push_manifest(self, repo: str, reference: str, manifest: OCIManifest) -> str:
        body = manifest.to_bytes()
        digest = manifest.digest()
        if self.storage:
            return self.storage.put_manifest(repo, reference, body)
        assert self.base_url
        url = f"{self.base_url}/v2/{repo}/manifests/{reference}"
        req = urllib.request.Request(url, data=body, method="PUT")
        req.add_header("Content-Type", OCI_MANIFEST_V1)
        with self._open(req) as resp:
            if resp.status not in (200, 201):
                raise RegistryClientError(f"Manifest upload failed with status {resp.status}")
        return digest

    def pull_manifest(self, repo: str, reference: str) -> Tuple[OCIManifest, str]:
        if self.storage:
            raw, digest = self.storage.get_manifest(repo, reference)
            if not raw or not digest:
                raise RegistryNotFoundError(f"Manifest {reference} not found in {repo}")
            return OCIManifest.from_bytes(raw), digest
        assert self.base_url
        url = f"{self.base_url}/v2/{repo}/manifests/{reference}"
        req = urllib.request.Request(url)
        req.add_header("Accept", f"{OCI_MANIFEST_V1}, application/vnd.docker.distribution.manifest.v2+json")
        try:
            with self._open(req) as resp:
                raw = resp.read()
                digest = resp.headers.get("Docker-Content-Digest", compute_sha256_digest(raw))
                return OCIManifest.from_bytes(raw), digest
        except RegistryHTTPError as e:
            if e.code == 404:
                raise RegistryNotFoundError(f"Manifest {reference} not found (HTTP 404)") from e
            raise RegistryClientError(f"Manifest {reference} could not be fetched (HTTP {e.code})") from e

    def list_tags(self, repo: str) -> List[str]:
        if self.storage:
            return self.storage.list_tags(repo)
        assert self.base_url
        url = f"{self.base_url}/v2/{repo}/tags/list"
        with self._open(url) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            return data.get("tags", [])

    def push_image(
        self,
        repo: str,
        tag: str,
        config_bytes: bytes,
        layers: List[bytes],
        annotations: Optional[Dict[str, str]] = None,
    ) -> Tuple[OCIManifest, str]:
        config_digest = self.push_blob(repo, config_bytes)
        config_desc = Descriptor(
            media_type=OCI_CONFIG_JSON,
            digest=config_digest,
            size=len(config_bytes),
        )
        layer_descriptors: List[Descriptor] = []
        for l_bytes in layers:
            l_digest = self.push_blob(repo, l_bytes)
            layer_descriptors.append(
                Descriptor(
                    media_type=OCI_LAYER_TAR_GZIP,
                    digest=l_digest,
                    size=len(l_bytes),
                )
            )
        manifest = OCIManifest(
            config=config_desc,
            layers=layer_descriptors,
            annotations=annotations,
        )
        man_digest = self.push_manifest(repo, tag, manifest)
        return manifest, man_digest
