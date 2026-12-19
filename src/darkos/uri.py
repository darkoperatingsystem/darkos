"""Universal Resource Identifier (URI) & URN Resolver for DarkOS (Standard 25)."""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse


@dataclass
class DarkResource:
    scheme: str
    namespace: str
    repository: str
    path: str
    fragment: str

    @property
    def canonical_uri(self) -> str:
        p = f"/{self.path.lstrip('/')}" if self.path else ""
        f = f"#{self.fragment}" if self.fragment else ""
        return f"{self.scheme}://{self.namespace}/{self.repository}{p}{f}"

    @property
    def canonical_urn(self) -> str:
        return f"urn:darkfactory:{self.namespace}:{self.repository}"


class URIResolver:
    """Resolves DarkOS URIs across Filesystem, Containers, and Remote Git."""

    KNOWN_NAMESPACES = {
        "factory_instructions": "grok",
        "central_skills": "grok",
        "central-skills": "grok",
        "feed-brain-gh": "meta",
        "seed-brain-gh": "meta",
    }

    GITHUB_ORGS = {
        "grok": "bsommers",
        "meta": "bsommers",
    }

    @classmethod
    def parse(cls, uri_str: str) -> DarkResource:
        """Parses a darkos:// URI or urn:darkfactory URN string."""
        if uri_str.startswith("urn:darkfactory:"):
            parts = uri_str.split(":")
            # urn:darkfactory:<namespace>:<repo>[:<path>]
            namespace = parts[2] if len(parts) > 2 else "global"
            repo = parts[3] if len(parts) > 3 else ""
            path = parts[4] if len(parts) > 4 else ""
            return DarkResource("darkos", namespace, repo, path, "")

        parsed = urlparse(uri_str)
        scheme = parsed.scheme or "darkos"
        namespace = parsed.netloc or "global"
        path_parts = parsed.path.strip("/").split("/", 1)
        repo = path_parts[0] if path_parts and path_parts[0] else ""
        sub_path = path_parts[1] if len(path_parts) > 1 else ""

        return DarkResource(scheme, namespace, repo, sub_path, parsed.fragment)

    @classmethod
    def resolve_path(cls, uri_or_str: str | DarkResource, base_dir: Optional[Path] = None) -> Optional[Path]:
        """Resolves URI to concrete local filesystem or container path."""
        res = cls.parse(uri_or_str) if isinstance(uri_or_str, str) else uri_or_str

        # 1. Container check
        if os.path.exists("/.dockerenv") or os.environ.get("DARKOS_CONTAINER") == "1":
            container_path = Path("/factory") / res.namespace / res.repository / res.path
            if container_path.exists():
                return container_path.resolve()

        # 2. Explicit DARKOS_ROOT check
        darkos_root = os.environ.get("DARKOS_ROOT")
        if darkos_root:
            p = Path(darkos_root) / res.namespace / res.repository / res.path
            if p.exists():
                return p.resolve()

        # 3. Local filesystem discovery candidates
        home = Path.home()
        candidates = [
            home / "src" / res.namespace / res.repository,
            home / "src" / "grok" / res.repository,
            home / "src" / "meta" / res.repository,
        ]

        if base_dir:
            candidates.insert(0, (base_dir / ".." / res.repository).resolve())
            candidates.insert(1, (base_dir / ".." / ".." / res.namespace / res.repository).resolve())

        for c in candidates:
            if c.is_dir():
                target = c / res.path if res.path else c
                return target.resolve()

        return None

    @classmethod
    def to_github_url(cls, uri_or_str: str | DarkResource) -> str:
        """Converts URI to canonical GitHub repository URL."""
        res = cls.parse(uri_or_str) if isinstance(uri_or_str, str) else uri_or_str
        owner = cls.GITHUB_ORGS.get(res.namespace, "bsommers")
        base = f"https://github.com/{owner}/{res.repository}"
        if res.path:
            return f"{base}/blob/main/{res.path}"
        return base
