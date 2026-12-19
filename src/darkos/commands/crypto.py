"""
DarkOS CLI: Sovereign Zero-Trust Cryptographic Identity & Component PKI Command.
Implements Standard 05, Standard 29, and Standard 43 for Component PKI & PASETO Tokens.
"""

from __future__ import annotations

import argparse
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from .crypto_handlers import (
    handle_id,
    handle_init,
    handle_list,
    handle_token_mint,
    handle_token_verify,
    handle_verify,
)
from ..crypto.keystore import LocalKeyStore


class CryptoCommand(BaseCommand):
    """Command for managing Component PKI, asymmetric credentials, and identity verification."""

    @property
    def name(self) -> str:
        return "crypto"

    @property
    def help(self) -> str:
        return "Manage sovereign zero-trust cryptographic identities, PKI, and PASETO tokens"

    @property
    def aliases(self) -> List[str]:
        return ["pki", "identity"]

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
            dest="crypto_action",
            help="Cryptographic action (init, id, verify, list, token)",
        )

        # 1. init
        init_p = sub_actions.add_parser("init", help="Initialize component cryptographic credentials")
        init_p.add_argument("--component-id", default="darkos-node", help="Unique component identifier")
        init_p.add_argument("--name", default="DarkOS Node Agent", help="Human-readable component name")
        init_p.add_argument("--domain", default="darkos.mesh", help="Ecosystem domain taxonomy")
        init_p.add_argument("--stratum", type=int, default=1, help="Stratum hierarchy (0=Root, 1=Core, 2=Swarm)")
        init_p.add_argument("--capabilities", default="", help="Comma-separated capability tags")
        init_p.add_argument("--root", action="store_true", help="Initialize as sovereign genesis root trust anchor")
        init_p.add_argument("--force", action="store_true", help="Overwrite existing credentials if present")
        init_p.add_argument("--json", action="store_true", help="Output result as JSON")

        # 2. id
        id_p = sub_actions.add_parser("id", help="Display component identity document and public credentials")
        id_p.add_argument("--component-id", default="darkos-node", help="Component identifier to display")
        id_p.add_argument("--json", action="store_true", help="Output CID as JSON")

        # 3. verify
        verify_p = sub_actions.add_parser("verify", help="Verify cryptographic integrity of a CID file")
        verify_p.add_argument("cid_path", help="Path to Component Identity Document (.cid.json)")
        verify_p.add_argument("--anchor", help="Optional path to custom root_anchor.json file")
        verify_p.add_argument("--json", action="store_true", help="Output verification telemetry as JSON")

        # 4. list
        list_p = sub_actions.add_parser("list", help="List all registered component identities in local keystore")
        list_p.add_argument("--json", action="store_true", help="Output identity list as JSON")

        # 5. token
        token_p = sub_actions.add_parser("token", help="Mint and verify PASETO v4 capability tokens")
        token_subs = token_p.add_subparsers(dest="token_action", help="Token operation (mint, verify)")

        mint_p = token_subs.add_parser("mint", help="Mint a new PASETO v4.public capability token")
        mint_p.add_argument("--sub", required=True, help="Subject identity identifier")
        mint_p.add_argument("--capabilities", "--cap", default="", help="Comma-separated capabilities")
        mint_p.add_argument("--stratum", type=int, default=1, help="Stratum tier (0..5)")
        mint_p.add_argument("--ttl", type=int, default=3600, help="Time to live in seconds")
        mint_p.add_argument("--json", action="store_true", help="Output minted token as JSON")

        tverify_p = token_subs.add_parser("verify", help="Verify a PASETO capability token")
        tverify_p.add_argument("token", help="PASETO token string to verify")
        tverify_p.add_argument("--capability", "--cap", help="Assert required capability is granted")
        tverify_p.add_argument("--max-stratum", type=int, help="Assert maximum stratum limit")
        tverify_p.add_argument("--json", action="store_true", help="Output verification telemetry as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "crypto_action", None)
        keystore = LocalKeyStore()

        if action == "init":
            return handle_init(args, keystore)
        elif action == "id":
            return handle_id(args, keystore)
        elif action == "verify":
            return handle_verify(args, keystore)
        elif action == "list":
            return handle_list(args, keystore)
        elif action == "token":
            tok_action = getattr(args, "token_action", None)
            if tok_action == "mint":
                return handle_token_mint(args, keystore)
            elif tok_action == "verify":
                return handle_token_verify(args, keystore)
            else:
                print("Usage: darkos crypto token [mint|verify] --help", file=sys.stderr)
                return 1
        else:
            print("Usage: darkos crypto [init|id|verify|list|token] --help", file=sys.stderr)
            return 1
