"""
DarkOS Verification Suite: Event-Driven Control Machinery & Message Broker Research Spike (Phase 34.8)
Tests Tier 0 embedded event buses, SQLite WAL durability, benchmarks, swarms, preemption, and decoupled execution.
"""

import asyncio
import tempfile
import time
from pathlib import Path
import pytest

from darkos.control.events import (
    AsyncIOEventBus,
    CancellationToken,
    EventEnvelope,
    SQLiteWALEventBus,
)
from darkos.control.benchmark import MessageBrokerBenchmarkHarness
from darkos.control.swarm import (
    CandidatePatch,
    SpeculativeSwarmCoordinator,
    SwarmWorker,
)
from darkos.control.decoupled import DecoupledFactoryRuntime


def test_asyncio_event_bus_pub_sub() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()
        received: list[EventEnvelope] = []

        async def _handler(env: EventEnvelope) -> None:
            received.append(env)

        sub_id = await bus.subscribe("darkos.events.*", _handler)
        env1 = EventEnvelope(topic="darkos.events.state", payload={"state": "active"})
        env2 = EventEnvelope(topic="other.events.ignore", payload={"data": 123})
        await bus.publish(env1)
        await bus.publish(env2)

        assert len(received) == 1
        assert received[0].topic == "darkos.events.state"
        assert received[0].payload["state"] == "active"
        await bus.unsubscribe(sub_id)

    asyncio.run(_run())


def test_asyncio_event_bus_request_reply() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()

        async def _responder(env: EventEnvelope) -> None:
            reply = EventEnvelope(
                topic="darkos.replies.test",
                payload={"ack": True},
                causality_token=env.causality_token,
            )
            await bus.publish(reply)

        sub_id = await bus.subscribe("darkos.requests.*", _responder)
        request = EventEnvelope(topic="darkos.requests.ping", payload={"ping": True})
        reply_env = await bus.request_reply(request, timeout=2.0)

        assert reply_env.payload["ack"] is True
        assert reply_env.causality_token == request.causality_token
        await bus.unsubscribe(sub_id)

    asyncio.run(_run())


def test_sqlite_wal_event_bus_durability() -> None:
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / ".darkos" / "events.db"
            bus = SQLiteWALEventBus(db_path)
            env = EventEnvelope(
                topic="darkos.durability.test",
                payload={"saved": True, "count": 42},
                priority=150,
            )
            await bus.publish(env)

            # Verify database file and persisted records
            assert db_path.exists()
            replayed = bus.replay(topic_pattern="darkos.durability.*")
            assert len(replayed) == 1
            assert replayed[0].id == env.id
            assert replayed[0].payload["count"] == 42

    asyncio.run(_run())


def test_sqlite_wal_event_bus_replay() -> None:
    async def _run() -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            db_path = Path(tmpdir) / "events.db"
            bus = SQLiteWALEventBus(db_path)
            for i in range(5):
                env = EventEnvelope(topic=f"darkos.batch.{i % 2}", payload={"index": i})
                await bus.publish(env)

            replayed_0 = bus.replay(topic_pattern="darkos.batch.0")
            assert len(replayed_0) == 3
            replayed_all = bus.replay()
            assert len(replayed_all) == 5

    asyncio.run(_run())


def test_transport_benchmark_harness() -> None:
    async def _run() -> None:
        harness = MessageBrokerBenchmarkHarness()
        bus = AsyncIOEventBus()
        stats = await harness.benchmark_latency(bus, message_count=20)
        assert stats.sample_count == 20
        assert stats.p50_ms >= 0.0

        result = await harness.run_benchmark("AsyncIO", bus, message_count=20)
        assert result.throughput_msg_per_sec > 0.0
        assert result.memory_rss_mb > 0.0

    asyncio.run(_run())


