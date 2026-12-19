"""Verification test suite for In-Cluster Kubernetes Operator (darkos-operator).

Standard 01 / Standard 04 / Standard 08 / Standard 29 / Standard 31 / Standard 49:
Validates CRDs, RBAC, deployment manifests, API client watch stream,
operator daemon reconciliation, health endpoints, and CLI interface.
"""

from __future__ import annotations

import argparse
import json
import re
import threading
import time
import urllib.request
from pathlib import Path

from darkos.commands.operator_cmd import OperatorCommand
from darkos.daemon.k8s_client import K8sApiClient, K8sClientConfig, K8sWatchEvent
from darkos.daemon.k8s_controller import DarkOSOperatorReconciler
from darkos.daemon.k8s_models import DarkOSWaveTask, DarkOSWorkspace, ResourcePhase
from darkos.daemon.k8s_operator_daemon import DarkOSOperatorDaemon, OperatorConfig


REPO_ROOT = Path(__file__).resolve().parent.parent


def _parse_yaml_map(text: str) -> dict:
    """Lightweight pure-Python parser for standard Kubernetes YAML manifests."""
    result: dict = {}
    stack: list[tuple[int, dict]] = [(-1, result)]
    for raw_line in text.splitlines():
        if not raw_line.strip() or raw_line.strip().startswith("#") or raw_line.strip() == "---":
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))
        line = raw_line.strip()
        while stack and indent <= stack[-1][0]:
            stack.pop()
        current = stack[-1][1]
        if ":" in line:
            key, val = line.split(":", 1)
            key, val = key.strip(), val.strip()
            if not val:
                new_dict: dict = {}
                current[key] = new_dict
                stack.append((indent, new_dict))
            else:
                if val.isdigit():
                    current[key] = int(val)
                elif val.lower() == "true":
                    current[key] = True
                elif val.lower() == "false":
                    current[key] = False
                else:
                    current[key] = val.strip("'\"")
    return result


def test_k8s_crds_and_manifests_validity() -> None:
    """Verify CRDs, RBAC, operator deployment, and sample custom resources."""
    crds_dir = REPO_ROOT / "deploy" / "k8s" / "crds"
    ws_crd = crds_dir / "darkos_workspaces.yaml"
    wt_crd = crds_dir / "darkos_wavetasks.yaml"
    assert ws_crd.exists() and wt_crd.exists()

    ws_text = ws_crd.read_text(encoding="utf-8")
    assert "darkosworkspaces.darkos.io" in ws_text
    assert "group: darkos.io" in ws_text
    assert "kind: DarkOSWorkspace" in ws_text

    wt_text = wt_crd.read_text(encoding="utf-8")
    assert "darkoswavetasks.darkos.io" in wt_text
    assert "group: darkos.io" in wt_text
    assert "kind: DarkOSWaveTask" in wt_text

    # Verify RBAC & Operator deployment
    rbac_path = REPO_ROOT / "deploy" / "k8s" / "rbac.yaml"
    op_path = REPO_ROOT / "deploy" / "k8s" / "operator.yaml"
    assert rbac_path.exists() and op_path.exists()

    rbac_text = rbac_path.read_text(encoding="utf-8")
    assert "kind: ClusterRole" in rbac_text
    assert "kind: ServiceAccount" in rbac_text
    assert "name: darkos-operator" in rbac_text

    op_text = op_path.read_text(encoding="utf-8")
    assert "kind: Deployment" in op_text
    assert "name: darkos-operator" in op_text
    assert "image: ghcr.io/darkoperatingsystem/darkos-operator:latest" in op_text

    # Verify Samples deserialize cleanly into models
    sample_ws_path = REPO_ROOT / "deploy" / "k8s" / "sample_workspace.yaml"
    sample_wt_path = REPO_ROOT / "deploy" / "k8s" / "sample_wavetask.yaml"
    assert sample_ws_path.exists() and sample_wt_path.exists()

    sample_ws_data = _parse_yaml_map(sample_ws_path.read_text(encoding="utf-8"))
    sample_wt_data = _parse_yaml_map(sample_wt_path.read_text(encoding="utf-8"))
    ws_model = DarkOSWorkspace.from_dict(sample_ws_data)
    wt_model = DarkOSWaveTask.from_dict(sample_wt_data)
    assert ws_model.spec.domain == "autonomous-ai"
    assert wt_model.spec.task_name == "unit-test-run"


def test_k8s_api_client_and_watch_event_stream() -> None:
    """Verify K8sApiClient mock event queue, event ingestion, and status patch."""
    cfg = K8sClientConfig.detect()
    assert cfg.namespace is not None

    client = K8sApiClient(config=cfg, mock_mode=True)
    raw_ws = {
        "apiVersion": "darkos.io/v1alpha1",
        "kind": "DarkOSWorkspace",
        "metadata": {"name": "ai-ws", "namespace": "darkos-system", "generation": 1},
        "spec": {"domain": "autonomous-ai", "repositoryUri": "https://example.com/repo.git"},
        "status": {"phase": "Pending"},
    }
    client.inject_mock_event("ADDED", "DarkOSWorkspace", raw_ws)
    events = list(client.watch_events("darkosworkspaces", "darkos-system"))
    assert len(events) == 1
    assert events[0].name == "ai-ws"
    assert events[0].event_type == "ADDED"

    ok = client.patch_status("darkosworkspaces", "ai-ws", {"phase": "Ready"})
    assert ok is True
    listed = client.list_resources("darkosworkspaces")
    assert len(listed) == 1
    assert listed[0]["status"]["phase"] == "Ready"


