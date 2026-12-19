"""DarkOS CLI Subcommand Handler: `darkos intent refine`."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict

from ..control.intent_refiner import IntentRefiner


def register_refine_subparser(subparsers: Any) -> argparse.ArgumentParser:
    """Register the `refine` subcommand parser under `darkos intent`."""
    refine_p = subparsers.add_parser(
        "refine",
        help="Refine planning/INTENT.md via bounded ambiguity loop and optionally seal IntentAnchor",
    )
    refine_p.add_argument("--repo", type=Path, default=Path("."), help="Target repository root")
    refine_p.add_argument("--instruction", type=str, default="", help="Optional clarifying instruction")
    refine_p.add_argument("--threshold", type=float, default=0.25, help="Max allowed ambiguity score (default: 0.25)")
    refine_p.add_argument("--max-rounds", type=int, default=3, help="Max refinement rounds (1..5, default: 3)")
    refine_p.add_argument("--headless", action="store_true", help="Run non-interactively without TTY prompts")
    refine_p.add_argument("--seal", action="store_true", help="Seal planning/intent_anchor.json on convergence")
    refine_p.add_argument("--accept-generated", action="store_true", help="Operator accepts heuristic/LLM-generated clauses in headless mode (otherwise refused)")
    refine_p.add_argument("--allow-mock-smt", action="store_true", help="Allow mock SMT verification when darklang binary is absent")
    refine_p.add_argument("--json", action="store_true", help="Output structured JSON report")
    return refine_p


def run_intent_refine(args: argparse.Namespace) -> int:
    """Execute `darkos intent refine` and return 0 on convergence (and seal if requested)."""
    repo = Path(getattr(args, "repo", Path("."))).resolve()
    instruction = str(getattr(args, "instruction", "") or "")
    threshold = float(getattr(args, "threshold", 0.25))
    max_rounds = int(getattr(args, "max_rounds", 3))
    headless = bool(getattr(args, "headless", False))
    seal = bool(getattr(args, "seal", False))
    allow_mock_smt = bool(getattr(args, "allow_mock_smt", False))
    as_json = bool(getattr(args, "json", False))

    try:
        refiner = IntentRefiner(
            ambiguity_threshold=threshold,
            max_rounds=max_rounds,
            allow_mock_smt=allow_mock_smt,
            prompt_fn=None if headless else input,
        )
    except ValueError as exc:
        if as_json:
            print(json.dumps({"converged": False, "errors": [str(exc)]}, indent=2))
        else:
            print(f"Error: {exc}", file=sys.stderr)
        return 2

    try:
        result = refiner.refine(repo_root=repo, instruction=instruction, seal=seal, headless=headless, accept_generated=bool(getattr(args, "accept_generated", False)))
    except EOFError:
        msg = "Interactive input aborted (EOF on stdin); rerun with --headless for non-interactive mode."
        if as_json:
            print(json.dumps({"converged": False, "sealed": False, "errors": [msg]}, indent=2))
        else:
            print(f"Error: {msg}", file=sys.stderr)
        return 1
    ok = result.converged and (not seal or result.sealed_path is not None)

    payload: Dict[str, Any] = {
        "converged": result.converged,
        "sealed": result.sealed_path is not None,
        "ambiguity_score": result.spec.ambiguity_score,
        "smt_verified": result.spec.smt_verified,
        "anchor_id": result.anchor.anchor_id if result.anchor else None,
        "sealed_path": str(result.sealed_path) if result.sealed_path else None,
        "target_paths": list(result.spec.target_paths),
        "non_goals": list(result.spec.non_goals),
        "rounds": [
            {
                "round_index": r.round_index,
                "ambiguity_before": r.ambiguity_before,
                "ambiguity_after": r.ambiguity_after,
                "findings_resolved": r.findings_resolved,
                "edits_applied": list(r.edits_applied),
            }
            for r in result.rounds
        ],
        "errors": list(result.errors),
    }

    if as_json:
        print(json.dumps(payload, indent=2))
    else:
        status = "CONVERGED" if ok else "FAILED"
        print(f"[DarkOS Intent Refiner] {status} | ambiguity={result.spec.ambiguity_score:.2f} | smt={result.spec.smt_verified} | rounds={len(result.rounds)}")
        if result.anchor and result.sealed_path:
            print(f"  Anchor: {result.anchor.anchor_id} -> {result.sealed_path}")
        for err in result.errors:
            print(f"  Error: {err}", file=sys.stderr)

    if ok:
        return 0
    return 1 if result.errors else 2
