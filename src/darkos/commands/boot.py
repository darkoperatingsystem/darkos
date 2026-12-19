"""Boot Command: Operator entry point for the Dark Software Factory autonomous loop."""

import argparse
import inspect
import math
from pathlib import Path
import sys
from typing import Any, Dict, Optional

from .base import BaseCommand
from ..control.runtime import FactoryRuntime
from ..control.executor_types import host_exec_allowed
from ..control.boot_session import (
    build_boot_llm_client, format_banner, format_event, format_result, resolve_intent, run_spec_to_ship,
)


class BootCommand(BaseCommand):
    """Initializes and runs the autonomous Dark Software Factory TDD and verification loop."""

    @property
    def name(self) -> str:
        return "boot"

    @property
    def help(self) -> str:
        return "Boot the Dark Software Factory autonomous execution loop"

    @property
    def aliases(self) -> list[str]:
        return ["start"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        boot_parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help)
        boot_parser.add_argument("path", nargs="?", type=Path, default=None, help="Target repository directory (defaults to current directory)")
        boot_parser.add_argument("--milestone", "-m", type=str, default="M28", help="Active factory milestone (default: M28)")
        boot_parser.add_argument("--phase", "-p", type=str, default="Phase 28", help="Active factory phase (default: Phase 28)")
        boot_parser.add_argument("--instruction", "-i", type=str, default="Execute autonomous TDD repair and verification loop", help="Task instruction for autonomous loop")
        boot_parser.add_argument("--max-iterations", type=int, default=5, help="Maximum autonomous loop iterations (default: 5)")
        boot_parser.add_argument("--db-url", type=str, default=None, help="Checkpointer persistence database URI (optional)")
        boot_parser.add_argument("--mock", action="store_true", help="Run in offline deterministic mock mode")
        boot_parser.add_argument("--max-tokens", type=int, default=None, help="Halt when LLM token use reaches N (env DARKOS_MAX_TOKENS)")
        boot_parser.add_argument("--max-seconds", type=float, default=None, help="Halt when LLM wall-clock reaches N seconds (env DARKOS_MAX_SECONDS)")
        boot_parser.add_argument("--max-llm-calls", type=int, default=None, help="Halt after N LLM calls (env DARKOS_MAX_LLM_CALLS)")
        boot_parser.add_argument("--llm-cli", choices=["claude", "agy"], default=None, help="Use a logged-in coding CLI as the LLM (propose-only, tools off; env DARKOS_LLM_PROVIDER=cli DARKOS_CLI_AGENT)")
        boot_parser.add_argument("--test-cmd", type=str, default="", help="Override verification test command (e.g. 'pytest -q test/test_foo.py')")
        boot_parser.add_argument("--test-timeout", type=float, default=None, help="Verification command timeout in seconds (default: 30.0)")
        boot_parser.add_argument("--executor", "-e", choices=["docker", "cvm", "subprocess", "auto"], default="docker", help="Execution engine for test verification (default: docker)")
        boot_parser.add_argument("--image", type=str, default="darkos/cvm:latest", help="Container image for CVM sandbox (default: darkos/cvm:latest)")
        boot_parser.add_argument("--offline", "--network-isolated", action="store_true", help="Enforce hermetic offline execution (--network none)")
        boot_parser.add_argument("--allow-network", action="store_true", default=False, help="Explicit opt-in: allow container network egress (default is --network none)")
        boot_parser.add_argument("--memory", type=str, default="2g", help="Container memory limit (default: 2g)")
        boot_parser.add_argument("--cpus", type=str, default="2.0", help="Container CPU limit (default: 2.0)")
        boot_parser.add_argument("--pids-limit", type=int, default=256, help="Container maximum process limit (default: 256)")
        boot_parser.add_argument("--no-upstream-protection", action="store_true", help="Disable strict upstream intelligence protection boundaries")
        boot_parser.add_argument("--no-fallback", action="store_true", help="Disable host fallback on container failure (fallback is off unless DARKOS_ALLOW_HOST_EXEC=1)")
        boot_parser.add_argument("--cow", "--use-cow", action="store_true", help="Execute container verification inside an ephemeral copy-on-write (COW) workspace")
        boot_parser.add_argument("--cow-sync", action="store_true", help="Synchronize successful execution modifications back from COW workspace to host")
        boot_parser.add_argument("--user-mapping", type=str, default="auto", help="Container user mapping discipline (auto, none, keep-id, or UID:GID)")
        boot_parser.add_argument("--enforce-signatures", "--enforce", action="store_true", help="Enforce cryptographic Cosign signature validation on container images before execution")
        boot_parser.add_argument("--push", action="store_true", help="After shipping, push only the factory/* branch to origin (never the current branch)")
        boot_parser.add_argument("--spec-to-ship", action="store_true", help="Run the 5-phase Spec-to-Ship pipeline instead of the legacy repair loop")
        boot_parser.add_argument("--ambiguity-threshold", type=float, default=0.25, help="Maximum spec ambiguity score allowed in --spec-to-ship mode (default: 0.25)")
        from ..agents import add_llm_arguments

        add_llm_arguments(boot_parser)  # skips flags defined above
        return boot_parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        test_timeout = getattr(args, "test_timeout", None)
        if test_timeout is not None and not (math.isfinite(test_timeout) and test_timeout > 0):
            print(f"❌ Invalid --test-timeout value: {test_timeout} (must be a finite number > 0)")
            return 1
        if getattr(args, "spec_to_ship", False) and getattr(args, "test_cmd", "") and not sys.stdin.isatty():
            print("❌ --test-cmd is not accepted in unattended --spec-to-ship: "
                  "the verification command comes from the locked manifest.")
            return 2

        raw_path = (
            args.path
            or (orch.nodes.target_repo if orch else None)
            or getattr(args, "target_dir", None)
            or Path.cwd()
        )
        target_dir = Path(raw_path).resolve()

        milestone, phase, instruction, intent_ctx = resolve_intent(
            target_dir, args.milestone, args.phase, args.instruction
        )
        for line in format_banner(target_dir, milestone, phase, instruction, intent_ctx, args):
            print(line)

        def on_event(node_name: str, state_update: Dict[str, Any]) -> None:
            """Prints high-level phase transitions and status badges to stdout."""
            executor = getattr(args, "executor", "subprocess")
            for line in format_event(node_name, state_update, milestone, phase, executor):
                print(line)

        if getattr(args, "spec_to_ship", False):
            final_state = run_spec_to_ship(
                target_dir=target_dir,
                milestone=milestone,
                phase=phase,
                instruction=instruction,
                args=args,
                on_event=on_event,
            )
        else:
            runtime = FactoryRuntime(
                target_dir=target_dir,
                milestone=milestone,
                active_phase=phase,
                max_iterations=args.max_iterations,
                db_url=args.db_url,
                on_event=on_event,
                llm_client=build_boot_llm_client(args),
                executor_kind=args.executor,
                image=args.image,
                offline=not getattr(args, "allow_network", False),
                memory_limit=args.memory,
                cpu_limit=args.cpus,
                pids_limit=getattr(args, "pids_limit", 256),
                upstream_protection=not getattr(args, "no_upstream_protection", False),
                fallback_on_error=host_exec_allowed() and not getattr(args, "no_fallback", False),
                allow_host=host_exec_allowed(),
                use_cow=getattr(args, "cow", False),
                cow_sync_on_success=getattr(args, "cow_sync", False),
                user_mapping=getattr(args, "user_mapping", "auto"),
                test_timeout=test_timeout,
            )

            test_cmd = getattr(args, "test_cmd", "") or ""
            run_kwargs: Dict[str, Any] = {
                "instruction": instruction,
                "thread_id": f"boot_{milestone}_{phase}",
            }
            sig_params = inspect.signature(runtime.run_sync).parameters
            if (
                test_cmd
                or "command_to_run" in sig_params
                or any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
            ):
                run_kwargs["command_to_run"] = test_cmd
            final_state = runtime.run_sync(**run_kwargs)

        lines, code = format_result(final_state)
        for line in lines:
            print(line)
        branch = final_state.get("branch")
        if getattr(args, "push", False) and code == 0 and branch:
            from ..control.git import GitCommitter

            err = GitCommitter.push_branch(target_dir, branch)
            if err:
                print(f"❌ [GIT COMMITTER] push of {branch} to origin failed: {err}")
                return 1
            print(f"📤 [GIT COMMITTER] pushed {branch} to origin")
        return code
