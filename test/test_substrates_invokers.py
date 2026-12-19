"""P1.1: darkos.substrates invokers, explicit build command, and removal of in-process foreign imports."""

import ast
import logging
import os
from pathlib import Path
import stat
import sys
from typing import Any, List

import pytest

from darkos.control import command_policy
from darkos.control.bil_bridge import BilLogicBridge
from darkos.control.mad_router import MadRouterBridge
from darkos.control.mgtls_pki import get_mgtls_binary
from darkos.control.substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole
from darkos.substrates.errors import SubstrateUnavailable
from darkos.substrates.invokers import ChildPythonInvoker, ProcessInvoker

SRC = Path(__file__).resolve().parents[1] / "src" / "darkos"


@pytest.fixture(autouse=True)
def _private_dirs(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("DARKOS_KEYSTORE_DIR", str(tmp_path / "keys"))


def _pkg(tmp_path: Path, body: str, name: str = "fixmod") -> Path:
    src = tmp_path / "pysrc"
    src.mkdir(exist_ok=True)
    (src / f"{name}.py").write_text(body)
    return src


def _exe(path: Path, body: str = "#!/bin/sh\necho '{\"ok\": true}'\n") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)  # umask 002 would make it group-writable (untrusted)
    path.write_text(body)
    path.chmod(0o700)
    return path


def _provider(tmp_path: Path, role: str, pid: str, **kw: Any) -> SubstrateProvider:
    root = tmp_path / pid
    root.mkdir(exist_ok=True)
    return SubstrateProvider(provider_id=pid, role_iri=role, root_path=root, **kw)


# --- ChildPythonInvoker ------------------------------------------------------

