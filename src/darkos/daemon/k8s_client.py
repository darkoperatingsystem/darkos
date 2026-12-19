"""Kubernetes API Client and Chunked Watch Streamer for DarkOS Operator.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python, zero external dependencies, in-cluster credential detection,
streaming chunked JSON watch parser, and hermetic mock event injection.
"""

from __future__ import annotations

import json
import os
import queue
import ssl
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional


@dataclass
class K8sClientConfig:
    """Kubernetes cluster connection and credential configuration."""

    api_server: str = "http://127.0.0.1:8001"
    token: Optional[str] = None
    ca_cert: Optional[str] = None
    namespace: str = "default"
    verify_ssl: bool = False
    in_cluster: bool = False

    @classmethod
    def detect(cls) -> K8sClientConfig:
        """Detect in-cluster serviceaccount or environment-based configuration."""
        sa_dir = Path("/var/run/secrets/kubernetes.io/serviceaccount")
        host = os.environ.get("KUBERNETES_SERVICE_HOST")
        port = os.environ.get("KUBERNETES_SERVICE_PORT", "443")

        if host and (sa_dir / "token").exists():
            token = (sa_dir / "token").read_text(encoding="utf-8").strip()
            ca_cert = str(sa_dir / "ca.crt") if (sa_dir / "ca.crt").exists() else None
            ns = "default"
            if (sa_dir / "namespace").exists():
                ns = (sa_dir / "namespace").read_text(encoding="utf-8").strip()
            return cls(
                api_server=f"https://{host}:{port}",
                token=token,
                ca_cert=ca_cert,
                namespace=ns,
                verify_ssl=True,
                in_cluster=True,
            )

        api_url = os.environ.get("K8S_API_SERVER", "http://127.0.0.1:8001")
        ns = os.environ.get("K8S_NAMESPACE", "darkos-system")
        token = os.environ.get("K8S_TOKEN")
        return cls(api_server=api_url, token=token, namespace=ns, in_cluster=False)


@dataclass
class K8sWatchEvent:
    """Watch stream event representing Kubernetes resource mutations."""

    event_type: str  # ADDED, MODIFIED, DELETED, ERROR
    raw_object: Dict[str, Any]
    resource_kind: str = ""

    @property
    def name(self) -> str:
        return self.raw_object.get("metadata", {}).get("name", "")

    @property
    def namespace(self) -> str:
        return self.raw_object.get("metadata", {}).get("namespace", "default")


def _normalize_plural(name: str) -> str:
    n = name.lower()
    if "workspace" in n:
        return "darkosworkspaces"
    if "wavetask" in n:
        return "darkoswavetasks"
    return n if n.endswith("s") else n + "s"


