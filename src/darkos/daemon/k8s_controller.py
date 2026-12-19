"""Kubernetes Custom Controller and CRD Reconciler for DarkOS.

Standard 01 / Standard 05 / Standard 31 / Standard 49:
Pure Python, in-process event reconciler, anti-spinning guarantees,
deterministic phase transitions.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable, Dict, Optional

from darkos.daemon.k8s_models import (
    DarkOSWaveTask,
    DarkOSWorkspace,
    ResourcePhase,
)


class DarkOSOperatorReconciler:
    """In-process Kubernetes operator reconciler for DarkOS resources."""

    def __init__(self) -> None:
        self.workspaces: Dict[str, DarkOSWorkspace] = {}
        self.wavetasks: Dict[str, DarkOSWaveTask] = {}
        self.reconciliation_count: int = 0

    def reconcile_workspace(self, workspace: DarkOSWorkspace) -> DarkOSWorkspace:
        """Reconcile DarkOSWorkspace desired state into observed status."""
        self.reconciliation_count += 1
        meta = workspace.metadata
        spec = workspace.spec
        status = workspace.status

        # Anti-spinning: do not re-reconcile terminal / ready resources with matching generation
        if status.phase == ResourcePhase.READY and status.observed_generation == meta.generation:
            return workspace

        # Transition Pending -> Provisioning -> Ready
        if status.phase == ResourcePhase.PENDING:
            status.phase = ResourcePhase.PROVISIONING
            status.message = f"Provisioning workspace repository {spec.repository_uri}"

        # Complete provisioning to Ready
        status.phase = ResourcePhase.READY
        status.observed_generation = meta.generation
        status.last_sync_time = datetime.now(timezone.utc).isoformat()
        status.message = f"Workspace operational on domain '{spec.domain}' (Tier {spec.topology_tier})"

        key = f"{meta.namespace}/{meta.name}"
        self.workspaces[key] = workspace
        return workspace

    def reconcile_wavetask(
        self,
        wavetask: DarkOSWaveTask,
        executor_fn: Optional[Callable[[str], int]] = None,
    ) -> DarkOSWaveTask:
        """Reconcile DarkOSWaveTask execution and record terminal status."""
        self.reconciliation_count += 1
        meta = wavetask.metadata
        spec = wavetask.spec
        status = wavetask.status

        # Anti-spinning: do not re-run terminal tasks with matching generation
        if status.phase in (ResourcePhase.SUCCEEDED, ResourcePhase.FAILED):
            if status.observed_generation == meta.generation:
                return wavetask

        t0 = time.time()
        start_iso = datetime.now(timezone.utc).isoformat()
        status.phase = ResourcePhase.RUNNING
        status.start_time = start_iso
        status.message = f"Executing wave task '{spec.task_name}' (Wave {spec.wave_number})"

        exit_code = 0
        if executor_fn is not None:
            try:
                exit_code = executor_fn(spec.command)
            except Exception as e:
                exit_code = 1
                status.message = f"Execution exception: {e}"

        duration = time.time() - t0
        status.duration_seconds = round(duration, 3)
        status.completion_time = datetime.now(timezone.utc).isoformat()
        status.exit_code = exit_code
        status.observed_generation = meta.generation

        if exit_code == 0:
            status.phase = ResourcePhase.SUCCEEDED
            status.message = f"Wave task '{spec.task_name}' succeeded"
        else:
            status.phase = ResourcePhase.FAILED
            status.message = f"Wave task '{spec.task_name}' failed with exit code {exit_code}"

        key = f"{meta.namespace}/{meta.name}"
        self.wavetasks[key] = wavetask
        return wavetask

    def get_summary(self) -> Dict[str, Any]:
        """Return operational summary of active custom resources."""
        return {
            "reconciliation_count": self.reconciliation_count,
            "workspaces_total": len(self.workspaces),
            "workspaces_ready": sum(
                1 for w in self.workspaces.values() if w.status.phase == ResourcePhase.READY
            ),
            "wavetasks_total": len(self.wavetasks),
            "wavetasks_succeeded": sum(
                1 for t in self.wavetasks.values() if t.status.phase == ResourcePhase.SUCCEEDED
            ),
            "wavetasks_failed": sum(
                1 for t in self.wavetasks.values() if t.status.phase == ResourcePhase.FAILED
            ),
        }
