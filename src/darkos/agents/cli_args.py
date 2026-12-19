"""Shared argparse flags for choosing and budgeting the LLM client."""

import argparse
from typing import Any, Dict, Tuple

from .spec import AGENT_NAMES, AUTH_MODES

DEFAULT_NETWORK = "allow-agent-only"


def add_llm_arguments(parser: argparse.ArgumentParser) -> None:
    """Add the shared LLM flags, skipping any option string the parser already defines."""
    existing = set(parser._option_string_actions)  # noqa: SLF001 - argparse has no public query

    flags: Tuple[Tuple[Tuple[str, ...], Dict[str, Any]], ...] = (
        (("--llm-cvm",), dict(choices=list(AGENT_NAMES), default=None,
            help="Run a coding agent inside a cvm sandbox as the LLM (subscription login; env DARKOS_LLM_PROVIDER=cvm DARKOS_CVM_AGENT)")),
        (("--llm-cli",), dict(choices=["claude", "agy"], default=None,
            help="Use a logged-in coding CLI as the LLM (propose-only, tools off)")),
        (("--auth",), dict(choices=list(AUTH_MODES), default="auto",
            help="Credential mode: auto = subscription login; api-key only when explicitly chosen")),
        (("--cvm-backend",), dict(type=str, default="auto", help="cvm backend (auto, docker, podman, ...)")),
        (("--cvm-network",), dict(type=str, default=DEFAULT_NETWORK,
            help=f"cvm network policy (default: {DEFAULT_NETWORK})")),
        (("--model",), dict(type=str, default=None, help="Model name passed to the agent")),
        (("--mock",), dict(action="store_true", help="Run in offline deterministic mock mode")),
        (("--max-tokens",), dict(type=int, default=None, help="Halt when LLM token use reaches N (env DARKOS_MAX_TOKENS)")),
        (("--max-seconds",), dict(type=float, default=None, help="Halt when LLM wall-clock reaches N seconds (env DARKOS_MAX_SECONDS)")),
        (("--max-llm-calls",), dict(type=int, default=None, help="Halt after N LLM calls (env DARKOS_MAX_LLM_CALLS)")),
    )
    for names, kwargs in flags:
        if any(n in existing for n in names):
            continue
        parser.add_argument(*names, **kwargs)
