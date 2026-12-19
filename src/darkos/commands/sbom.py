"""
DarkOS CLI: Software Bill of Materials (SBOM) Generation & Attachment Command.
Supports CycloneDX 1.5 and SPDX 2.3 standards (Standard 49).
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional, Tuple

from .base import BaseCommand
from ..state_paths import darkos_paths
from ..control.registry_client import RegistryClient
from ..control.registry_storage import RegistryStorageEngine
from ..supplychain.sbom_attacher import SBOMRegistryAttacher
from ..supplychain.sbom_extractors import extract_all_components
from ..supplychain.sbom_generators import CycloneDXGenerator, SPDXGenerator
from .registry_errors import registry_errors_exit_1

DEFAULT_REGISTRY_DIR = darkos_paths().registry


def resolve_client(args: argparse.Namespace) -> RegistryClient:
    reg_url = getattr(args, "registry_url", None)
    if reg_url:
        return RegistryClient(base_url=reg_url)
    reg_dir = getattr(args, "dir", None) or DEFAULT_REGISTRY_DIR
    storage = RegistryStorageEngine(reg_dir)
    return RegistryClient(storage=storage)


class SBOMCommand(BaseCommand):
    """Command managing Software Bill of Materials generation, attachment, and inspection."""

    @property
    def name(self) -> str:
        return "sbom"

    @property
    def help(self) -> str:
        return "Generate, attach, and inspect CycloneDX 1.5 & SPDX 2.3 SBOMs for artifacts"

    @property
    def aliases(self) -> List[str]:
        return ["bom"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help, aliases=self.aliases)
        sub_actions = parser.add_subparsers(
            dest="sbom_action",
            help="SBOM action to execute (generate, attach, inspect)",
        )

        # 1. generate
        gen_p = sub_actions.add_parser("generate", help="Generate SBOM from local repository lockfiles")
        gen_p.add_argument("--target", type=Path, default=Path.cwd(), help="Target repository directory")
        gen_p.add_argument("--format", choices=["cyclonedx", "spdx", "both"], default="cyclonedx", help="SBOM format")
        gen_p.add_argument("--output", type=Path, default=None, help="Output destination file")
        gen_p.add_argument("--json", action="store_true", help="Print SBOM JSON to stdout")

        # 2. attach
        att_p = sub_actions.add_parser("attach", help="Generate and attach SBOM to an image in OCI registry")
        att_p.add_argument("image_ref", type=str, help="Target image reference (e.g. repo:tag)")
        att_p.add_argument("--target", type=Path, default=Path.cwd(), help="Target repository directory")
        att_p.add_argument("--format", choices=["cyclonedx", "spdx"], default="cyclonedx", help="SBOM format")
        att_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        att_p.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")

        # 3. inspect
        ins_p = sub_actions.add_parser("inspect", help="Retrieve and inspect attached SBOM from OCI registry")
        ins_p.add_argument("image_ref", type=str, help="Target image reference to inspect")
        ins_p.add_argument("--format", choices=["cyclonedx", "spdx"], default="cyclonedx", help="SBOM format")
        ins_p.add_argument("--dir", type=Path, default=DEFAULT_REGISTRY_DIR, help="Registry storage directory")
        ins_p.add_argument("--registry-url", type=str, default=None, help="Registry HTTP URL")
        ins_p.add_argument("--json", action="store_true", help="Print raw SBOM document as JSON")

        return parser

    @registry_errors_exit_1
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "sbom_action", None)
        if not action:
            print("Error: sbom action required (generate, attach, inspect)", file=sys.stderr)
            return 1
        handler = getattr(self, f"_handle_{action}", None)
        if not handler:
            print(f"Error: Unknown sbom action '{action}'", file=sys.stderr)
            return 1
        return handler(args)

    def _handle_generate(self, args: argparse.Namespace) -> int:
        components = extract_all_components(args.target)
        meta = {"name": args.target.name, "version": "1.0.0"}

        docs: Dict[str, Any] = {}
        if args.format in ("cyclonedx", "both"):
            docs["cyclonedx"] = CycloneDXGenerator.generate(components, meta)
        if args.format in ("spdx", "both"):
            docs["spdx"] = SPDXGenerator.generate(components, meta)

        out_doc = docs if args.format == "both" else next(iter(docs.values()))
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(out_doc, indent=2), encoding="utf-8")
            print(f"Generated {args.format} SBOM with {len(components)} components -> {args.output}")
            return 0

        if getattr(args, "json", False):
            print(json.dumps(out_doc, indent=2))
            return 0

        print(f"Generated {args.format.upper()} SBOM:")
        print(f"  Total Components: {len(components)}")
        for c in components[:10]:
            print(f"    - {c.ecosystem}: {c.name} ({c.version})")
        if len(components) > 10:
            print(f"    ... and {len(components) - 10} more.")
        return 0

    def _handle_attach(self, args: argparse.Namespace) -> int:
        client = resolve_client(args)
        components = extract_all_components(args.target)
        meta = {"name": args.image_ref, "version": "latest"}

        if args.format == "cyclonedx":
            sbom_dict = CycloneDXGenerator.generate(components, meta)
        else:
            sbom_dict = SPDXGenerator.generate(components, meta)

        tag = SBOMRegistryAttacher.attach_sbom(
            client=client,
            image_ref=args.image_ref,
            sbom_dict=sbom_dict,
            sbom_format=args.format,
        )
        print(f"Attached {args.format.upper()} SBOM ({len(components)} components) to {args.image_ref}")
        print(f"Published to SBOM tag: {tag}")
        return 0

    def _handle_inspect(self, args: argparse.Namespace) -> int:
        client = resolve_client(args)
        sbom_dict = SBOMRegistryAttacher.fetch_sbom(client, args.image_ref, args.format)
        if not sbom_dict:
            print(f"No {args.format} SBOM found for {args.image_ref}", file=sys.stderr)
            return 1

        if getattr(args, "json", False):
            print(json.dumps(sbom_dict, indent=2))
            return 0

        fmt_name = sbom_dict.get("bomFormat") or sbom_dict.get("spdxVersion", "SBOM")
        comps = sbom_dict.get("components") or sbom_dict.get("packages", [])
        print(f"Attached {fmt_name} for {args.image_ref}:")
        print(f"  Components ({len(comps)}):")
        for c in comps[:10]:
            name = c.get("name")
            ver = c.get("version") or c.get("versionInfo", "")
            print(f"    - {name} ({ver})")
        if len(comps) > 10:
            print(f"    ... and {len(comps) - 10} more.")
        return 0
