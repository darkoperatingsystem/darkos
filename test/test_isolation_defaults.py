"""G4: real isolation defaults (offline by default; repo config cannot weaken isolation)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from darkos.isolation.cvm import CVMExecutor
from darkos.isolation.executor import ExecutorFactory, SubprocessExecutor
from darkos.isolation.runtime import FactoryRuntime


def _cfg(tmp_path: Path, iso: dict) -> None:
    p = tmp_path / "planning" / "factory.config.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"isolation": iso}), encoding="utf-8")


def test_cvm_default_offline():
    assert CVMExecutor().offline is True


def test_factory_default_offline():
    assert ExecutorFactory.get_executor(kind="docker").offline is True


def test_runtime_default_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    assert FactoryRuntime(tmp_path).executor.offline is True


def test_repo_config_cannot_enable_network(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    _cfg(tmp_path, {"offline": False})
    assert FactoryRuntime(tmp_path).executor.offline is True


def test_explicit_opt_in_enables_network(tmp_path):
    assert FactoryRuntime(tmp_path, offline=False).executor.offline is False


@pytest.mark.parametrize("kind", ["subprocess", "host", "local"])
def test_repo_config_cannot_select_host_exec(tmp_path, monkeypatch, kind):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    _cfg(tmp_path, {"executor": kind})
    ex = FactoryRuntime(tmp_path).executor
    assert not isinstance(ex, SubprocessExecutor)
    assert isinstance(ex, CVMExecutor)


def test_repo_config_cannot_weaken_container_hardening(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    _cfg(tmp_path, {"read_only_root": False, "upstream_protection": False})
    ex = FactoryRuntime(tmp_path).executor
    assert ex.read_only is True
    assert ex.upstream_protection is True


def test_host_exec_via_trusted_cli_arg_or_env(tmp_path, monkeypatch):
    monkeypatch.delenv("DARKOS_ALLOW_HOST_EXEC", raising=False)
    _cfg(tmp_path, {"executor": "subprocess"})
    assert isinstance(FactoryRuntime(tmp_path, executor_kind="subprocess").executor, SubprocessExecutor)
    assert isinstance(FactoryRuntime(tmp_path, allow_host=True).executor, SubprocessExecutor)
    monkeypatch.setenv("DARKOS_ALLOW_HOST_EXEC", "1")
    assert isinstance(FactoryRuntime(tmp_path).executor, SubprocessExecutor)


def test_boot_cli_defaults_offline_and_allow_network_flag():
    import argparse
    from darkos.commands.boot import BootCommand

    root = argparse.ArgumentParser()
    sp = root.add_subparsers(dest="command")
    BootCommand().register_parser(sp, argparse.ArgumentParser(add_help=False))
    assert getattr(root.parse_args(["boot"]), "allow_network", None) is False
    assert root.parse_args(["boot", "--allow-network"]).allow_network is True


def test_init_template_config_is_offline(tmp_path):
    import inspect
    from darkos.control import init as init_mod

    assert '"offline": False' not in inspect.getsource(init_mod)


def test_image_build_dry_run_targets_in_tree_dockerfile():
    res = __import__("darkos.control.image", fromlist=["x"]).CVMImageBuilder.build_image(dry_run=True)
    assert res.success and res.dockerfile.name == "Dockerfile.cvm" and res.dockerfile.parent.name == "docker"
    assert "darkos/cvm:latest" in res.command


def _docker_ok() -> bool:
    if not shutil.which("docker"):
        return False
    return subprocess.run(["docker", "info"], capture_output=True).returncode == 0


@pytest.mark.skipif(not _docker_ok(), reason="docker unavailable")
def test_docker_image_build_and_offline_run(tmp_path):
    from darkos.control.image import CVMImageBuilder

    df = tmp_path / "Dockerfile"
    df.write_text("FROM alpine:3.20\n" if _has("alpine:3.20") else "FROM node:24-alpine\n", encoding="utf-8")
    tag = "darkos/cvm-test:g4"
    res = CVMImageBuilder.build_image(tag=tag, dockerfile=df, context_dir=tmp_path)
    assert res.success, res.error
    try:
        out = subprocess.run(
            ["docker", "run", "--rm", "--network", "none", tag, "sh", "-c", "ls /sys/class/net"],
            capture_output=True, text=True,
        )
        assert out.stdout.split() == ["lo"]
    finally:
        subprocess.run(["docker", "rmi", "-f", tag], capture_output=True)


def _has(img: str) -> bool:
    return subprocess.run(["docker", "image", "inspect", img], capture_output=True).returncode == 0
