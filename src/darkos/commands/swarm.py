"""
DarkOS CLI Command: Speculative Multi-Agent Swarm Coordinator.
Provides swarm racing, candidate synthesis, and emergency preemption (Standard 47).
"""

import argparse
import asyncio
import json
from pathlib import Path
import sys
import time
from typing import Any, List, Optional
import uuid

from .base import BaseCommand
from ..control import kill_switch
from ..control.events import AsyncIOEventBus, EventEnvelope
from ..control.swarm import CandidatePatch, SpeculativeSwarmCoordinator, SwarmResult
from ..control.swarm_workers import ContainerWorker, InProcessWorker, SubprocessWorker
from ..ontology.product_ontology import run_post_build_ontology_hook


class SwarmCommand(BaseCommand):
    """Orchestrates speculative multi-agent worker races, candidate synthesis, and preemption."""

    @property
    def name(self) -> str:
        return "swarm"

    @property
    def help(self) -> str:
        return "Manage autonomous speculative swarm coordination and parallel candidate synthesis"

    @property
    def aliases(self) -> List[str]:
        return ["sw"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )
        sub = p.add_subparsers(dest="swarm_action", help="Swarm action (run, status, preempt)")

        # 1. run
        run_p = sub.add_parser("run", help="Race speculative workers on a task description")
        run_p.add_argument("--task", "-t", required=True, help="Task description or code prompt to synthesize")
        run_p.add_argument("--workers", "-w", type=int, default=3, help="Number of concurrent speculative workers (default: 3)")
        run_p.add_argument("--timeout", type=float, default=10.0, help="Race timeout in seconds (default: 10.0)")
        run_p.add_argument("--causality-token", "-c", default=None, help="Unique causality token for traceability")
        run_p.add_argument("--with-ontology", action="store_true", help="Run post-build ontology hook on success")
        run_p.add_argument("--json", action="store_true", help="Output raw JSON race telemetry")

        # 2. status
        status_p = sub.add_parser("status", help="Display swarm coordinator architecture and worker archetypes")
        status_p.add_argument("--json", action="store_true", help="Output status telemetry as JSON")

        # 3. preempt
        preempt_p = sub.add_parser("preempt", help="Broadcast emergency preemption signal to abort in-flight workers")
        preempt_p.add_argument("--causality-token", "-c", default="*", help="Target causality token (* for all)")
        preempt_p.add_argument("--reason", "-r", default="Operator emergency stop", help="Preemption rationale")
        preempt_p.add_argument("--json", action="store_true", help="Output preemption telemetry as JSON")

        # 4. resume (explicitly clear a durable stop signal)
        resume_p = sub.add_parser("resume", help="Clear a durable emergency stop signal so runs may proceed")
        resume_p.add_argument("--causality-token", "-c", default="*", help="Token whose stop to clear (* for broadcast)")

        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "swarm_action", None) or "status"

        if action == "run":
            return asyncio.run(self._execute_run(args))
        elif action == "status":
            return self._execute_status(args)
        elif action == "preempt":
            return asyncio.run(self._execute_preempt(args))
        elif action == "resume":
            cleared = kill_switch.clear(getattr(args, "causality_token", "*") or "*")
            print("Emergency stop cleared." if cleared else "No emergency stop was engaged.")
            return 0
        else:
            print(f"❌ Unknown swarm action: {action}. Use run, status, preempt, or resume.", file=sys.stderr)
            return 1

    async def _execute_run(self, args: argparse.Namespace) -> int:
        bus = AsyncIOEventBus()
        coord = SpeculativeSwarmCoordinator(event_bus=bus)
        token = getattr(args, "causality_token", None) or f"swarm-task-{uuid.uuid4().hex[:8]}"
        task_desc = args.task
        num_workers = max(1, args.workers)

        # Provision heterogeneous worker pool
        for i in range(num_workers):
            worker_id = f"worker-{i+1}"
            delay = 0.05 + (i * 0.05)
            if i % 3 == 0:
                coord.register_worker(InProcessWorker(worker_id, f"gemini-flash-tier{i+1}", delay=delay, valid=True))
            elif i % 3 == 1:
                coord.register_worker(InProcessWorker(worker_id, f"claude-sonnet-tier{i+1}", delay=delay, valid=True))
            else:
                coord.register_worker(ContainerWorker(worker_id, f"cvm-isolated-tier{i+1}", delay=delay))

        res: SwarmResult = await coord.race_synthesis(task_desc, causality_token=token, timeout=args.timeout)

        ontology_hook_res = None
        if res.winner and getattr(args, "with_ontology", False):
            try:
                ontology_hook_res = run_post_build_ontology_hook(Path.cwd(), dry_run=False, lint=True)
            except Exception as exc:
                ontology_hook_res = {"errors": [str(exc)], "lint_ok": False}

        if getattr(args, "json", False):
            telemetry = {
                "causality_token": token,
                "winner": res.winner.worker_id if res.winner else None,
                "winning_model": res.winner.model_name if res.winner else None,
                "generation_time": res.winner.generation_time if res.winner else None,
                "candidates_evaluated": res.candidates_evaluated,
                "cancelled_workers": res.cancelled_count,
                "patch": res.winner.patch_content if res.winner else None,
                "error": res.error,
            }
            if ontology_hook_res is not None:
                telemetry["ontology_hook"] = ontology_hook_res
            print(json.dumps(telemetry, indent=2))
            return 0 if res.winner else 1

        print("⚡" * 40)
        print("🐝 [DARKOS SWARM] Speculative Multi-Agent Synthesis Race Outcome")
        print("⚡" * 40)
        print(f"Causality Token : {token}")
        print(f"Task Desc       : {task_desc}")
        print(f"Workers Raced   : {num_workers}")
        print(f"Race Outcome    : {'✅ VERIFIED WINNER' if res.winner else '❌ FAILED'}")

        if res.winner:
            print("-" * 80)
            print(f"Winning Worker  : {res.winner.worker_id} ({res.winner.model_name})")
            print(f"Latency         : {res.winner.generation_time:.4f}s")
            print(f"Evaluated / Can : {res.candidates_evaluated} evaluated, {res.cancelled_count} aborted via preemption")
            print("-" * 80)
            print(f"Accepted Patch  :\n{res.winner.patch_content}")
        else:
            print(f"Error           : {res.error}")

        if ontology_hook_res is not None:
            print(
                f"Ontology Hook   : lint_ok={ontology_hook_res.get('lint_ok')}, "
                f"triples={ontology_hook_res.get('triples_count', 0)}"
            )

        print("⚡" * 40)
        return 0 if res.winner else 1

    def _execute_status(self, args: argparse.Namespace) -> int:
        archetypes = [
            {"type": "InProcessWorker", "isolation": "asyncio event loop", "latency": "< 0.05s", "cost": "Minimal"},
            {"type": "SubprocessWorker", "isolation": "host process group", "latency": "0.1s - 0.5s", "cost": "Low"},
            {"type": "ContainerWorker", "isolation": "CVM Docker container", "latency": "0.5s - 2.0s", "cost": "Medium"},
            {"type": "KVMApplianceWorker", "isolation": "KVM QEMU VM", "latency": "2.0s - 5.0s", "cost": "High"},
        ]
        if getattr(args, "json", False):
            print(json.dumps({"worker_archetypes": archetypes, "protocol": "DAWP-1 / EventBus"}, indent=2))
            return 0

        print("⚡" * 40)
        print("🐝 [DARKOS SWARM] Speculative Swarm Coordinator Status")
        print("⚡" * 40)
        print(f"{'Worker Archetype':<20} | {'Isolation Model':<22} | {'Latency':<12} | {'Overhead'}")
        print("-" * 72)
        for arc in archetypes:
            print(f"{arc['type']:<20} | {arc['isolation']:<22} | {arc['latency']:<12} | {arc['cost']}")
        print("⚡" * 40)
        return 0

    async def _execute_preempt(self, args: argparse.Namespace) -> int:
        bus = AsyncIOEventBus()
        token = args.causality_token
        reason = args.reason
        envelope = EventEnvelope(
            topic="darkos.control.emergency",
            payload={"action": "emergency_preempt", "reason": reason, "target_token": token},
            causality_token=token if token != "*" else "broadcast-preempt",
            source={"agent_id": "operator", "role": "admin", "stratum": 10},
        )
        # Durable cross-process signal (observed by other processes), then in-process bus.
        kill_switch.engage(token, reason)
        await bus.publish(envelope)

        if getattr(args, "json", False):
            print(json.dumps({"preempted": True, "token": token, "reason": reason}, indent=2))
            return 0

        print(f"🛑 [DARKOS SWARM] Emergency preemption broadcast emitted for token '{token}'.")
        print(f"   Reason: {reason}")
        return 0
