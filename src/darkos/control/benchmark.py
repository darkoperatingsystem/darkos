"""
DarkOS Control Layer: Message Broker Benchmarking Harness
Measures inter-agent message transit latency (p50/p95/p99), throughput, and memory footprint.
"""

import asyncio
import os
import resource
import statistics
import time
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

from .events import EventBus, EventEnvelope


@dataclass
class LatencyStats:
    """Statistical summary of message delivery latencies in milliseconds."""

    p50_ms: float
    p95_ms: float
    p99_ms: float
    min_ms: float
    max_ms: float
    mean_ms: float
    sample_count: int


@dataclass
class BenchmarkResult:
    """Comprehensive benchmark metrics for an event bus transport."""

    transport_name: str
    latency: LatencyStats
    throughput_msg_per_sec: float
    memory_rss_mb: float


class MessageBrokerBenchmarkHarness:
    """Measures latency distributions, throughput bounds, and memory overhead across transports."""

    @staticmethod
    def measure_memory_rss() -> float:
        """Returns current process Resident Set Size (RSS) in Megabytes."""
        try:
            with open("/proc/self/statm", "r", encoding="utf-8") as f:
                parts = f.read().split()
                # 2nd field is resident pages, page size is typically 4KB
                pages = int(parts[1])
                return (pages * os.sysconf("SC_PAGE_SIZE")) / (1024.0 * 1024.0)
        except Exception:
            ru = resource.getrusage(resource.RUSAGE_SELF)
            # ru_maxrss is in kilobytes on Linux
            return ru.ru_maxrss / 1024.0

    async def benchmark_latency(self, bus: EventBus, message_count: int = 500) -> LatencyStats:
        """Measures message publish-to-receipt roundtrip latency distribution."""
        latencies_ms: List[float] = []
        received_event = asyncio.Event()

        async def _ping_handler(envelope: EventEnvelope) -> None:
            # Calculate transit latency
            now = time.time()
            elapsed_ms = (now - envelope.timestamp) * 1000.0
            latencies_ms.append(max(elapsed_ms, 0.001))
            received_event.set()

        sub_id = await bus.subscribe("darkos.benchmark.ping", _ping_handler)
        try:
            for i in range(message_count):
                received_event.clear()
                envelope = EventEnvelope(
                    topic="darkos.benchmark.ping",
                    payload={"index": i},
                    source={"agent_id": "harness", "role": "benchmarker", "stratum": 50},
                )
                await bus.publish(envelope)
                try:
                    await asyncio.wait_for(received_event.wait(), timeout=2.0)
                except asyncio.TimeoutError:
                    latencies_ms.append(2000.0)
        finally:
            await bus.unsubscribe(sub_id)

        if not latencies_ms:
            return LatencyStats(0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0)

        latencies_ms.sort()
        n = len(latencies_ms)
        p50 = latencies_ms[int(n * 0.50)]
        p95 = latencies_ms[min(int(n * 0.95), n - 1)]
        p99 = latencies_ms[min(int(n * 0.99), n - 1)]
        return LatencyStats(
            p50_ms=round(p50, 4),
            p95_ms=round(p95, 4),
            p99_ms=round(p99, 4),
            min_ms=round(latencies_ms[0], 4),
            max_ms=round(latencies_ms[-1], 4),
            mean_ms=round(statistics.mean(latencies_ms), 4),
            sample_count=n,
        )

    async def benchmark_throughput(self, bus: EventBus, target_count: int = 2000) -> float:
        """Measures message publish throughput (messages per second)."""
        consumed_count = 0
        all_consumed = asyncio.Event()

        async def _count_handler(envelope: EventEnvelope) -> None:
            nonlocal consumed_count
            consumed_count += 1
            if consumed_count >= target_count:
                all_consumed.set()

        sub_id = await bus.subscribe("darkos.benchmark.throughput", _count_handler)
        start_time = time.time()
        try:
            for i in range(target_count):
                envelope = EventEnvelope(
                    topic="darkos.benchmark.throughput",
                    payload={"seq": i},
                    source={"agent_id": "harness", "role": "benchmarker", "stratum": 50},
                )
                await bus.publish(envelope)

            try:
                await asyncio.wait_for(all_consumed.wait(), timeout=10.0)
            except asyncio.TimeoutError:
                pass
        finally:
            await bus.unsubscribe(sub_id)

        elapsed = time.time() - start_time
        if elapsed <= 0:
            return 0.0
        return round(consumed_count / elapsed, 2)

    async def run_benchmark(self, name: str, bus: EventBus, message_count: int = 300) -> BenchmarkResult:
        """Runs complete latency, throughput, and memory profiling suite on an event bus."""
        mem_before = self.measure_memory_rss()
        latency = await self.benchmark_latency(bus, message_count=message_count)
        throughput = await self.benchmark_throughput(bus, target_count=message_count * 2)
        mem_after = self.measure_memory_rss()
        return BenchmarkResult(
            transport_name=name,
            latency=latency,
            throughput_msg_per_sec=throughput,
            memory_rss_mb=round(max(mem_before, mem_after), 2),
        )
