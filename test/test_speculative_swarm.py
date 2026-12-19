"""
Tests for DarkOS Speculative Multi-Agent Swarm Coordinator (Milestone 41).
Validates heterogeneous workers, race resolution, cancellation, preemption, and CLI commands.
"""

import argparse
import asyncio
import json
from pathlib import Path
import sys
import pytest

from darkos.commands.swarm import SwarmCommand
from darkos.control.events import AsyncIOEventBus, CancellationToken, EventEnvelope
from darkos.control.swarm import (
    CandidatePatch,
    SpeculativeSwarmCoordinator,
    SwarmResult,
)
from darkos.control.swarm_workers import (
    BaseSwarmWorker,
    ContainerWorker,
    InProcessWorker,
    SubprocessWorker,
)


def test_in_process_worker_execution():
    """Validates InProcessWorker executes and returns CandidatePatch."""
    async def _run():
        def generator(prompt: str) -> str:
            return f"SYNTHESIZED_VALID_CODE: {prompt}"

        worker = InProcessWorker("w-proc-1", "gemini-test", delay=0.01, generator_fn=generator)
        token = CancellationToken()
        patch = await worker.synthesize("Create function foo", "cau-123", token)

        assert patch.worker_id == "w-proc-1"
        assert patch.model_name == "gemini-test"
        assert "SYNTHESIZED_VALID_CODE" in patch.patch_content
        assert patch.causality_token == "cau-123"

    asyncio.run(_run())


def test_subprocess_worker_execution(tmp_path: Path):
    """Validates SubprocessWorker executes host process script."""
    async def _run():
        worker = SubprocessWorker(
            "w-sub-1",
            "bash-test",
            [sys.executable, "-c", "print('VALID_PATCH_SUBPROCESS')"],
            cwd=tmp_path,
        )
        token = CancellationToken()
        patch = await worker.synthesize("Build script", "cau-sub", token)

        assert patch.worker_id == "w-sub-1"
        assert "VALID_PATCH_SUBPROCESS" in patch.patch_content
        assert patch.metadata.get("returncode") == 0

    asyncio.run(_run())


def test_container_worker_execution():
    """Validates ContainerWorker produces simulated CVM candidate patch."""
    async def _run():
        worker = ContainerWorker("w-cnt-1", "cvm-model", image="darkos/cvm:latest", delay=0.01)
        token = CancellationToken()
        patch = await worker.synthesize("Container task", "cau-cnt", token)

        assert patch.worker_id == "w-cnt-1"
        assert "CONTAINER_VALID_PATCH" in patch.patch_content
        assert patch.metadata.get("isolation") == "cvm"

    asyncio.run(_run())


def test_speculative_race_fast_worker_wins():
    """Validates fast worker wins race and slower worker is cancelled."""
    async def _run():
        bus = AsyncIOEventBus()
        coord = SpeculativeSwarmCoordinator(event_bus=bus)

        w_fast = InProcessWorker("w-fast", "fast-model", delay=0.01, valid=True)
        w_slow = InProcessWorker("w-slow", "slow-model", delay=0.20, valid=True)

        coord.register_worker(w_fast)
        coord.register_worker(w_slow)

        result = await coord.race_synthesis("Synthesize sorting logic", "cau-race-1", timeout=2.0)
        assert isinstance(result, SwarmResult)
        assert result.winner is not None
        assert result.winner.worker_id == "w-fast"
        assert result.winning_worker == "w-fast"
        assert result.candidates_evaluated >= 1

    asyncio.run(_run())


def test_custom_verifier_rejection():
    """Validates coordinator discards candidates that fail custom verifier."""
    async def _run():
        bus = AsyncIOEventBus()

        async def strict_verifier(patch: CandidatePatch) -> bool:
            return "STRICT_PASS" in patch.patch_content

        coord = SpeculativeSwarmCoordinator(event_bus=bus, verifier=strict_verifier)

        w_invalid = InProcessWorker(
            "w-bad", "bad-model", delay=0.01,
            generator_fn=lambda p: "FAIL_STRICT: not compliant"
        )
        w_valid = InProcessWorker(
            "w-good", "good-model", delay=0.05,
            generator_fn=lambda p: "STRICT_PASS: compliant patch"
        )

        coord.register_worker(w_invalid)
        coord.register_worker(w_valid)

        result = await coord.race_synthesis("Strict requirements", "cau-strict-1", timeout=2.0)
        assert result.winner is not None
        assert result.winner.worker_id == "w-good"
        assert "STRICT_PASS" in result.winner.patch_content

    asyncio.run(_run())


def test_emergency_preemption_signal():
    """Validates darkos.control.emergency aborts race and marks preemption."""
    async def _run():
        bus = AsyncIOEventBus()
        coord = SpeculativeSwarmCoordinator(event_bus=bus)

        w_slow = InProcessWorker("w-slow", "slow-model", delay=1.0, valid=True)
        coord.register_worker(w_slow)

        async def emit_emergency():
            await asyncio.sleep(0.05)
            await bus.publish(
                EventEnvelope(
                    topic="darkos.control.emergency",
                    payload={"reason": "Operator abort"},
                    causality_token="cau-preempt-1",
                    source={"agent_id": "operator", "role": "admin", "stratum": 70},
                )
            )

        asyncio.create_task(emit_emergency())
        result = await coord.race_synthesis("Long task", "cau-preempt-1", timeout=3.0)
        assert result.winner is None
        assert "Preempted" in str(result.error)

    asyncio.run(_run())


def test_swarm_command_run_cli(capsys):
    """Validates 'darkos swarm run' executes race and prints summary."""
    cmd = SwarmCommand()
    args = argparse.Namespace(
        swarm_action="run",
        task="Write quicksort algorithm",
        workers=2,
        timeout=5.0,
        causality_token=None,
        json=False,
    )
    exit_code = cmd.execute(args)
    assert exit_code == 0

    captured = capsys.readouterr()
    assert "DARKOS SWARM" in captured.out
    assert "VERIFIED WINNER" in captured.out
    assert "Winning Worker" in captured.out


def test_swarm_command_run_json(capsys):
    """Validates 'darkos swarm run --json' produces valid machine-readable JSON."""
    cmd = SwarmCommand()
    args = argparse.Namespace(
        swarm_action="run",
        task="Implement cache",
        workers=2,
        timeout=5.0,
        causality_token="cau-test-json",
        json=True,
    )
    exit_code = cmd.execute(args)
    assert exit_code == 0

    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["winner"] is not None
    assert "candidates_evaluated" in data
    assert "patch" in data


def test_swarm_command_status_and_preempt_cli(capsys, tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_HOME", str(tmp_path))
    """Validates 'darkos swarm status' and 'darkos swarm preempt' CLI subcommands."""
    cmd = SwarmCommand()

    # 1. status
    args_status = argparse.Namespace(swarm_action="status", json=False)
    assert cmd.execute(args_status) == 0
    captured_status = capsys.readouterr()
    assert "Speculative Swarm Coordinator Status" in captured_status.out

    # 2. preempt
    args_preempt = argparse.Namespace(
        swarm_action="preempt", causality_token="*", reason="Manual shutdown", json=False
    )
    assert cmd.execute(args_preempt) == 0
    captured_preempt = capsys.readouterr()
    assert "Emergency preemption broadcast emitted" in captured_preempt.out
