"""
DarkOS CLI: explicit substrate build and status (`darkos substrate build|status <role>`).
Substrate lookups never compile anything; this is the only command that runs cargo/go.
"""

import argparse
import json
from typing import Any, Dict, Optional

from .base import BaseCommand
from ..control.substrate_registry import SubstrateRole, default_registry
from ..substrates.build import build, build_kind, locate_binary
from ..substrates.errors import SubstrateUnavailable

ROLE_ALIASES: Dict[str, str] = {
    "verifier": SubstrateRole.FORMAL_LOGIC_VERIFIER,
    "translator": SubstrateRole.ONTOLOGY_TRANSLATOR,
    "context": SubstrateRole.SEMANTIC_CONTEXT_PROVIDER,
    "pki": SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER,
    "router": SubstrateRole.COGNITIVE_ROUTER,
    "bus": SubstrateRole.DISTRIBUTED_MESH_BUS,
}


class SubstrateCommand(BaseCommand):
    """Build or inspect the binary behind a substrate role."""

    @property
    def name(self) -> str:
        return "substrate"

    @property
    def help(self) -> str:
        return "Build or inspect substrate provider binaries (explicit; lookups never build)"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        sub = parser.add_subparsers(dest="substrate_action", help="build or status")
        for action, text in (("build", "Build the active provider for a role into the private cache"),
                             ("status", "Show the active provider and its binary for a role")):
            p = sub.add_parser(action, help=text)
            p.add_argument("role", help=f"Role: {', '.join(ROLE_ALIASES)} (or a dsfo:*Role IRI)")
            p.add_argument("--json", action="store_true", help="Output as JSON")
        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "substrate_action", None)
        role = ROLE_ALIASES.get(getattr(args, "role", "") or "", getattr(args, "role", "") or "")
        if action not in ("build", "status") or role not in SubstrateRole.ROLE_TO_STRATUM:
            print(f"usage: darkos substrate build|status <{'|'.join(ROLE_ALIASES)}>")
            return 2
        provider = default_registry().resolve_primary(role)
        if provider is None:
            print(f"No provider registered for {role}")
            return 1
        info: Dict[str, Any] = {"role_iri": role, "provider_id": provider.provider_id, "available": provider.is_available,
                                "build_kind": build_kind(provider), "action": action}
        rc = 0
        if action == "build":
            try:
                info["binary"], info["built"] = str(build(provider)), True
            except SubstrateUnavailable as exc:
                info["error"], info["built"], rc = str(exc), False, 1
        else:
            binary = locate_binary(provider)
            info["binary"] = str(binary) if binary else None
        if getattr(args, "json", False):
            print(json.dumps(info, indent=2))
        elif "error" in info:
            print(f"Build failed for {info['provider_id']}: {info['error']}")
        elif action == "build":
            print(f"Built {info['provider_id']} -> {info['binary']}")
        else:
            print(f"{role}: provider={info['provider_id']} available={info['available']} "
                  f"binary={info['binary'] or 'none (run: darkos substrate build)'} build_kind={info['build_kind'] or 'n/a'}")
        return rc
