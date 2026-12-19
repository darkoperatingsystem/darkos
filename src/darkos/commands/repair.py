"""CLI command router for cognitive code repair (Standard 50 / Standard 31)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Optional

from ..repair import (
    CognitiveRepairEngine,
    FleetRepairPipeline,
    MockRepairDriver,
    OllamaDriver,
    RepairPromptSynthesizer,
    RepairVerifier,
)
from .base import BaseCommand
from ..state_paths import darkos_paths


class RepairCommand(BaseCommand):
    """Cognitive code repair and generative refactoring bridge."""

    @property
    def name(self) -> str:
        return "repair"

    @property
    def help(self) -> str:
        return "Cognitive code repair and generative refactoring bridge"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        sub = parser.add_subparsers(dest="repair_action", required=True)

        # plan
        p_plan = sub.add_parser("plan", help="Diagnose code deficits and synthesize cognitive repair plan")
        p_plan.add_argument("target", type=Path, help="Path to repository or file to diagnose")
        p_plan.add_argument("--output", "-o", type=Path, default=None, help="Save repair plan to JSON file")
        p_plan.add_argument("--json", action="store_true", help="Output repair plan in JSON format")

        # run
        p_run = sub.add_parser("run", help="Execute sandboxed cognitive code repair loop")
        p_run.add_argument("target", type=Path, help="Path to repository or file to repair")
        p_run.add_argument("--provider", choices=["mock", "ollama"], default="mock", help="Inference provider (default: mock)")
        p_run.add_argument("--model", type=str, default="qwen2.5-coder:7b", help="LLM model identifier")
        p_run.add_argument("--endpoint", type=str, default="http://localhost:11434", help="Ollama API endpoint")
        p_run.add_argument("--max-retries", type=int, default=3, help="Maximum compiler repair attempts (default: 3)")
        p_run.add_argument("--apply", action="store_true", help="Apply repaired code mutations to source repository")
        p_run.add_argument("--dry-run", action="store_true", help="Simulate repair without modifying source files")
        p_run.add_argument("--json", action="store_true", help="Output execution summary in JSON format")

        # verify
        p_ver = sub.add_parser("verify", help="Adversarial dual-gate AST, security, and type verification")
        p_ver.add_argument("target", type=Path, help="Path to repository or file to verify")
        p_ver.add_argument("--run-tests", action="store_true", help="Execute pytest test suite as part of verification")
        p_ver.add_argument("--strict", action="store_true", help="Fail if warnings are encountered (e.g. unannotated public functions)")
        p_ver.add_argument("--json", action="store_true", help="Output verification report in JSON format")

        # sweep
        p_swp = sub.add_parser("sweep", help="Orchestrate fleet-wide cognitive repair sweep across quarantined repositories")
        p_swp.add_argument("target_root", type=Path, nargs="?", default=darkos_paths().raw_crawls, help="Path to quarantine root or directory of repositories")
        p_swp.add_argument("--provider", choices=["mock", "ollama"], default="mock", help="Inference provider (default: mock)")
        p_swp.add_argument("--model", type=str, default="qwen2.5-coder:7b", help="LLM model identifier")
        p_swp.add_argument("--endpoint", type=str, default="http://localhost:11434", help="Ollama API endpoint")
        p_swp.add_argument("--max-retries", type=int, default=3, help="Maximum compiler repair attempts per file (default: 3)")
        p_swp.add_argument("--apply", action="store_true", help="Apply verified code repairs directly to repositories")
        p_swp.add_argument("--dry-run", action="store_true", help="Simulate repair sweep without modifying files (default)")
        p_swp.add_argument("--strict", action="store_true", help="Fail verification on warnings")
        p_swp.add_argument("--run-tests", action="store_true", help="Execute test suites during verification")
        p_swp.add_argument("--report", type=Path, default=None, help="Save markdown/json summary report to file")
        p_swp.add_argument("--json", action="store_true", help="Output sweep summary in JSON format")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "repair_action", None)
        dispatch = {
            "plan": self._execute_plan,
            "run": self._execute_run,
            "verify": self._execute_verify,
            "sweep": self._execute_sweep,
        }
        handler = dispatch.get(action)
        if handler:
            return handler(args)
        sys.stderr.write(f"Unknown repair action: {action}\n")
        return 1

    def _execute_plan(self, args: argparse.Namespace) -> int:
        target = Path(args.target).resolve()
        if not target.exists():
            sys.stderr.write(f"Target path does not exist: {target}\n")
            return 1

        synthesizer = RepairPromptSynthesizer(target)
        plan = synthesizer.synthesize_plan()

        if args.output:
            out_path = Path(args.output).resolve()
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(json.dumps(plan.to_dict(), indent=2) + "\n", encoding="utf-8")

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(plan.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(plan.human_summary() + "\n")

        return 0

    def _execute_run(self, args: argparse.Namespace) -> int:
        target = Path(args.target).resolve()
        if not target.exists():
            sys.stderr.write(f"Target path does not exist: {target}\n")
            return 1

        if args.provider == "ollama":
            driver = OllamaDriver(endpoint=args.endpoint, model=args.model)
        else:
            driver = MockRepairDriver()

        dry_run = True if getattr(args, "dry_run", False) or not getattr(args, "apply", False) else False
        engine = CognitiveRepairEngine(target, driver=driver, max_retries=args.max_retries)
        summary = engine.repair_repository(apply=getattr(args, "apply", False), dry_run=dry_run)

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(summary.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(summary.human_summary() + "\n")

        return 0

    def _execute_verify(self, args: argparse.Namespace) -> int:
        target = Path(args.target).resolve()
        if not target.exists():
            sys.stderr.write(f"Target path does not exist: {target}\n")
            return 1

        verifier = RepairVerifier(target, strict=getattr(args, "strict", False))
        report = verifier.verify(run_tests=getattr(args, "run_tests", False))

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(report.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(report.human_summary() + "\n")

        return 0 if report.verdict == "PASS" else 1

    def _execute_sweep(self, args: argparse.Namespace) -> int:
        target_root = Path(args.target_root).resolve()
        if not target_root.exists():
            sys.stderr.write(f"Target root path does not exist: {target_root}\n")
            return 1

        if args.provider == "ollama":
            driver = OllamaDriver(endpoint=args.endpoint, model=args.model)
        else:
            driver = MockRepairDriver()

        dry_run = True if getattr(args, "dry_run", False) or not getattr(args, "apply", False) else False
        pipeline = FleetRepairPipeline(
            target_root,
            driver=driver,
            max_retries=args.max_retries,
            strict=getattr(args, "strict", False),
        )
        summary = pipeline.sweep(
            apply=getattr(args, "apply", False),
            dry_run=dry_run,
            run_tests=getattr(args, "run_tests", False),
        )

        if args.report:
            rep_path = Path(args.report).resolve()
            rep_path.parent.mkdir(parents=True, exist_ok=True)
            if rep_path.suffix == ".json":
                rep_path.write_text(json.dumps(summary.to_dict(), indent=2) + "\n", encoding="utf-8")
            else:
                rep_path.write_text(summary.human_summary() + "\n", encoding="utf-8")

        if getattr(args, "json", False):
            sys.stdout.write(json.dumps(summary.to_dict(), indent=2) + "\n")
        else:
            sys.stdout.write(summary.human_summary() + "\n")

        return 0


