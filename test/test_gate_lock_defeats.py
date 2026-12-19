"""No path from model output or target-repo config to a weaker gate (uplift PLAN 0.4)."""

import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from darkos.control.command_policy import CommandPolicyError, parse_command
from darkos.control.dispatcher import WaveTaskExecutor
from darkos.evolve import gate_lock
from darkos.evolve.self_mod_guard import SelfModificationGuard
from darkos.isolation.cvm import CVMExecutor
from darkos.isolation.executor import SubprocessExecutor
from darkos.isolation.runtime import FactoryRuntime

REPO_ROOT = Path(__file__).resolve().parents[1]


# (a) the judge's own files
@pytest.mark.parametrize("path", [
    "src/darkos/control/roles.py",
    "src/darkos/control/dispatcher.py",
    "src/darkos/control/command_policy.py",
    "src/darkos/control/kill_switch.py",
    "src/darkos/control/boot_session.py",
    "src/darkos/isolation/executor.py",
    "src/darkos/isolation/runtime.py",
    "src/darkos/isolation/cvm.py",
    "pyproject.toml",
    "ci/ratchet-baseline.json",
    "scripts/ci_ratchet.py",
    ".importlinter",
    "ontology/normative/gate_set.json",
])
def test_dag_touching_a_gate_is_rejected(path):
    dag = SimpleNamespace(nodes={"t": SimpleNamespace(task_id="t", owned_files=[path])})
    assert SelfModificationGuard.validate_dag_for_self_mod(dag)


def test_gate_set_is_data():
    data = json.loads((REPO_ROOT / "ontology/normative/gate_set.json").read_text(encoding="utf-8"))
    assert set(data["files"]) == set(gate_lock.IMMUTABLE_GATE_FILES)
    assert all((REPO_ROOT / f).is_file() for f in data["files"])


@pytest.mark.parametrize("body", [None, "{", '{"files": []}', '{"files": "x"}'])
def test_unusable_gate_set_fails_closed(tmp_path, body):
    path = tmp_path / "gate_set.json"
    if body is not None:
        path.write_text(body)
    with pytest.raises(gate_lock.GateLockViolationError):
        gate_lock.load_gate_set(path)


# (b) flags that swap the verifier
@pytest.mark.parametrize("raw", [
    "pytest -p evil_plugin", "pytest -pevil_plugin", "pytest -qp evil_plugin",
    "pytest -c other.ini", "pytest -cother.ini", "pytest -o addopts=--co",
    "pytest --override-ini=addopts=-x", "pytest --override-in addopts=-x",
    "pytest --rootdir=/x", "pytest --confcutdir /x", "pytest --config-file=x.ini",
    "pytest @args.txt",
])
def test_untrusted_pytest_flags_are_rejected(raw):
    with pytest.raises(CommandPolicyError):
        parse_command(raw)


@pytest.mark.parametrize("raw", [
    "pytest -q --co", "pytest -p no:cacheprovider", "pytest -pno:randomly",
    "pytest -k pc", "pytest -kpc", "pytest -m 'not live' --cov=x test/",
])
def test_ordinary_pytest_flags_are_allowed(raw):
    assert parse_command(raw)


# (c) target-repo config cannot select host execution
def test_repo_config_cannot_select_host_executor(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning/factory.config.json").write_text(json.dumps({"isolation": {"executor": "host"}}))
    assert not isinstance(FactoryRuntime(target_dir=tmp_path).executor, SubprocessExecutor)


# (d) a gated command cannot reach the host by faking a launch failure
@pytest.mark.parametrize("image_present, falls_back", [(True, False), (False, True)])
def test_only_the_host_side_probe_allows_fallback(tmp_path, image_present, falls_back):
    fallback = MagicMock()
    proc = MagicMock(returncode=125)
    proc.communicate.return_value = ("", "docker: error: Cannot connect to the Docker daemon")
    with patch.object(CVMExecutor, "_image_present", return_value=image_present), \
            patch.object(subprocess, "Popen", return_value=proc):
        executor = CVMExecutor(container_runtime="docker", fallback_on_error=True, fallback_executor=fallback)
        executor.run_command("x", tmp_path)
    assert fallback.run_command.called is falls_back


@pytest.mark.parametrize("outcome, present", [
    (SimpleNamespace(returncode=0), True), (SimpleNamespace(returncode=1), False),
    (FileNotFoundError(), False), (subprocess.TimeoutExpired("docker", 20), True),
])
def test_image_probe(outcome, present):
    kwargs = {"side_effect": outcome} if isinstance(outcome, BaseException) else {"return_value": outcome}
    with patch.object(subprocess, "run", **kwargs):
        assert CVMExecutor(container_runtime="docker")._image_present() is present


# (e) DarkLang sandbox directives
def _run(tmp_path, sandbox, step_sandbox=None, executor=None):
    ast = {
        "intent": {"name": "i", "targets": {"repos": ["local"]}},
        "workflows": [{"name": "w", "phases": [{
            "name": "p", "wave": 0, "sandbox": sandbox,
            "steps": [{"name": "s", "sandbox": step_sandbox, "operations": [{"type": "Exec", "payload": "echo hi"}]}],
        }]}],
    }
    bridge = MagicMock()
    bridge.is_available.return_value = True
    bridge.check.return_value = (True, {})
    bridge.inspect.return_value = ast
    with patch("darkos.control.dispatcher.ExecutorFactory.get_executor", return_value=executor) as factory:
        report = WaveTaskExecutor(ecosystem_root=tmp_path).dispatch_darklang_manifest(tmp_path / "m.dark", bridge=bridge)
    return report, factory


def test_cvm_offline_directive_runs_in_an_offline_container(tmp_path):
    executor = MagicMock()
    executor.run_command.return_value = {"exit_code": 0, "stdout": "boxed", "stderr": ""}
    report, factory = _run(tmp_path, {"isolation": "cvm", "network": "offline"}, executor=executor)
    assert report.results[0].stdout == "boxed"
    assert factory.call_args.kwargs["kind"] == "cvm" and factory.call_args.kwargs["offline"] is True


def test_step_sandbox_overrides_phase_sandbox(tmp_path):
    executor = MagicMock()
    executor.run_command.return_value = {"exit_code": 0, "stdout": "", "stderr": ""}
    _report, factory = _run(
        tmp_path, {"isolation": "cvm", "network": "offline"},
        step_sandbox={"isolation": "cvm", "network": "online"}, executor=executor,
    )
    assert factory.call_args.kwargs["offline"] is False


@pytest.mark.parametrize("sandbox", [{"isolation": "host", "network": "offline"}, {"isolation": "kvm"},
                                     {"isolation": "jail"}])
def test_directive_that_cannot_be_honoured_fails_closed(tmp_path, monkeypatch, sandbox):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    report, _factory = _run(tmp_path, sandbox)
    assert report.failed_count == 1 and not report.results[0].stdout


# autonomous mode takes the verification command only from the locked manifest
def test_spec_to_ship_without_a_tty_rejects_test_cmd(tmp_path, capsys, monkeypatch):
    from darkos.cli import main

    monkeypatch.setattr("sys.stdin.isatty", lambda: False)
    code = main(["boot", "--spec-to-ship", "--test-cmd", "true", "--mock", "-t", str(tmp_path)])
    assert code == 2
    assert "--test-cmd" in capsys.readouterr().out
