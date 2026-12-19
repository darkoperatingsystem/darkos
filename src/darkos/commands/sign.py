"""
DarkOS CLI: Cryptographic Artifact Signing & Verification Commands.
Implements Sigstore Cosign-compatible signing and pre-execution gating (Standard 49).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseCommand
from ..state_paths import darkos_paths
from ..control.registry_client import RegistryClient, RegistryClientError
from ..control.registry_storage import RegistryStorageEngine
from ..supplychain.signing_engine import ArtifactSigningEngine
from ..supplychain.signing_gate import ArtifactSignatureGate, parse_repo_tag
from ..crypto.identity import ComponentPKIEngine
from ..crypto.keystore import LocalKeyStore
from ..crypto.models import KeyType, TrustAnchor
from .registry_errors import registry_errors_exit_1

DEFAULT_REGISTRY_DIR = darkos_paths().registry


def resolve_client(args: argparse.Namespace) -> RegistryClient:
    reg_url = getattr(args, "registry_url", None)
    if reg_url:
        return RegistryClient(base_url=reg_url)
    reg_dir = getattr(args, "dir", None) or DEFAULT_REGISTRY_DIR
    storage = RegistryStorageEngine(reg_dir)
    return RegistryClient(storage=storage)


class SignCommand(BaseCommand):
    """Sign an OCI image manifest and publish detached Cosign signature."""

    @property
    def name(self) -> str:
        return "sign"

    @property
    def help(self) -> str:
        return "Cryptographically sign an OCI container or VM image manifest (Cosign)"

    @property
    def aliases(self) -> List[str]:
        return ["cosign"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help, aliases=self.aliases)
        parser.add_argument("image_ref", type=str, help="Image reference to sign (e.g. repo:tag)")
        parser.add_argument("--identity", type=str, default="default", help="KeyStore identity to sign with")
        parser.add_argument("--key", type=Path, default=None, help="Path to raw 32-byte Ed25519 private key")
        parser.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        parser.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")
        parser.add_argument("--creator", type=str, default="DarkOS", help="Creator attribution metadata")
        return parser

    @registry_errors_exit_1
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        client = resolve_client(args)
        repo, tag = parse_repo_tag(args.image_ref)
        try:
            _, digest = client.pull_manifest(repo, tag)
        except RegistryClientError as e:
            print(f"Error pulling manifest for {args.image_ref}: {e}", file=sys.stderr)
            return 1

        if args.key and args.key.is_file():
            raw_k = args.key.read_bytes()
            priv_bytes = bytes.fromhex(raw_k.decode("ascii").strip()) if len(raw_k) == 64 else raw_k
            kp = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
            pub_bytes = priv_bytes[-32:] if len(priv_bytes) == 64 else kp.public_bytes
        else:
            keystore = LocalKeyStore()
            try:
                existing = keystore.load_key(args.identity, KeyType.ED25519)
            except Exception:
                existing = ComponentPKIEngine.generate_keypair(KeyType.ED25519)
                keystore.save_key(args.identity, existing)
            priv_bytes, pub_bytes = existing.private_bytes, existing.public_bytes

        payload, sig = ArtifactSigningEngine.sign_manifest(
            manifest_digest=digest,
            image_ref=args.image_ref,
            private_key_bytes=priv_bytes,
            optional={"creator": args.creator},
        )
        sig_tag = ArtifactSigningEngine.push_signature_artifact(
            client=client,
            repo=repo,
            manifest_digest=digest,
            payload_bytes=payload,
            sig_bytes=sig,
            public_key_bytes=pub_bytes,
        )
        print(f"Signed {args.image_ref} ({digest})")
        print(f"Published signature to {repo}:{sig_tag}")
        print(f"Signer Public Key: {pub_bytes.hex()}")
        return 0


class VerifyImageCommand(BaseCommand):
    """Verify cryptographic Cosign signature on an OCI container or VM image."""

    @property
    def name(self) -> str:
        return "verify-image"

    @property
    def help(self) -> str:
        return "Verify cryptographic Cosign signature on an OCI artifact"

    @property
    def aliases(self) -> List[str]:
        return ["verify-sig"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help, aliases=self.aliases)
        parser.add_argument("image_ref", type=str, help="Image reference to verify (e.g. repo:tag)")
        parser.add_argument("--key", type=Path, default=None, help="Path to trusted public key file (hex/raw)")
        parser.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        parser.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")
        parser.add_argument("--json", action="store_true", help="Output verification report as JSON")
        return parser

    @registry_errors_exit_1
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        client = resolve_client(args)
        allowed_keys: List[bytes] = []
        if args.key and args.key.is_file():
            raw = args.key.read_bytes()
            pk = bytes.fromhex(raw.decode("ascii").strip()) if len(raw) == 64 else raw
            allowed_keys.append(pk)

        gate = ArtifactSignatureGate(client=client, allowed_public_keys=allowed_keys, enforce=True)
        ok, report = gate.verify_image(args.image_ref)

        if getattr(args, "json", False):
            print(json.dumps(report, indent=2))
            return 0 if ok else 1

        if ok:
            print(f"Verified image: {args.image_ref}")
            print(f"  Digest: {report['digest']}")
            print(f"  Signer Key: {report['signer_key']}")
            return 0
        else:
            print(f"Verification FAILED for {args.image_ref}: {report.get('error')}", file=sys.stderr)
            return 1
