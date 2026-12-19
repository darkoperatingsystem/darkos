"""DarkLang DSL & DarkIR execution command."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Optional

from .base import BaseCommand


class LangCommand(BaseCommand):
    """Manages DarkLang manifests and DarkIR intermediate representation."""

    @property
    def name(self) -> str:
        return "lang"

    @property
    def help(self) -> str:
        return "Manage DarkLang manifests and DarkIR intermediate representation"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        lang_parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        lang_subparsers = lang_parser.add_subparsers(dest="lang_action", help="DarkLang actions")

        # check (native Rust static verification)
        chk_parser = lang_subparsers.add_parser(
            "check", help="Statically verify invariants and termination proofs using native compiler"
        )
        chk_parser.add_argument("file", type=Path, help="DarkLang manifest file (.dark, .darklang, .json)")
        chk_parser.add_argument("--json", action="store_true", help="Emit JSON report")
        chk_parser.add_argument(
            "--engine", choices=["auto", "rust", "python"], default="auto", help="Engine (default: auto)"
        )

        # validate
        val_parser = lang_subparsers.add_parser("validate", help="Validate DarkLang manifest syntax and invariants")
        val_parser.add_argument("file", type=Path, help="DarkLang manifest file (.dark, .darklang, .json)")
        val_parser.add_argument(
            "--engine", choices=["auto", "rust", "python"], default="auto", help="Engine (default: auto)"
        )

        # inspect
        insp_parser = lang_subparsers.add_parser("inspect", help="Inspect compiled DarkIR DAG and multi-scale temporal horizons")
        insp_parser.add_argument("file", type=Path, help="DarkLang manifest file (.dark, .darklang, .json)")
        insp_parser.add_argument(
            "--engine", choices=["auto", "rust", "python"], default="auto", help="Engine (default: auto)"
        )

        # compile
        comp_parser = lang_subparsers.add_parser("compile", help="Compile DarkIR to execution target runtime")
        comp_parser.add_argument("file", type=Path, help="DarkLang manifest file (.dark, .darklang, .json)")
        comp_parser.add_argument("--target", choices=["bash", "json"], default="bash", help="Target emission format (default: bash)")
        comp_parser.add_argument(
            "--engine", choices=["auto", "rust", "python"], default="auto", help="Engine (default: auto)"
        )

        # status
        stat_parser = lang_subparsers.add_parser("status", help="Display multi-scale temporal horizon status table")
        stat_parser.add_argument("file", type=Path, help="DarkLang manifest file (.dark, .darklang, .json)")

        return lang_parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        from ..lang import DarkLangParser, RustDarkLangBridge

        bridge = RustDarkLangBridge()
        engine = getattr(args, "engine", "auto")
        prefer_rust = engine in ("auto", "rust") and bridge.is_available()

        if args.lang_action == "check":
            if prefer_rust:
                emit_json = getattr(args, "json", False)
                is_valid, report = bridge.check(args.file, json_mode=emit_json)
                if emit_json:
                    print(json.dumps(report, indent=2) if isinstance(report, dict) else report)
                else:
                    print(report)
                return 0 if is_valid else 1

        # Native Rust inspect when requested or auto
        if args.lang_action == "inspect" and prefer_rust and engine == "rust":
            report = bridge.inspect(args.file, json_mode=True)
            print(json.dumps(report, indent=2) if isinstance(report, dict) else report)
            return 0

        # Fallback or pure Python parsing
        try:
            module = DarkLangParser.parse_file(args.file)
        except Exception as e:
            print(f"❌ Syntax/Parse Error in {args.file}: {e}", file=sys.stderr)
            return 1

        if args.lang_action in ("validate", "check"):
            inv_count = len(module.intent.invariants) if module.intent else 0
            wf_count = len(module.workflows)
            engine_tag = "Rust native" if prefer_rust else "Python interpreter"
            print(f"✅ [VALID] DarkLang manifest {args.file.name} is valid ({engine_tag}).")
            print(f"   Intent: {module.intent.name if module.intent else 'None'}")
            print(f"   Horizon: {module.intent.horizon.value.upper() if module.intent else 'N/A'}")
            print(f"   Invariants: {inv_count} defined")
            print(f"   Workflows: {wf_count} defined")
            return 0

        if args.lang_action == "inspect":
            print(module.to_json(indent=2))
            return 0

        if args.lang_action == "compile":
            if args.target == "json":
                print(module.to_json(indent=2))
            else:
                print(module.compile_to_bash())
            return 0

        if args.lang_action == "status":
            print("╔══════════════════════════════════════════════════════════════════════════════════╗")
            print("║             ⚡ DARKLANG MULTI-SCALE TEMPORAL HORIZON STATUS ⚡                   ║")
            print("╚══════════════════════════════════════════════════════════════════════════════════╝")
            if module.intent:
                print(f"[MACRO/MESO] Intent: {module.intent.name:<30} Status: {module.intent.state.value}")
                print(f"             Epoch: {module.intent.epoch:<15} Tier: {module.intent.tier}")
                for inv in module.intent.invariants:
                    print(f"             🛡️ Invariant: {inv.expression}")
            for wf in module.workflows:
                print(f"\n[MESO] Workflow: {wf.name} (Gear {wf.gear}) Status: {wf.state.value}")
                for ph in wf.phases:
                    print(f"  ● [MICRO] Phase: {ph.name:<25} Status: {ph.state.value}")
                    for st in ph.steps:
                        print(f"     ▪ [NANO] Step: {st.name:<22} Op: {st.op:<6} Status: {st.state.value}")
            return 0

        return 0
