"""Command-execution policy tests for darkos-operator (docs/ARCHITECTURE_REVIEW.md P0.1)."""

import argparse
import subprocess
from pathlib import Path

from darkos.commands import operator_cmd
from darkos.commands.operator_cmd import OperatorCommand
from darkos.daemon.k8s_client import K8sApiClient
from darkos.daemon.k8s_models import ResourcePhase
from darkos.daemon.k8s_operator_daemon import (
    DEFAULT_OPERATOR_PROGRAMS,
    EXEC_REFUSED_EXIT_CODE,
    DarkOSOperatorDaemon,
    OperatorConfig,
)


def _daemon(**cfg) -> DarkOSOperatorDaemon:
    return DarkOSOperatorDaemon(config=OperatorConfig(health_port=0, mock_mode=True, **cfg))


def test_exec_disabled_by_default():
    assert OperatorConfig().enable_exec is False
    assert OperatorConfig().allowed_programs == DEFAULT_OPERATOR_PROGRAMS == ("pytest",)


def test_disabled_exec_never_spawns_a_process(monkeypatch):
    def _boom(*_a, **_k):
        raise AssertionError("subprocess.run must not be called when exec is disabled")

    monkeypatch.setattr(subprocess, "run", _boom)
    assert _daemon()._execute_task_command("pytest -q") == EXEC_REFUSED_EXIT_CODE


def test_disallowed_program_refused():
    assert _daemon(enable_exec=True)._execute_task_command("echo hi") == EXEC_REFUSED_EXIT_CODE


def test_allowed_program_runs():
    assert _daemon(enable_exec=True, allowed_programs=("echo",))._execute_task_command("echo hi") == 0


def test_command_substitution_refused(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    daemon = _daemon(enable_exec=True, allowed_programs=("echo",))
    assert daemon._execute_task_command("echo $(touch pwned)") == EXEC_REFUSED_EXIT_CODE
    assert not (tmp_path / "pwned").exists()


def test_semicolon_is_not_interpreted(tmp_path: Path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    daemon = _daemon(enable_exec=True, allowed_programs=("echo",))
    assert daemon._execute_task_command("echo hi; touch pwned") == 0
    assert not (tmp_path / "pwned").exists()


def test_refused_task_is_recorded_as_failed_with_126():
    client = K8sApiClient(mock_mode=True)
    client.inject_mock_event("ADDED", "DarkOSWaveTask", {
        "apiVersion": "darkos.io/v1alpha1",
        "kind": "DarkOSWaveTask",
        "metadata": {"name": "t1", "namespace": "darkos-system", "generation": 1},
        "spec": {"taskName": "t1", "waveNumber": 1, "command": "pytest -q"},
        "status": {"phase": "Pending"},
    })
    daemon = DarkOSOperatorDaemon(config=OperatorConfig(health_port=0, mock_mode=True), client=client)
    daemon.reconcile_all_once()
    status = client.list_resources("darkoswavetasks")[0]["status"]
    assert status["phase"] == ResourcePhase.FAILED.value
    assert status["exitCode"] == EXEC_REFUSED_EXIT_CODE


def test_cli_run_passes_exec_flags_to_config(monkeypatch):
    captured = {}

    class FakeDaemon:
        def __init__(self, config):
            captured["config"] = config

        def start(self, once=False):
            captured["once"] = once

    monkeypatch.setattr(operator_cmd, "DarkOSOperatorDaemon", FakeDaemon)
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    cmd = OperatorCommand()
    cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    args = parser.parse_args(["operator", "run", "--mock", "--once", "--enable-exec",
                              "--allow-program", "echo", "--allow-program", "pytest"])
    assert cmd.execute(args) == 0
    assert captured["config"].enable_exec is True
    assert captured["config"].allowed_programs == ("echo", "pytest")

    args_default = parser.parse_args(["operator", "run", "--mock", "--once"])
    assert cmd.execute(args_default) == 0
    assert captured["config"].enable_exec is False
    assert captured["config"].allowed_programs == DEFAULT_OPERATOR_PROGRAMS
