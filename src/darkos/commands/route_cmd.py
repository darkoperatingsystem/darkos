"""
DarkOS CLI: Multi-Agent Intelligent Router (mad) & OKF Semantic Context Command.
Implements Standard 21 (mad C2 routing + reading-list / feed-brain-gh context assembly).
"""

import argparse
import json
from typing import Any, List, Optional

from .base import BaseCommand
from ..control.mad_router import MadRouterBridge


class RouteCommand(BaseCommand):
    """Command for multi-agent intelligent routing (mad) and OKF semantic context assembly."""

    @property
    def name(self) -> str:
        return "route"

    @property
    def help(self) -> str:
        return "Route tasks across Claude Code and Antigravity (mad) and assemble OKF context"

    @property
    def aliases(self) -> List[str]:
        return ["mad"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )
        sub = parser.add_subparsers(
            dest="route_action",
            help="Routing action (status, plan, context)",
        )

        status_p = sub.add_parser("status", help="Inspect mad router and semantic context substrates")
        status_p.add_argument("--json", action="store_true", help="Output telemetry as JSON")

        plan_p = sub.add_parser("plan", help="Compute deterministic multi-agent routing plan for a task")
        plan_p.add_argument("task", help="Task description to route")
        plan_p.add_argument(
            "--complexity",
            choices=["low", "medium", "high"],
            default=None,
            help="Explicit reasoning density override",
        )
        plan_p.add_argument(
            "--rate-limited",
            action="append",
            default=[],
            help="Runtime currently rate-limited (e.g. claude-code or agy)",
        )
        plan_p.add_argument("--json", action="store_true", help="Output routing decision as JSON")

        ctx_p = sub.add_parser("context", help="Assemble OKF Markdown context slice from reading-list & feed-brain-gh")
        ctx_p.add_argument("query", help="Semantic query string")
        ctx_p.add_argument("--max-items", type=int, default=5, help="Maximum context snippets (default: 5)")
        ctx_p.add_argument("--json", action="store_true", help="Output context payload as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "route_action", None) or "status"

        if action == "status":
            status = MadRouterBridge.get_status()
            if getattr(args, "json", False):
                print(json.dumps(status, indent=2))
                return 0
            print("🧭 [DarkOS] Multi-Agent Intelligent Router (mad) Status")
            print(f"  • Router Role IRI       : {status.get('role_iri', 'N/A')}")
            print(f"  • Active Router Provider: {status.get('active_router_provider') or 'None'}")
            print(f"  • Context Role IRI      : {status.get('context_role_iri', 'N/A')}")
            ctx_provs = ", ".join(status.get("active_context_providers", [])) or "None"
            print(f"  • Active Context Provs  : {ctx_provs}")
            print(f"  • mad Checkout          : {'✅ PRESENT' if status['mad_checkout_present'] else '⚠️ MISSING'} ({status['mad_path']})")
            print(f"  • reading-list Substrate: {'✅ PRESENT' if status['reading_list_present'] else '⚠️ MISSING'} ({status['reading_list_path']})")
            print(f"  • feed-brain-gh         : {'✅ PRESENT' if status['feed_brain_present'] else '⚠️ MISSING'} ({status['feed_brain_path']})")
            return 0

        if action == "plan":
            decision = MadRouterBridge.route_task(
                task=args.task,
                rate_limited_runtimes=getattr(args, "rate_limited", []),
                complexity=getattr(args, "complexity", None),
            )
            if getattr(args, "json", False):
                print(json.dumps(decision.to_dict(), indent=2))
                return 0
            print(f"🧭 [DarkOS mad] Route Decision for: {decision.task}")
            print(f"  • Selected Runtime : {decision.agent_runtime} (Tier: {decision.model_tier})")
            print(f"  • Fallback Runtime : {decision.fallback_runtime}")
            print(f"  • Handoff Triggered: {decision.handoff_triggered}")
            print(f"  • Reason           : {decision.reason}")
            return 0

        if action == "context":
            ctx = MadRouterBridge.assemble_okf_context(
                query=args.query,
                max_items=getattr(args, "max_items", 5),
            )
            if getattr(args, "json", False):
                print(json.dumps(ctx, indent=2))
                return 0
            print(ctx["okf_markdown"])
            return 0

        return 1
