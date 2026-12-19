"""
DarkOS CLI: Embedded OCI Distribution Registry & Artifact Management Command.
Implements OCI Distribution Specification v1.0/v1.1 (Standard 49).
"""

from __future__ import annotations

import argparse
import io
import json
from pathlib import Path
import sys
import tarfile
import time
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseCommand
from ..state_paths import darkos_paths
from ..control.registry_client import RegistryClient, RegistryClientError
from ..control.registry_models import OCIManifest
from ..control.registry_server import EmbeddedRegistryServer
from ..control.registry_storage import RegistryStorageEngine
from .registry_errors import registry_errors_exit_1

DEFAULT_REGISTRY_DIR = darkos_paths().registry
DEFAULT_PORT = 5000


def parse_repo_tag(ref: str) -> Tuple[str, str]:
    """Split reference string into repository name and tag."""
    if ":" in ref:
        repo, tag = ref.rsplit(":", 1)
        return repo, tag
    return ref, "latest"


def path_to_layer_bytes(src_path: Path) -> bytes:
    """Convert file or directory into layer bytes (direct or tar.gz)."""
    if src_path.is_file():
        return src_path.read_bytes()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        tar.add(src_path, arcname=".")
    return buf.getvalue()


class OCIRegistryCommand(BaseCommand):
    """Command managing embedded OCI Distribution registry and artifacts."""

    @property
    def name(self) -> str:
        return "registry"

    @property
    def help(self) -> str:
        return "Manage embedded OCI Distribution registry, push/pull images, and inspect artifacts"

    @property
    def aliases(self) -> List[str]:
        return ["oci"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )
        sub_actions = parser.add_subparsers(
            dest="registry_action",
            help="Registry action to execute (serve, push, pull, list, inspect)",
        )

        # 1. serve
        serve_p = sub_actions.add_parser("serve", help="Run embedded OCI HTTP registry daemon")
        serve_p.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port to listen on")
        serve_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage root directory")
        serve_p.add_argument("--daemon", action="store_true", help="Run server in background daemon mode")

        # 2. push
        push_p = sub_actions.add_parser("push", help="Push image artifact or directory to registry")
        push_p.add_argument("image_path", type=Path, help="Path to image file or directory")
        push_p.add_argument("tag", type=str, help="Repository and tag (e.g. app:v1.0)")
        push_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage root directory")
        push_p.add_argument("--registry-url", type=str, default=None, help="Remote or local registry HTTP URL")

        # 3. pull
        pull_p = sub_actions.add_parser("pull", help="Pull image artifact from registry to local destination")
        pull_p.add_argument("tag", type=str, help="Repository and tag to pull")
        pull_p.add_argument("dest_path", type=Path, help="Local file or directory destination")
        pull_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage root directory")
        pull_p.add_argument("--registry-url", type=str, default=None, help="Remote or local registry HTTP URL")

        # 4. list
        list_p = sub_actions.add_parser("list", help="List repositories and tags in registry")
        list_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage root directory")
        list_p.add_argument("--registry-url", type=str, default=None, help="Remote or local registry HTTP URL")
        list_p.add_argument("--json", action="store_true", help="Output repository catalog as JSON")

        # 5. inspect
        inspect_p = sub_actions.add_parser("inspect", help="Inspect image manifest and descriptors")
        inspect_p.add_argument("tag", type=str, help="Repository and tag to inspect")
        inspect_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage root directory")
        inspect_p.add_argument("--registry-url", type=str, default=None, help="Remote or local registry HTTP URL")
        inspect_p.add_argument("--json", action="store_true", help="Output manifest as JSON")

        return parser

    def _get_client(self, args: argparse.Namespace) -> Tuple[RegistryClient, RegistryStorageEngine]:
        reg_dir = getattr(args, "dir", None) or DEFAULT_REGISTRY_DIR
        storage = RegistryStorageEngine(reg_dir)
        reg_url = getattr(args, "registry_url", None)
        client = RegistryClient(base_url=reg_url, storage=storage if not reg_url else None)
        return client, storage

    @registry_errors_exit_1
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "registry_action", None)
        if not action:
            print("Error: registry action required (serve, push, pull, list, inspect)", file=sys.stderr)
            return 1

        client, storage = self._get_client(args)
        handler_name = f"_handle_{action}"
        handler = getattr(self, handler_name, None)
        if not handler:
            print(f"Error: Unknown registry action '{action}'", file=sys.stderr)
            return 1
        return handler(args, client, storage)

    def _handle_serve(self, args: argparse.Namespace, client: RegistryClient, storage: RegistryStorageEngine) -> int:
        server = EmbeddedRegistryServer(storage, port=args.port)
        server.start()
        print(f"⚡ DarkOS OCI Registry running at {server.url} (Storage: {storage.root_dir})")
        if args.daemon:
            return 0
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            print("\nShutting down OCI registry...")
            server.stop()
            return 0

    def _handle_push(self, args: argparse.Namespace, client: RegistryClient, storage: RegistryStorageEngine) -> int:
        repo, tag = parse_repo_tag(args.tag)
        if not args.image_path.exists():
            print(f"Error: Image path does not exist: {args.image_path}", file=sys.stderr)
            return 1
        layer_bytes = path_to_layer_bytes(args.image_path)
        config_bytes = json.dumps({"architecture": "amd64", "os": "linux"}).encode("utf-8")
        manifest, digest = client.push_image(
            repo=repo,
            tag=tag,
            config_bytes=config_bytes,
            layers=[layer_bytes],
            annotations={"org.opencontainers.image.title": args.image_path.name},
        )
        print(f"Pushed {repo}:{tag}")
        print(f"Digest: {digest}")
        print(f"Layers: {len(manifest.layers)} blob(s)")
        return 0

    def _handle_pull(self, args: argparse.Namespace, client: RegistryClient, storage: RegistryStorageEngine) -> int:
        repo, tag = parse_repo_tag(args.tag)
        manifest, digest = client.pull_manifest(repo, tag)
        if not manifest.layers:
            print(f"Error: Manifest for {repo}:{tag} contains no layers", file=sys.stderr)
            return 1
        dest = args.dest_path
        for idx, layer_desc in enumerate(manifest.layers):
            blob = client.pull_blob(repo, layer_desc.digest)
            out_file = dest if not dest.is_dir() else dest / f"layer_{idx}.blob"
            out_file.parent.mkdir(parents=True, exist_ok=True)
            out_file.write_bytes(blob)
            print(f"Saved layer {layer_desc.digest[:19]}... ({len(blob)} bytes) -> {out_file}")
        print(f"Pulled {repo}:{tag} ({digest})")
        return 0

    def _handle_list(self, args: argparse.Namespace, client: RegistryClient, storage: RegistryStorageEngine) -> int:
        repos = storage.list_repositories()
        catalog = {repo: client.list_tags(repo) for repo in repos}
        if getattr(args, "json", False):
            print(json.dumps(catalog, indent=2))
            return 0
        if not catalog:
            print("No repositories found in registry.")
            return 0
        print("OCI Repositories & Tags:")
        for repo, tags in catalog.items():
            print(f"  {repo}: {', '.join(tags) if tags else '<no tags>'}")
        return 0

    def _handle_inspect(self, args: argparse.Namespace, client: RegistryClient, storage: RegistryStorageEngine) -> int:
        repo, tag = parse_repo_tag(args.tag)
        manifest, digest = client.pull_manifest(repo, tag)
        if getattr(args, "json", False):
            out = manifest.to_dict()
            out["digest"] = digest
            print(json.dumps(out, indent=2))
            return 0
        print(f"Manifest for {repo}:{tag}:")
        print(f"  Digest: {digest}")
        print(f"  Config: {manifest.config.digest} ({manifest.config.size} bytes)")
        print(f"  Layers ({len(manifest.layers)}):")
        for idx, l in enumerate(manifest.layers):
            print(f"    [{idx}] {l.digest} ({l.size} bytes)")
        if manifest.annotations:
            print("  Annotations:")
            for k, v in manifest.annotations.items():
                print(f"    {k}: {v}")
        return 0