def test_operator_daemon_reconciliation_and_execution() -> None:
    """Verify operator loop processes workspace and wavetask events with status updates."""
    client = K8sApiClient(mock_mode=True)
    raw_ws = {
        "apiVersion": "darkos.io/v1alpha1",
        "kind": "DarkOSWorkspace",
        "metadata": {"name": "agent-ws", "namespace": "darkos-system", "generation": 1},
        "spec": {"domain": "cybersecurity", "repositoryUri": "https://example.com/sec.git"},
        "status": {"phase": "Pending"},
    }
    raw_task = {
        "apiVersion": "darkos.io/v1alpha1",
        "kind": "DarkOSWaveTask",
        "metadata": {"name": "test-step", "namespace": "darkos-system", "generation": 1},
        "spec": {"taskName": "mock-check", "waveNumber": 1, "command": "echo 'ok'"},
        "status": {"phase": "Pending"},
    }
    client.inject_mock_event("ADDED", "DarkOSWorkspace", raw_ws)
    client.inject_mock_event("ADDED", "DarkOSWaveTask", raw_task)

    cfg = OperatorConfig(health_port=0, mock_mode=True, enable_exec=True, allowed_programs=("echo",))
    daemon = DarkOSOperatorDaemon(config=cfg, client=client)
    processed = daemon.reconcile_all_once()
    assert processed == 2

    # Check status patched in mock store
    ws_res = client.list_resources("darkosworkspaces")
    assert ws_res[0]["status"]["phase"] == ResourcePhase.READY.value
    task_res = client.list_resources("darkoswavetasks")
    assert task_res[0]["status"]["phase"] == ResourcePhase.SUCCEEDED.value
    assert task_res[0]["status"]["exitCode"] == 0

    status = daemon.get_status()
    assert status["workspaces_ready"] == 1
    assert status["wavetasks_succeeded"] == 1


def _wait_for_health_port(daemon: "DarkOSOperatorDaemon", timeout: float = 30.0) -> int:
    """Poll until the health server is bound. A fixed 50 ms sleep raced: HTTPServer.server_bind
    calls socket.getfqdn(), which can take seconds where reverse DNS is slow."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if daemon.actual_health_port > 0:
            return daemon.actual_health_port
        time.sleep(0.01)
    return daemon.actual_health_port


def test_operator_daemon_health_server_probes() -> None:
    """Verify HTTP health server endpoints (/healthz, /readyz, /statusz)."""
    cfg = OperatorConfig(health_port=0, mock_mode=True)
    daemon = DarkOSOperatorDaemon(config=cfg)
    t = threading.Thread(target=daemon.start, daemon=True)
    t.start()
    port = _wait_for_health_port(daemon)
    assert port > 0

    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2.0) as r:
            assert r.status == 200 and r.read().strip() == b"OK"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/readyz", timeout=2.0) as r:
            assert r.status == 200 and r.read().strip() == b"READY"

        with urllib.request.urlopen(f"http://127.0.0.1:{port}/statusz", timeout=2.0) as r:
            assert r.status == 200
            st = json.loads(r.read().decode("utf-8"))
            assert st["namespace"] == "darkos-system"
    finally:
        daemon.stop()
        t.join(timeout=1.0)


def test_operator_command_cli_execution() -> None:
    """Verify operator CLI command run and status execution."""
    cmd = OperatorCommand()
    assert cmd.name == "operator"

    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    args_run = parser.parse_args(["operator", "run", "--mock", "--once", "--health-port", "-1"])
    assert cmd.execute(args_run) == 0

    cfg = OperatorConfig(health_port=0, mock_mode=True)
    daemon = DarkOSOperatorDaemon(config=cfg)
    t = threading.Thread(target=daemon.start, daemon=True)
    t.start()
    port = _wait_for_health_port(daemon)
    assert port > 0

    try:
        args_st = parser.parse_args(["operator", "status", "--health-url", f"http://127.0.0.1:{port}", "--json"])
        assert cmd.execute(args_st) == 0
    finally:
        daemon.stop()
        t.join(timeout=1.0)


def test_standard_31_loc_budgets() -> None:
    """Assert all operator-related files adhere strictly to <= 250 LOC budget."""
    files_to_check = [
        REPO_ROOT / "src" / "darkos" / "daemon" / "k8s_client.py",
        REPO_ROOT / "src" / "darkos" / "daemon" / "k8s_operator_daemon.py",
        REPO_ROOT / "src" / "darkos" / "commands" / "operator_cmd.py",
        REPO_ROOT / "test" / "test_k8s_cluster_deployment.py",
    ]
    for file_path in files_to_check:
        lines = len(file_path.read_text(encoding="utf-8").splitlines())
        assert lines <= 250, f"{file_path.name} exceeds 250 LOC limit: {lines} lines"
