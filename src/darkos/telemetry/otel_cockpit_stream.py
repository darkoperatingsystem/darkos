"""Real-time telemetry aggregator and streaming provider for Cockpit interfaces."""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from typing import Any, Iterator, Optional

from .otel_metrics import (
    Counter,
    Gauge,
    Histogram,
    MetricsRegistry,
    get_metrics_registry,
)


@dataclass(frozen=True)
class CockpitTelemetrySnapshot:
    """Consolidated telemetry snapshot for real-time factory cockpit rendering."""

    timestamp: float
    waves_dispatched: int
    tasks_completed: int
    tasks_failed: int
    active_workers: int
    raft_term: int
    is_leader: bool
    avg_task_duration_ms: float
    total_task_count: int

    def to_dict(self) -> dict[str, Any]:
        """Convert snapshot to dictionary."""
        return asdict(self)


class CockpitTelemetryAggregator:
    """Aggregates metrics registry values into cockpit snapshots and streams."""

    def __init__(self, registry: Optional[MetricsRegistry] = None) -> None:
        self.registry = registry or get_metrics_registry()

    def get_snapshot(self) -> CockpitTelemetrySnapshot:
        """Compute consolidated snapshot from current metrics registry instruments."""
        waves_cnt = self._get_counter_sum("darkos_waves_dispatched_total")
        tasks_completed = self._get_counter_by_label("darkos_wave_tasks_total", "status", "completed")
        tasks_failed = self._get_counter_by_label("darkos_wave_tasks_total", "status", "failed")

        active_workers = int(self._get_gauge_value("darkos_swarm_active_workers"))
        raft_term = int(self._get_gauge_value("darkos_raft_term"))
        is_leader = bool(self._get_gauge_value("darkos_raft_is_leader") > 0.5)

        avg_lat_ms, total_tasks = self._get_histogram_stats("darkos_task_execution_duration_seconds")

        return CockpitTelemetrySnapshot(
            timestamp=round(time.time(), 3),
            waves_dispatched=int(waves_cnt),
            tasks_completed=int(tasks_completed),
            tasks_failed=int(tasks_failed),
            active_workers=active_workers,
            raft_term=raft_term,
            is_leader=is_leader,
            avg_task_duration_ms=round(avg_lat_ms, 2),
            total_task_count=total_tasks,
        )

    def format_cockpit_line(self) -> str:
        """Render a single concise ANSI status line for cockpit footer."""
        s = self.get_snapshot()
        role = "Leader" if s.is_leader else "Follower"
        return (
            f"[TELEMETRY] Waves: {s.waves_dispatched} | "
            f"Tasks: {s.tasks_completed} ok, {s.tasks_failed} err | "
            f"Workers: {s.active_workers} | "
            f"Raft: T={s.raft_term} ({role}) | "
            f"Latency: {s.avg_task_duration_ms}ms"
        )

    def stream_events(
        self, interval_seconds: float = 1.0, max_events: Optional[int] = None
    ) -> Iterator[str]:
        """Yield server-sent events (SSE) formatted strings."""
        count = 0
        while max_events is None or count < max_events:
            snap = self.get_snapshot()
            data = json.dumps(snap.to_dict())
            yield f"data: {data}\n\n"
            count += 1
            if max_events is not None and count >= max_events:
                break
            time.sleep(interval_seconds)

    def _get_counter_sum(self, name: str) -> float:
        m = self.registry.get_metric(name)
        if isinstance(m, Counter):
            return sum(m.get_all().values())
        return 0.0

    def _get_counter_by_label(self, name: str, label_key: str, label_val: str) -> float:
        m = self.registry.get_metric(name)
        if isinstance(m, Counter):
            total = 0.0
            for labels, val in m.get_all().items():
                if any(k == label_key and v == label_val for k, v in labels):
                    total += val
            return total
        return 0.0

    def _get_gauge_value(self, name: str) -> float:
        m = self.registry.get_metric(name)
        if isinstance(m, Gauge):
            vals = list(m.get_all().values())
            return vals[0] if vals else 0.0
        return 0.0

    def _get_histogram_stats(self, name: str) -> tuple[float, int]:
        m = self.registry.get_metric(name)
        if isinstance(m, Histogram):
            total_sum = 0.0
            total_count = 0
            for data in m.get_all().values():
                total_sum += data["sum"]
                total_count += data["count"]
            avg_ms = (total_sum / total_count * 1000.0) if total_count > 0 else 0.0
            return avg_ms, total_count
        return 0.0, 0