def test_speculative_synthesis_swarm_racing() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()
        coordinator = SpeculativeSwarmCoordinator(bus)
        w_fast = SwarmWorker("w_fast", "mock-fast", delay=0.02, valid=True)
        w_slow = SwarmWorker("w_slow", "mock-slow", delay=0.10, valid=True)
        coordinator.register_worker(w_fast)
        coordinator.register_worker(w_slow)

        result = await coordinator.race_synthesis("Implement feature X", "causal_race_1")
        assert result.winner is not None
        assert result.winner.worker_id == "w_fast"
        assert result.winner.status == "accepted"

    asyncio.run(_run())


def test_speculative_synthesis_swarm_cancellation() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()
        coordinator = SpeculativeSwarmCoordinator(bus)
        w_invalid_fast = SwarmWorker("w_fast", "mock-fast", delay=0.01, valid=False)
        w_valid_slow = SwarmWorker("w_valid_slow", "mock-slow", delay=0.05, valid=True)
        coordinator.register_worker(w_invalid_fast)
        coordinator.register_worker(w_valid_slow)

        result = await coordinator.race_synthesis("Implement feature Y", "causal_race_2")
        assert result.winner is not None
        assert result.winner.worker_id == "w_valid_slow"
        assert result.candidates_evaluated >= 2

    asyncio.run(_run())


def test_out_of_band_emergency_preemption() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()
        coordinator = SpeculativeSwarmCoordinator(bus)
        w_slow = SwarmWorker("w_slow", "mock-slow", delay=0.5, valid=True)
        coordinator.register_worker(w_slow)

        async def _trigger_emergency() -> None:
            await asyncio.sleep(0.03)
            await bus.publish(
                EventEnvelope(
                    topic="darkos.control.emergency",
                    payload={"reason": "kill_switch"},
                    causality_token="causal_preempt_1",
                )
            )

        task = asyncio.create_task(_trigger_emergency())
        start = time.time()
        result = await coordinator.race_synthesis("Run long task", "causal_preempt_1")
        elapsed = time.time() - start
        await task

        assert result.winner is None
        assert "Preempted" in str(result.error)
        assert elapsed < 0.3

    asyncio.run(_run())


def test_cancellation_token_propagation() -> None:
    token = CancellationToken()
    callback_executed = False

    def _on_cancel() -> None:
        nonlocal callback_executed
        callback_executed = True

    token.register_callback(_on_cancel)
    assert not token.is_cancelled
    token.cancel("User aborted")
    assert token.is_cancelled
    assert callback_executed
    assert token.reason == "User aborted"

    with pytest.raises(asyncio.CancelledError):
        token.check_cancelled()


def test_e2e_decoupled_execution_loop() -> None:
    async def _run() -> None:
        bus = AsyncIOEventBus()
        runtime = DecoupledFactoryRuntime(bus)
        await runtime.start()

        try:
            # Start a 100ms task
            task_future = asyncio.create_task(
                runtime.submit_task_and_wait("task_long", duration=0.1)
            )

            # Concurrently send telemetry ping - must respond without head-of-line blocking
            ping_env = EventEnvelope(topic="darkos.telemetry.ping", payload={})
            pong_received = asyncio.Event()

            async def _pong_handler(env: EventEnvelope) -> None:
                if env.causality_token == ping_env.causality_token:
                    pong_received.set()

            sub_id = await bus.subscribe("darkos.telemetry.pong", _pong_handler)
            await bus.publish(ping_env)

            # Ping should resolve almost immediately, way before 100ms task finishes
            start_ping = time.time()
            await asyncio.wait_for(pong_received.wait(), timeout=0.05)
            ping_latency = time.time() - start_ping
            assert ping_latency < 0.05
            await bus.unsubscribe(sub_id)

            # Wait for long task to complete
            result_env = await task_future
            assert result_env.payload["status"] == "completed"
            assert result_env.payload["task_id"] == "task_long"
        finally:
            await runtime.stop()

    asyncio.run(_run())
