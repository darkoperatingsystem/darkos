"""
DarkOS Control Layer: Decoupled Asynchronous Factory Runtime
Demonstrates event-driven task execution with zero head-of-line blocking for telemetry.
"""

import asyncio
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

from .events import CancellationToken, EventBus, EventEnvelope


class DecoupledFactoryRuntime:
    """Asynchronous, event-driven factory control engine decoupled from synchronous loops."""

    def __init__(self, event_bus: EventBus, target_dir: Optional[Path] = None) -> None:
        self.event_bus = event_bus
        self.target_dir = target_dir or Path.cwd()
        self.is_running = False
        self._subscriptions: List[str] = []
        self._active_tasks: Dict[str, asyncio.Task] = {}
        self._completed_tasks: List[Dict[str, Any]] = []
        self._cancellation_tokens: Dict[str, CancellationToken] = {}

    async def start(self) -> None:
        """Initializes event listeners for tasks, telemetry, and control."""
        if self.is_running:
            return

        sub_task = await self.event_bus.subscribe("darkos.tasks.submit", self._on_task_submit)
        sub_ping = await self.event_bus.subscribe("darkos.telemetry.ping", self._on_telemetry_ping)
        sub_emerg = await self.event_bus.subscribe("darkos.control.emergency", self._on_emergency)

        self._subscriptions.extend([sub_task, sub_ping, sub_emerg])
        self.is_running = True

    async def stop(self) -> None:
        """Stops runtime and cleans up active subscriptions and tasks."""
        if not self.is_running:
            return

        # Trip all active cancellation tokens
        for token in self._cancellation_tokens.values():
            token.cancel("Runtime stopping")

        # Cancel remaining background tasks
        for task in self._active_tasks.values():
            if not task.done():
                task.cancel()

        for sub_id in self._subscriptions:
            await self.event_bus.unsubscribe(sub_id)

        self._subscriptions.clear()
        self.is_running = False

    async def _on_task_submit(self, envelope: EventEnvelope) -> None:
        """Handles incoming task dispatch without blocking event bus listeners."""
        task_id = envelope.payload.get("task_id", envelope.id)
        causality = envelope.causality_token
        token = CancellationToken()
        self._cancellation_tokens[causality] = token

        async def _execute_task() -> None:
            start_time = time.time()
            work_duration = float(envelope.payload.get("duration", 0.05))
            # Slice execution to honor cooperative cancellation
            slices = max(1, int(work_duration / 0.01))
            slice_dur = work_duration / slices

            try:
                for _ in range(slices):
                    token.check_cancelled()
                    await asyncio.sleep(slice_dur)

                token.check_cancelled()
                result_payload = {
                    "task_id": task_id,
                    "status": "completed",
                    "elapsed_sec": round(time.time() - start_time, 4),
                    "output": envelope.payload.get("command", "task_executed"),
                }
            except asyncio.CancelledError:
                result_payload = {
                    "task_id": task_id,
                    "status": "cancelled",
                    "elapsed_sec": round(time.time() - start_time, 4),
                    "reason": token.reason or "Preempted",
                }

            self._completed_tasks.append(result_payload)
            self._active_tasks.pop(causality, None)
            self._cancellation_tokens.pop(causality, None)

            # Publish task completion result
            await self.event_bus.publish(
                EventEnvelope(
                    topic="darkos.tasks.result",
                    payload=result_payload,
                    causality_token=causality,
                    source={"agent_id": "decoupled_runtime", "role": "worker", "stratum": 50},
                )
            )

        task = asyncio.create_task(_execute_task())
        self._active_tasks[causality] = task

    async def _on_telemetry_ping(self, envelope: EventEnvelope) -> None:
        """Immediate, non-blocking telemetry response."""
        await self.event_bus.publish(
            EventEnvelope(
                topic="darkos.telemetry.pong",
                payload={"ping_timestamp": envelope.timestamp, "runtime_status": "healthy"},
                causality_token=envelope.causality_token,
                source={"agent_id": "decoupled_runtime", "role": "telemetry", "stratum": 50},
            )
        )

    async def _on_emergency(self, envelope: EventEnvelope) -> None:
        """Processes out-of-band preemption broadcast."""
        causality = envelope.causality_token
        if causality in self._cancellation_tokens:
            self._cancellation_tokens[causality].cancel("Emergency signal")
        elif envelope.target in ("*", "all"):
            for tok in self._cancellation_tokens.values():
                tok.cancel("Global emergency preemption")

    async def submit_task_and_wait(
        self, task_id: str, duration: float = 0.05, timeout: float = 5.0
    ) -> EventEnvelope:
        """Helper to submit a task and await its completion envelope."""
        envelope = EventEnvelope(
            topic="darkos.tasks.submit",
            payload={"task_id": task_id, "duration": duration},
            source={"agent_id": "orchestrator", "role": "lead", "stratum": 50},
        )
        # We listen for darkos.tasks.result with matching causality_token
        loop = asyncio.get_running_loop()
        future: asyncio.Future[EventEnvelope] = loop.create_future()

        async def _result_handler(res_env: EventEnvelope) -> None:
            if res_env.causality_token == envelope.causality_token and not future.done():
                future.set_result(res_env)

        sub_id = await self.event_bus.subscribe("darkos.tasks.result", _result_handler)
        try:
            await self.event_bus.publish(envelope)
            return await asyncio.wait_for(future, timeout=timeout)
        finally:
            await self.event_bus.unsubscribe(sub_id)
