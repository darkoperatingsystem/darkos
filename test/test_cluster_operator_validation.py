"""Integration and validation test suite for ClusterOperatorValidator and daemon validate CLI.

Standard 01 / Standard 04 / Standard 08 / Standard 29 / Standard 31 / Standard 49:
Validates daemon supervision, K8s CRD reconciler, health probes, Prometheus metrics,
and fault recovery.
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any

from darkos.commands.daemon import DaemonCommand
from darkos.validation.cluster_validator import ClusterOperatorValidator


def test_daemon_supervision_validation(tmp_path: Path) -> None:
    """Validate in-process daemon startup, PID locking, and UDS IPC ping."""
    validator = ClusterOperatorValidator(timeout_sec=3.0)
    res = validator.validate_daemon_supervision(tmp_path / "daemon_run")

    assert res["status"] == "passed"
    assert res["pid_acquired"] is True
    assert res["socket_verified"] is True
    assert res["ping_rtt_ms"] >= 0.0


def test_k8s_operator_validation() -> None:
    """Validate K8s custom resource reconciler and anti-spinning invariants."""
    validator = ClusterOperatorValidator()
    res = validator.validate_k8s_operator()

    assert res["status"] == "passed"
    assert res["workspaces_ready"] == 1
    assert res["tasks_succeeded"] == 1
    assert res["tasks_failed"] == 1
    assert res["reconciliations"] >= 3
    assert res["latency_ms"] < 500.0


def test_telemetry_and_health_validation() -> None:
    """Validate health probe endpoint, Prometheus text format, and SSE stream."""
    validator = ClusterOperatorValidator()
    res = validator.validate_telemetry_and_health()

    assert res["status"] == "passed"
    assert res["healthz_code"] == 200
    assert res["healthz_ok"] is True
    assert res["prom_bytes"] > 0
    assert res["sse_events_count"] == 2
    assert "[TELEMETRY]" in res["cockpit_line"]


def test_fault_recovery_validation(tmp_path: Path) -> None:
    """Validate socket fault injection, client error detection, and restart recovery."""
    validator = ClusterOperatorValidator(timeout_sec=3.0)
    res = validator.validate_fault_recovery(tmp_path / "fault_run")

    assert res["status"] == "passed"
    assert res["disconnected_error_caught"] is True
    assert res["reconnect_rtt_ms"] >= 0.0


def test_validate_all_end_to_end(tmp_path: Path) -> None:
    """Validate full cluster operator validator end-to-end report."""
    validator = ClusterOperatorValidator(timeout_sec=3.0)
    res = validator.validate_all(run_dir=tmp_path / "cluster_run")

    assert res["all_passed"] is True
    assert res["duration_ms"] > 0.0
    assert res["daemon"]["status"] == "passed"
    assert res["k8s_operator"]["status"] == "passed"
    assert res["telemetry"]["status"] == "passed"
    assert res["fault_recovery"]["status"] == "passed"


def test_daemon_validate_cli(tmp_path: Path, capsys: Any) -> None:
    """Validate darkos daemon validate CLI subcommand execution."""
    cmd = DaemonCommand()
    args = argparse.Namespace(
        daemon_action="validate",
        run_dir=str(tmp_path / "cli_run"),
        json=True,
    )
    rc = cmd.execute(args)
    assert rc == 0

    captured = capsys.readouterr()
    assert '"all_passed": true' in captured.out


def test_complexity_budget_compliance() -> None:
    """Assert all touched files strictly comply with Standard 31 (<= 250 LOC)."""
    src_file = Path("src/darkos/validation/cluster_validator.py")
    test_file = Path("test/test_cluster_operator_validation.py")
    daemon_file = Path("src/darkos/commands/daemon.py")

    for f in (src_file, test_file, daemon_file):
        lines = len(f.read_text(encoding="utf-8").splitlines())
        assert lines <= 250, f"File {f} exceeds 250 LOC ({lines} lines)"