class K8sApiClient:
    """Lightweight pure-Python Kubernetes REST API and Watch Client."""

    GROUP = "darkos.io"
    VERSION = "v1alpha1"

    def __init__(
        self, config: Optional[K8sClientConfig] = None, mock_mode: bool = False
    ) -> None:
        self.config = config or K8sClientConfig.detect()
        self.mock_mode = mock_mode
        self._mock_queues: Dict[str, queue.Queue[K8sWatchEvent]] = {}
        self._mock_store: Dict[str, Dict[str, Any]] = {}

    @property
    def mode(self) -> str:
        """Return 'stub' when operating offline/mock or without in-cluster watch, else 'live'."""
        return "stub" if (self.mock_mode or not self.config.in_cluster) else "live"

    def get_status(self) -> Dict[str, Any]:
        """Return client execution mode and cluster connection status."""
        return {
            "mode": self.mode,
            "api_mode": "stub" if self.mock_mode else "live",
            "watch_mode": "stub" if (self.mock_mode or not self.config.in_cluster) else "live",
            "mock_mode": self.mock_mode,
            "in_cluster": self.config.in_cluster,
            "api_server": self.config.api_server,
            "namespace": self.config.namespace,
        }

    def inject_mock_event(
        self, event_type: str, resource_kind: str, raw_object: Dict[str, Any]
    ) -> None:
        """Inject synthetic watch event into client queue for testing."""
        plural = _normalize_plural(resource_kind)
        ev = K8sWatchEvent(
            event_type=event_type, resource_kind=plural, raw_object=raw_object
        )
        key = f"{plural}:{ev.namespace}/{ev.name}"
        self._mock_store[key] = raw_object
        if plural not in self._mock_queues:
            self._mock_queues[plural] = queue.Queue()
        self._mock_queues[plural].put(ev)

    def _build_request(
        self, path: str, method: str = "GET", body: Optional[bytes] = None
    ) -> urllib.request.Request:
        url = f"{self.config.api_server.rstrip('/')}/{path.lstrip('/')}"
        req = urllib.request.Request(url, data=body, method=method)
        req.add_header("Accept", "application/json")
        if body is not None:
            req.add_header("Content-Type", "application/json-patch+json" if "patch" in method.lower() else "application/json")
        if self.config.token:
            req.add_header("Authorization", f"Bearer {self.config.token}")
        return req

    def list_resources(
        self, resource_plural: str, namespace: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """List custom resources under target namespace."""
        plural = _normalize_plural(resource_plural)
        if self.mock_mode:
            prefix = f"{plural}:"
            return [v for k, v in self._mock_store.items() if k.startswith(prefix)]

        ns = namespace or self.config.namespace
        path = f"apis/{self.GROUP}/{self.VERSION}/namespaces/{ns}/{plural}"
        req = self._build_request(path, method="GET")
        ctx = ssl.create_default_context(cafile=self.config.ca_cert) if self.config.verify_ssl else None
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=5.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("items", [])
        except Exception:
            return []

    def patch_status(
        self, resource_plural: str, name: str, status: Dict[str, Any], namespace: Optional[str] = None
    ) -> bool:
        """Update resource status subresource in Kubernetes API."""
        ns = namespace or self.config.namespace
        plural = _normalize_plural(resource_plural)
        key = f"{plural}:{ns}/{name}"
        if key in self._mock_store:
            self._mock_store[key]["status"] = status
        if self.mock_mode:
            return True

        path = f"apis/{self.GROUP}/{self.VERSION}/namespaces/{ns}/{plural}/{name}/status"
        payload = json.dumps({"status": status}).encode("utf-8")
        req = self._build_request(path, method="PUT", body=payload)
        ctx = ssl.create_default_context(cafile=self.config.ca_cert) if self.config.verify_ssl else None
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=5.0) as resp:
                return resp.status in (200, 201)
        except Exception:
            return False

    def watch_events(
        self, resource_plural: str, namespace: Optional[str] = None, max_events: Optional[int] = None
    ) -> Iterator[K8sWatchEvent]:
        """Stream watch events for specified resource."""
        count = 0
        plural = _normalize_plural(resource_plural)
        if self.mock_mode or not self.config.in_cluster:
            q = self._mock_queues.get(plural)
            if q is not None:
                while not q.empty():
                    ev = q.get_nowait()
                    yield ev
                    count += 1
                    if max_events and count >= max_events:
                        return
            return

        ns = namespace or self.config.namespace
        path = f"apis/{self.GROUP}/{self.VERSION}/namespaces/{ns}/{resource_plural}?watch=true"
        req = self._build_request(path, method="GET")
        ctx = ssl.create_default_context(cafile=self.config.ca_cert) if self.config.verify_ssl else None
        try:
            with urllib.request.urlopen(req, context=ctx, timeout=30.0) as resp:
                for line in resp:
                    if not line:
                        continue
                    item = json.loads(line.decode("utf-8"))
                    yield K8sWatchEvent(
                        event_type=item.get("type", "MODIFIED"),
                        raw_object=item.get("object", {}),
                        resource_kind=resource_plural,
                    )
                    count += 1
                    if max_events and count >= max_events:
                        break
        except Exception:
            pass
