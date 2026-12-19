"""
DarkOS CLI: SLSA Level 3 Build Provenance Attestation & Verification Command.
Implements in-toto Statement v1 and SLSA Provenance v1.0 specifications.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives.asymmetric import ed25519

from .base import BaseCommand
from ..state_paths import darkos_paths
from ..supplychain.provenance_attacher import ProvenanceRegistryAttacher, parse_repo_tag
from ..supplychain.provenance_builder import ProvenanceBuilder
from ..supplychain.provenance_verifier import ProvenanceVerifier
from ..control.registry_client import RegistryClient
from ..control.registry_storage import RegistryStorageEngine
from .registry_errors import registry_errors_exit_1

DEFAULT_REGISTRY_DIR = darkos_paths().registry


def resolve_client(args: argparse.Namespace) -> RegistryClient:
    """Resolve RegistryClient from command line arguments."""
    reg_url = getattr(args, "registry_url", None)
    if reg_url:
        return RegistryClient(base_url=reg_url)
    reg_dir = getattr(args, "dir", None) or DEFAULT_REGISTRY_DIR
    storage = RegistryStorageEngine(reg_dir)
    return RegistryClient(storage=storage)


class ProvenanceCommand(BaseCommand):
    """Command managing SLSA build provenance attestation, verification, and inspection."""

    @property
    def name(self) -> str:
        return "provenance"

    @property
    def help(self) -> str:
        return "Attest, verify, and inspect SLSA v1.0 / in-toto build provenance for artifacts"

    @property
    def aliases(self) -> List[str]:
        return ["prov", "slsa"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help, aliases=self.aliases)
        sub_actions = parser.add_subparsers(dest="prov_action", help="Provenance action to execute")

        # 1. attest
        att_p = sub_actions.add_parser("attest", help="Generate, sign, and attach SLSA provenance to an image")
        att_p.add_argument("image_ref", type=str, help="Target image reference (e.g. repo:tag)")
        att_p.add_argument("--builder-key", type=Path, default=None, help="Path to builder Ed25519 private key")
        att_p.add_argument("--build-type", type=str, default=None, help="SLSA buildType URI")
        att_p.add_argument("--allow-dirty", action="store_true", help="Allow attestation from dirty workspace")
        att_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        att_p.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")

        # 2. verify
        ver_p = sub_actions.add_parser("verify", help="Verify SLSA provenance attestation for an image")
        ver_p.add_argument("image_ref", type=str, help="Target image reference")
        ver_p.add_argument("--builder-pub", type=Path, default=None, help="Path to builder Ed25519 public key")
        ver_p.add_argument("--commit", type=str, default=None, help="Expected source git commit SHA")
        ver_p.add_argument("--allow-dirty", action="store_true", help="Accept builds with dirty workspace")
        ver_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        ver_p.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")
        ver_p.add_argument("--json", action="store_true", help="Print verified statement as JSON")

        # 3. inspect
        ins_p = sub_actions.add_parser("inspect", help="Retrieve and inspect attached SLSA provenance")
        ins_p.add_argument("image_ref", type=str, help="Target image reference")
        ins_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        ins_p.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")
        ins_p.add_argument("--json", action="store_true", help="Print raw attestation envelope as JSON")

        return parser

    @registry_errors_exit_1
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "prov_action", None)
        if not action:
            print("Error: provenance action required (attest, verify, inspect)", file=sys.stderr)
            return 1
        handler = getattr(self, f"_handle_{action}", None)
        if not handler:
            print(f"Error: Unknown provenance action '{action}'", file=sys.stderr)
            return 1
        return handler(args)

    def _handle_attest(self, args: argparse.Namespace) -> int:
        client = resolve_client(args)
        repo, tag = parse_repo_tag(args.image_ref)
        try:
            _, manifest_digest = client.pull_manifest(repo, tag)
        except Exception as e:
            print(f"Error: Failed to resolve image manifest for '{args.image_ref}': {e}", file=sys.stderr)
            return 1

        meta = ProvenanceBuilder.collect_build_metadata()
        if meta.get("git", {}).get("dirty") and not args.allow_dirty:
            print("Error: Workspace has uncommitted changes. Use --allow-dirty to override.", file=sys.stderr)
            return 1

        statement = ProvenanceBuilder.build_statement(args.image_ref, manifest_digest, meta, args.build_type)

        if args.builder_key and args.builder_key.is_file():
            priv_bytes = args.builder_key.read_bytes()
        else:
            priv = ed25519.Ed25519PrivateKey.generate()
            priv_bytes = priv.private_bytes_raw()

        envelope = ProvenanceBuilder.sign_statement(statement, priv_bytes)
        att_tag = ProvenanceRegistryAttacher.attach_attestation(client, args.image_ref, envelope.to_dict())

        print(f"Successfully generated and attached SLSA Provenance to {args.image_ref}")
        print(f"  Target Digest : {manifest_digest}")
        print(f"  Attestation   : {att_tag}")
        print(f"  Git Commit    : {meta.get('git', {}).get('commit', 'unknown')[:10]}")
        return 0

    def _handle_verify(self, args: argparse.Namespace) -> int:
        client = resolve_client(args)
        repo, tag = parse_repo_tag(args.image_ref)
        try:
            _, manifest_digest = client.pull_manifest(repo, tag)
        except Exception as e:
            print(f"Error: Target image manifest '{args.image_ref}' not found: {e}", file=sys.stderr)
            return 1

        envelope = ProvenanceRegistryAttacher.fetch_attestation(client, args.image_ref)
        if not envelope:
            print(f"Error: No provenance attestation attached to '{args.image_ref}'", file=sys.stderr)
            return 1

        builder_pub = args.builder_pub.read_bytes() if args.builder_pub and args.builder_pub.is_file() else None
        valid, msg, stmt = ProvenanceVerifier.verify_attestation(
            envelope_dict=envelope,
            expected_digest=manifest_digest,
            expected_commit=args.commit,
            trusted_builder_pub=builder_pub,
            allow_dirty=args.allow_dirty,
        )

        if not valid:
            print(f"Verification FAILED: {msg}", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            print(json.dumps(stmt, indent=2))
            return 0

        print(f"Verification PASSED: {args.image_ref}")
        print(f"  Manifest Digest : {manifest_digest}")
        print(f"  Status          : {msg}")
        return 0

    def _handle_inspect(self, args: argparse.Namespace) -> int:
        client = resolve_client(args)
        envelope = ProvenanceRegistryAttacher.fetch_attestation(client, args.image_ref)
        if not envelope:
            print(f"Error: No provenance attestation attached to '{args.image_ref}'", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            print(json.dumps(envelope, indent=2))
            return 0

        from .provenance_models import DSSEEnvelope, InTotoStatement
        dsse = DSSEEnvelope.from_dict(envelope)
        stmt = InTotoStatement.from_dict(json.loads(dsse.decode_payload().decode("utf-8")))

        print(f"SLSA Build Provenance: {args.image_ref}")
        print(f"  Statement Type : {stmt._type}")
        print(f"  Predicate Type : {stmt.predicate_type}")
        pred = stmt.predicate
        bdef = pred.get("buildDefinition", {})
        print(f"  Build Type     : {bdef.get('buildType')}")
        src = bdef.get("externalParameters", {}).get("source", {})
        print(f"  Git Source     : {src.get('uri', 'unknown')}")
        print(f"  Git Commit     : {src.get('digest', {}).get('gitCommit', 'unknown')}")
        print(f"  Builder ID     : {pred.get('runDetails', {}).get('builder', {}).get('id')}")
        return 0
