"""Unit and integration test suite for Kubernetes CRDs, operator reconciler, and health server.

Standard 01 / Standard 05 / Standard 31 / Standard 49 compliance.
"""

import json
import urllib.error
import urllib.request
import pytest

from darkos.daemon.health import DaemonHealthServer
from darkos.daemon.k8s_controller import DarkOSOperatorReconciler
from darkos.daemon.k8s_models import (
    DarkOSWaveTask,
    DarkOSWorkspace,
    ObjectMeta,
    ResourcePhase,
    WaveTaskSpec,
    WorkspaceSpec,
)


def test_workspace_model_validation_and_serialization() -> None:
    """Verify Workspace model validation and JSON serialization roundtrip."""
    meta = ObjectMeta(name="core-factory", namespace="darkos-system", generation=2)
    spec = WorkspaceSpec(
        domain="autonomous-ai",
        repository_uri="https://github.com/bsommers/factory_instructions.git",
        topology_tier=30,
        branch="main",
        sandbox_isolation="cvm",
    )
    ws = DarkOSWorkspace(metadata=meta, spec=spec)
    d = ws.to_dict()
    assert d["apiVersion"] == "darkos.io/v1alpha1"
    assert d["metadata"]["name"] == "core-factory"

    restored = DarkOSWorkspace.from_dict(d)
    assert restored.metadata.name == "core-factory"
    assert restored.spec.domain == "autonomous-ai"

    with pytest.raises(ValueError, match="Invalid domain"):
        WorkspaceSpec(domain="invalid-domain", repository_uri="https://example.com")

    with pytest.raises(ValueError, match="Invalid isolation"):
        WorkspaceSpec(domain="cybersecurity", repository_uri="https://example.com", sandbox_isolation="unsupported")


def test_wavetask_model_validation_and_serialization() -> None:
    """Verify WaveTask model validation and serialization roundtrip."""
    meta = ObjectMeta(name="wave-task-1")
    spec = WaveTaskSpec(task_name="build-cvm", wave_number=1, command="darkos image build")
    task = DarkOSWaveTask(metadata=meta, spec=spec)
    d = task.to_dict()
    assert d["spec"]["taskName"] == "build-cvm"

    restored = DarkOSWaveTask.from_dict(d)
    assert restored.spec.task_name == "build-cvm"

    with pytest.raises(ValueError, match="wave_number must be >= 1"):
        WaveTaskSpec(task_name="t", wave_number=0, command="echo 1")


def test_operator_reconciler_workspace_lifecycle() -> None:
    """Verify reconciler transitions workspace from Pending to Ready with anti-spinning."""
    reconciler = DarkOSOperatorReconciler()
    ws = DarkOSWorkspace(
        metadata=ObjectMeta(name="test-ws", generation=1),
        spec=WorkspaceSpec(domain="software-engineering", repository_uri="test/repo"),
    )
    assert ws.status.phase == ResourcePhase.PENDING

    reconciled = reconciler.reconcile_workspace(ws)
    assert reconciled.status.phase == ResourcePhase.READY
    assert reconciled.status.observed_generation == 1
    assert reconciled.status.last_sync_time is not None

    # Anti-spinning: identical generation skips re-reconciling
    prev_sync = reconciled.status.last_sync_time
    second_pass = reconciler.reconcile_workspace(reconciled)
    assert second_pass.status.last_sync_time == prev_sync


def test_operator_reconciler_wavetask_execution() -> None:
    """Verify wave task execution lifecycle across success and failure outcomes."""
    reconciler = DarkOSOperatorReconciler()

    # Success task
    task_ok = DarkOSWaveTask(
        metadata=ObjectMeta(name="task-ok", generation=1),
        spec=WaveTaskSpec(task_name="unit-tests", wave_number=1, command="pytest test/"),
    )
    res_ok = reconciler.reconcile_wavetask(task_ok, executor_fn=lambda _cmd: 0)
    assert res_ok.status.phase == ResourcePhase.SUCCEEDED
    assert res_ok.status.exit_code == 0
    assert res_ok.status.duration_seconds is not None

    # Failed task
    task_fail = DarkOSWaveTask(
        metadata=ObjectMeta(name="task-fail", generation=1),
        spec=WaveTaskSpec(task_name="broken-build", wave_number=2, command="make fail"),
    )
    res_fail = reconciler.reconcile_wavetask(task_fail, executor_fn=lambda _cmd: 2)
    assert res_fail.status.phase == ResourcePhase.FAILED
    assert res_fail.status.exit_code == 2

    summary = reconciler.get_summary()
    assert summary["wavetasks_total"] == 2
    assert summary["wavetasks_succeeded"] == 1
    assert summary["wavetasks_failed"] == 1


def test_daemon_health_server_probes() -> None:
    """Verify in-process HTTP health probe server for /healthz, /readyz, and /statusz."""
    is_ready = True
    server = DaemonHealthServer(
        host="127.0.0.1",
        port=18080,
        ready_fn=lambda: is_ready,
        status_fn=lambda: {"mode": "test", "active": True},
    )
    server.start()

    try:
        # Liveness probe
        with urllib.request.urlopen("http://127.0.0.1:18080/healthz", timeout=2.0) as resp:
            assert resp.status == 200
            assert resp.read().strip() == b"OK"

        # Readiness probe (ready)
        with urllib.request.urlopen("http://127.0.0.1:18080/readyz", timeout=2.0) as resp:
            assert resp.status == 200
            assert resp.read().strip() == b"READY"

        # Readiness probe (not ready)
        is_ready = False
        with pytest.raises(urllib.error.HTTPError) as exc_info:
            urllib.request.urlopen("http://127.0.0.1:18080/readyz", timeout=2.0)
        assert exc_info.value.code == 503

        # Status probe
        with urllib.request.urlopen("http://127.0.0.1:18080/statusz", timeout=2.0) as resp:
            assert resp.status == 200
            data = json.loads(resp.read().decode("utf-8"))
            assert data["mode"] == "test"
            assert data["active"] is True
    finally:
        server.stop()