def test_child_python_isolated_and_secret_free(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_SECRET_TOKEN", "hunter2")
    src = _pkg(tmp_path, "import os, sys\ndef probe(x):\n    return {'x': x, 'iso': sys.flags.isolated, 'env': sorted(os.environ)}\n")
    before = list(sys.path)
    out = ChildPythonInvoker(src).call("fixmod", "probe", {"x": 7})
    assert sys.path == before and "fixmod" not in sys.modules
    assert out["x"] == 7 and out["iso"] == 1
    assert "DARKOS_SECRET_TOKEN" not in out["env"] and "HOME" not in out["env"]


def test_child_python_nonzero_exit_raises_and_logs(tmp_path, caplog):
    src = _pkg(tmp_path, "def boom(**kw):\n    raise RuntimeError('kaput')\n")
    with caplog.at_level(logging.WARNING):
        with pytest.raises(SubstrateUnavailable):
            ChildPythonInvoker(src).call("fixmod", "boom", {})
    assert any("fixmod" in r.getMessage() or "kaput" in r.getMessage() for r in caplog.records)


def test_child_python_rejects_bad_module_name_and_bad_json(tmp_path):
    src = _pkg(tmp_path, "import os\ndef f(**kw):\n    print('not json', flush=True)\n    os._exit(0)\n")
    with pytest.raises(SubstrateUnavailable):
        ChildPythonInvoker(src).call("os; import evil", "f", {})
    with pytest.raises(SubstrateUnavailable):
        ChildPythonInvoker(src).call("fixmod", "f", {})
    with pytest.raises(SubstrateUnavailable):
        ChildPythonInvoker(tmp_path / "missing").call("fixmod", "f", {})


# --- ProcessInvoker ----------------------------------------------------------

def test_process_invoker_refuses_untrusted_binary(tmp_path, caplog):
    exe = _exe(tmp_path / "bin" / "tool")
    exe.chmod(0o770)  # group-writable: replaceable by others
    with caplog.at_level(logging.WARNING), pytest.raises(SubstrateUnavailable):
        ProcessInvoker(exe).run(["x"])
    assert caplog.records
    with pytest.raises(SubstrateUnavailable):
        ProcessInvoker(tmp_path / "nope").run([])


def test_process_invoker_runs_trusted_binary_with_minimal_env(tmp_path, monkeypatch):
    monkeypatch.setenv("DARKOS_SECRET_TOKEN", "hunter2")
    exe = _exe(tmp_path / "bin" / "tool", "#!/bin/sh\nenv\n")
    rc, out, _ = ProcessInvoker(exe).run([])
    assert rc == 0 and "DARKOS_SECRET_TOKEN" not in out and "PYTHONDONTWRITEBYTECODE=1" in out


def test_run_argv_env_is_explicit_not_overlaid(monkeypatch):
    monkeypatch.setenv("DARKOS_SECRET_TOKEN", "hunter2")
    rc, out, _ = command_policy.run_argv(["/usr/bin/env"], env={"ONLY": "1"})
    assert rc == 0 and out.strip() == "ONLY=1"
    rc, out, _ = command_policy.run_argv(["/usr/bin/env"], extra_env={"X": "1"})
    assert "DARKOS_SECRET_TOKEN=hunter2" in out  # legacy behaviour unchanged when env is None


# --- Lookup never builds; only the substrate command does ---------------------

def _no_subprocess(monkeypatch: pytest.MonkeyPatch) -> List[Any]:
    import subprocess

    calls: List[Any] = []

    def fail(*a: Any, **k: Any) -> Any:
        calls.append(a)
        pytest.fail(f"lookup spawned a process: {a}")

    monkeypatch.setattr(subprocess, "run", fail)
    monkeypatch.setattr(command_policy, "run_argv", fail)
    return calls


def test_lookup_never_invokes_cargo_or_go(tmp_path, monkeypatch):
    reg = SubstrateRegistry()
    bil = _provider(tmp_path, SubstrateRole.FORMAL_LOGIC_VERIFIER, "bil", metadata={"trusted_root": True})
    pki = _provider(tmp_path, SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, "mgtls", metadata={"trusted_root": True})
    (bil.root_path / "Cargo.toml").write_text("[package]\n")
    (pki.root_path / "go.mod").write_text("module m\n")
    reg.register(bil)
    reg.register(pki)
    _no_subprocess(monkeypatch)
    assert BilLogicBridge.get_bil_binary(registry=reg) is None
    assert get_mgtls_binary(registry=reg) is None
    assert BilLogicBridge.get_status(registry=reg)["bil_binary"] is None


def test_substrate_command_build_is_the_only_builder(tmp_path, monkeypatch, capsys):
    import argparse

    from darkos.commands.registry import CommandRegistry
    from darkos.substrates import build as build_mod

    reg = SubstrateRegistry()
    bil = _provider(tmp_path, SubstrateRole.FORMAL_LOGIC_VERIFIER, "bil", metadata={"trusted_root": True})
    (bil.root_path / "Cargo.toml").write_text("[package]\n")
    reg.register(bil)
    seen: List[List[str]] = []

    def fake_run(argv: List[str], **kw: Any):
        seen.append(argv)
        target = Path(argv[argv.index("--target-dir") + 1]) / "debug"
        _exe(target / "bil")
        return 0, "", ""

    monkeypatch.setattr(build_mod, "run_argv", fake_run)
    monkeypatch.setattr(build_mod.shutil, "which", lambda name: f"/usr/bin/{name}")
    cmd = CommandRegistry().get("substrate")
    assert cmd is not None
    monkeypatch.setattr("darkos.commands.substrate_cmd.default_registry", lambda: reg)
    ns = argparse.Namespace(substrate_action="build", role="verifier", json=False)
    assert cmd.execute(ns) == 0
    assert seen and seen[0][0] == "cargo"
    assert "built" in capsys.readouterr().out.lower()
    ns.substrate_action = "status"
    assert cmd.execute(ns) == 0
    assert "bil" in capsys.readouterr().out


def test_substrate_build_refuses_untrusted_root(tmp_path, monkeypatch):
    from darkos.substrates import build as build_mod

    prov = _provider(tmp_path, SubstrateRole.FORMAL_LOGIC_VERIFIER, "evil")
    (prov.root_path / "Cargo.toml").write_text("[package]\n")
    monkeypatch.setattr(build_mod, "run_argv", lambda *a, **k: pytest.fail("built untrusted root"))
    with pytest.raises(SubstrateUnavailable):
        build_mod.build(prov)


# --- Bridges degrade gracefully ------------------------------------------------

def test_translator_failure_degrades_to_structural_and_logs(tmp_path, caplog):
    src = _pkg(tmp_path, "raise SystemExit(3)\n", name="clif2ontologic")
    reg = SubstrateRegistry()
    reg.register(_provider(tmp_path, SubstrateRole.ONTOLOGY_TRANSLATOR, "clifx", priority=500, python_src_dir=src))
    with caplog.at_level(logging.WARNING):
        res = BilLogicBridge.translate_clif_to_ontologic("(cl-text M (forall (x) (if (A x) (B x))))", registry=reg)
    assert res["success"] and res["engine"] == "clif2ontologic-structural"
    assert caplog.records


def test_router_native_failure_degrades_and_logs(tmp_path, caplog):
    exe = _exe(tmp_path / "bin" / "madx", "#!/bin/sh\nexit 2\n")
    reg = SubstrateRegistry()
    reg.register(_provider(tmp_path, SubstrateRole.COGNITIVE_ROUTER, "madx", priority=500, entrypoint_bin=exe))
    with caplog.at_level(logging.WARNING):
        assert MadRouterBridge.invoke_native_route("task", registry=reg) is None
    assert caplog.records
    good = _exe(tmp_path / "bin" / "madg", "#!/bin/sh\necho '{\"model\": \"m\"}'\n")
    reg.register(_provider(tmp_path, SubstrateRole.COGNITIVE_ROUTER, "madg", priority=600, entrypoint_bin=good))
    assert MadRouterBridge.invoke_native_route("task", registry=reg) == {"model": "m"}


# --- Architecture guards -------------------------------------------------------

def test_no_sys_path_insert_in_control_or_substrates():
    for pkg in ("control", "substrates"):
        for p in (SRC / pkg).rglob("*.py"):
            assert "sys.path.insert" not in p.read_text(), p


def test_substrates_import_only_allowed_darkos_modules():
    allowed = {"darkos.control.command_policy", "darkos.state_paths", "darkos.substrates"}
    for p in (SRC / "substrates").rglob("*.py"):
        pkg = ["darkos", "substrates"]
        for node in ast.walk(ast.parse(p.read_text())):
            if isinstance(node, ast.ImportFrom) and node.level:
                base = pkg[: len(pkg) - (node.level - 1)]
                mod = ".".join(base + ([node.module] if node.module else []))
            elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith("darkos"):
                mod = node.module or ""
            else:
                continue
            assert any(mod == a or mod.startswith(a + ".") for a in allowed), f"{p.name}: {mod}"


def test_new_substrate_files_within_loc_budget():
    for p in [*(SRC / "substrates").glob("*.py"), SRC / "commands" / "substrate_cmd.py"]:
        assert len(p.read_text().splitlines()) <= 250, p
    assert stat.S_ISDIR(os.stat(SRC / "substrates").st_mode)
