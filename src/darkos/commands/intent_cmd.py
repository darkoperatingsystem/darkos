"""
DarkOS CLI: Natural Language Intent Compilation Command
Provides `darkos intent compile` and `darkos intent check` commands (Standard 30 & 41).
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from .intent_refine_cmd import register_refine_subparser, run_intent_refine
from ..control.intent_compiler import IntentTranspiler, TAXONOMY_DOMAINS
from ..lang.bridge import RustDarkLangBridge


class IntentCommand(BaseCommand):
    """CLI subcommand suite for Natural Language Intent to DarkLang compilation."""

    @property
    def name(self) -> str:
        return "intent"

    @property
    def help(self) -> str:
        return "Transpile natural language requirements to DarkIR and verify SMT invariants"

    @property
    def aliases(self) -> List[str]:
        return ["intent-transpile"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name,
            aliases=self.aliases,
            help=self.help,
            parents=[parent_parser],
        )
        intent_subs = parser.add_subparsers(dest="intent_action", help="Intent action")

        # darkos intent compile "<prompt>"
        compile_p = intent_subs.add_parser("compile", help="Compile requirement into DarkIR")
        compile_p.add_argument("requirement", type=str, help="Human natural language objective")
        compile_p.add_argument(
            "-o", "--output", type=Path, default=None, help="Target output file (default: stdout)"
        )
        compile_p.add_argument(
            "-d", "--domain", choices=TAXONOMY_DOMAINS, default=None, help="Ecosystem taxonomy domain"
        )
        compile_p.add_argument(
            "-g", "--gear", type=int, default=2, choices=[1, 2, 3], help="DarkOS autonomy gear (1, 2, 3)"
        )
        compile_p.add_argument(
            "-t", "--timeout", type=int, default=3600, help="Workflow execution timeout in seconds"
        )
        compile_p.add_argument("--json", action="store_true", help="Output verification report as JSON")
        compile_p.add_argument("--check", action="store_true", default=True, help="Run Rust SMT verification")

        # darkos intent check <manifest_path>
        check_p = intent_subs.add_parser("check", help="Verify DarkIR manifest via Rust SMT solver")
        check_p.add_argument("manifest", type=Path, help="Path to DarkIR manifest file")
        check_p.add_argument("--json", action="store_true", help="Output verification report as JSON")

        # darkos intent firedrill "<prompt>"
        drill_p = intent_subs.add_parser("firedrill", help="Execute 8-stage autonomous lights-out fire-drill")
        drill_p.add_argument("prompt", type=str, help="Human natural language objective")
        drill_p.add_argument("-d", "--domain", choices=TAXONOMY_DOMAINS, default=None, help="Ecosystem taxonomy domain")
        drill_p.add_argument("--json", action="store_true", help="Output verification report as JSON")
        drill_p.add_argument("--mock", action="store_true", help="Use the deterministic mock LLM driver (required; no live driver is wired yet)")
        register_refine_subparser(intent_subs)

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "intent_action", None)
        if not action or action == "compile":
            return self._execute_compile(args)
        elif action == "check":
            return self._execute_check(args)
        elif action == "firedrill":
            return self._execute_firedrill(args)
        elif action == "refine":
            return run_intent_refine(args)
        print(f"Unknown intent action: {action}", file=sys.stderr)
        return 1

    def _execute_compile(self, args: argparse.Namespace) -> int:
        req = getattr(args, "requirement", "").strip()
        if not req:
            print("Error: Natural language requirement cannot be empty.", file=sys.stderr)
            return 1

        transpiler = IntentTranspiler()
        output_p = getattr(args, "output", None)
        domain = getattr(args, "domain", None)
        gear = getattr(args, "gear", 2)
        timeout = getattr(args, "timeout", 3600)
        as_json = getattr(args, "json", False)

        is_valid, darkir, report = transpiler.compile_and_verify(
            requirement=req,
            output_path=output_p,
            domain=domain,
            gear=gear,
            timeout=timeout,
        )

        if as_json:
            out_obj = {
                "is_valid": is_valid,
                "requirement": req,
                "domain": transpiler.infer_domain(req) if not domain else domain,
                "output_file": str(output_p) if output_p and is_valid else None,
                "report": report,
                "darkir": darkir,
            }
            print(json.dumps(out_obj, indent=2))
            return 0 if is_valid else 1

        print("⚡ [DarkOS Intent Transpiler] Natural Language -> DarkIR Compilation")
        print(f"  • Objective : {req}")
        print(f"  • Domain    : {transpiler.infer_domain(req) if not domain else domain}")
        print(f"  • SMT Proof : {'✅ VALID' if is_valid else '❌ REJECTED'}")
        if output_p and is_valid:
            print(f"  • Manifest  : Written to {output_p}")
        elif output_p:
            print(f"  • Manifest  : Not written to {output_p} (verification failed)")
        else:
            print("\n--- [DarkIR AST Output] ---")
            print(darkir.strip())
            print("---------------------------\n")

        if not is_valid:
            print(f"Error diagnostics: {report}", file=sys.stderr)
            return 1
        return 0

    def _execute_check(self, args: argparse.Namespace) -> int:
        manifest_p = getattr(args, "manifest", None)
        if not manifest_p or not Path(manifest_p).is_file():
            print(f"Error: Manifest file not found: {manifest_p}", file=sys.stderr)
            return 1

        bridge = RustDarkLangBridge()
        as_json = getattr(args, "json", False)
        try:
            is_valid, report = bridge.check(manifest_p, json_mode=True)
        except FileNotFoundError as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

        if as_json:
            print(json.dumps({"is_valid": is_valid, "report": report}, indent=2))
            return 0 if is_valid else 1

        print(f"⚡ [DarkOS DarkLang SMT Solver] Checking {manifest_p.name}")
        print(f"  • Status : {'✅ VALID (Proofs pass)' if is_valid else '❌ INVALID'}")
        if isinstance(report, dict):
            for inv in report.get("passed_invariants", []):
                print(f"    ✔ {inv}")
            for diag in report.get("diagnostics", []):
                print(f"    ✖ [{diag.get('code')}] {diag.get('message')}")
        return 0 if is_valid else 1

    def _execute_firedrill(self, args: argparse.Namespace) -> int:
        from ..validation.fire_drill import FireDrillOrchestrator

        prompt = getattr(args, "prompt", "").strip()
        if not prompt:
            print("Error: Fire-drill prompt cannot be empty.", file=sys.stderr)
            return 1

        domain = getattr(args, "domain", None)
        as_json = getattr(args, "json", False)

        try:
            orch = FireDrillOrchestrator(mock=bool(getattr(args, "mock", False)))
        except ValueError as exc:
            print(f"Error: {exc} Pass --mock to run the simulated drill.", file=sys.stderr)
            return 1
        report = orch.run_sprint(prompt=prompt, domain=domain)

        if as_json:
            print(json.dumps(report, indent=2))
            return 0 if report.get("all_passed") else 1

        print("🔥 [DarkOS Gear 3] End-to-End Autonomous Lights-Out Fire-Drill")
        print(f"  • Objective : {prompt}")
        print(f"  • Status    : {'✅ 8/8 STAGES PASSED' if report.get('all_passed') else '❌ FAILED'}")
        print(f"  • Duration  : {report.get('total_duration_ms')} ms")
        for stage, data in report.get("stages", {}).items():
            st_name = stage.split("_", 1)[-1].replace("_", " ").title()
            print(f"    ✔ [{st_name}] {data.get('status')}")
        print(f"  • Toulmin Claim: {report.get('toulmin_argument', {}).get('claim')}")
        return 0 if report.get("all_passed") else 1
