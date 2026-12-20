"""Hermetic tests for `darkos bootstrap`: fake PATH/HOME/env, fake executables, no network."""

from __future__ import annotations

import argparse
import json
import os
import re
import stat
from pathlib import Path
from typing import Dict, List

import pytest

from darkos.bootstrap import checks, registry_sync, runner, state
from darkos.commands.bootstrap_cmd import BootstrapCommand
from darkos.commands.registry import CommandRegistry


def _exe(path: Path, body: str = "exit 0") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


@pytest.fixture()
def box(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Dict[str, Path]:
    """A fake machine: HOME, a bin dir that is the whole PATH, and a registry with darkos+cvm."""
    home = tmp_path / "home"
    bin_dir = tmp_path / "bin"
    home.mkdir()
    bin_dir.mkdir()
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("PATH", str(bin_dir))
    for var in ("XDG_CONFIG_HOME", "DARKOS_PROJECTS_DIR", "CVM_BIN", "DARKOS_RECEIPT_DIR", "DARKOS_RECEIPT_SIGNERS",
                "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN", "GEMINI_API_KEY", "OPENAI_API_KEY", "CURSOR_API_KEY"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DARKOS_CONFIG_DIR", str(home / ".config" / "darkos"))
    reg = tmp_path / "registry.json"
    monkeypatch.setenv("DARKOS_TOOL_REGISTRY", str(reg))
    cvm_dir = tmp_path / "cvmdir"
    _exe(cvm_dir / "cvm", 'echo "cvm 1.2.0"')
    darkos_dir = tmp_path / "darkos"
    darkos_dir.mkdir()
    reg.write_text(json.dumps({"tools": [
        {"name": "cvm", "path": str(cvm_dir), "available": True},
        {"name": "darkos", "path": str(darkos_dir), "available": True},
    ]}), encoding="utf-8")
    _exe(bin_dir / "uv", 'echo "uv 0.9.0"')
    _exe(bin_dir / "git", 'case "$1" in --version) echo "git version 2.50";; config) echo "x";; esac')
    _exe(bin_dir / "gh", "exit 0")
    _exe(bin_dir / "docker", "exit 0")
    return {"home": home, "bin": bin_dir, "registry": reg, "cvm_dir": cvm_dir}


def _login(box: Dict[str, Path], agent: str) -> None:
    exe, files, _, _ = checks.AGENTS[agent]
    _exe(box["bin"] / exe)
    for rel in files:
        f = box["home"] / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("secret", encoding="utf-8")


def _by_name(steps: List[checks.Step]) -> Dict[str, checks.Step]:
    return {s.name: s for s in steps}


# ---------------------------------------------------------------- individual checks

def test_python_and_uv(box: Dict[str, Path]) -> None:
    assert checks.check_python().status == "ok"
    assert checks.check_uv().status == "ok"
    (box["bin"] / "uv").unlink()
    assert checks.check_uv().status == "fail"


def test_git_identity(box: Dict[str, Path]) -> None:
    assert checks.check_git().status == "ok"
    _exe(box["bin"] / "git", 'case "$1" in --version) echo "git version 2.50";; esac')
    assert checks.check_git().status == "warn"
    (box["bin"] / "git").unlink()
    assert checks.check_git().status == "fail"


def test_gh_is_warn_only(box: Dict[str, Path]) -> None:
    assert checks.check_gh().status == "ok"
    _exe(box["bin"] / "gh", "exit 1")
    assert checks.check_gh().status == "warn"
    (box["bin"] / "gh").unlink()
    assert checks.check_gh().status == "warn"


def test_container_runtime(box: Dict[str, Path]) -> None:
    assert checks.check_container_runtime().status == "ok"
    _exe(box["bin"] / "docker", "exit 1")
    st = checks.check_container_runtime()
    assert st.status == "fail" and "docker" in st.detail
    _exe(box["bin"] / "podman", "exit 0")
    assert checks.check_container_runtime().status == "ok"
    (box["bin"] / "podman").unlink()
    (box["bin"] / "docker").unlink()
    assert checks.check_container_runtime().status == "fail"


def test_container_runtime_timeout(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    _exe(box["bin"] / "sleep", 'exec /bin/sleep "$@"')
    _exe(box["bin"] / "docker", "sleep 5")
    monkeypatch.setattr(checks, "PROBE_TIMEOUT", 0.2)
    st = checks.check_container_runtime()
    assert st.status == "fail" and "timed out" in st.detail


def test_cvm_found_via_registry_and_version(box: Dict[str, Path]) -> None:
    st = checks.check_cvm()
    assert st.status == "ok" and "1.2.0" in st.detail
    _exe(box["cvm_dir"] / "cvm", "exit 3")
    assert checks.check_cvm().status == "warn"
    (box["cvm_dir"] / "cvm").unlink()
    st = checks.check_cvm()
    # cvm is optional (only --llm-cvm needs it) and the hint names no private checkout path
    assert st.status == "warn" and "optional" in st.detail and "~/src" not in st.fix_hint


def test_cvm_env_override(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    other = _exe(tmp_path / "othercvm", 'echo "cvm 9"')
    monkeypatch.setenv("CVM_BIN", str(other))
    assert "cvm 9" in checks.check_cvm().detail


def test_agents_missing_cli_and_creds(box: Dict[str, Path]) -> None:
    steps = _by_name(checks.check_agents(["claude", "agy"]))
    assert steps["agent:claude"].status == "warn"
    assert steps["agents-usable"].status == "fail"
    _exe(box["bin"] / "claude")
    assert "auth login" in checks.check_agent("claude").fix_hint
    assert checks.check_agent("claude").status == "warn"
    _login(box, "claude")
    steps = _by_name(checks.check_agents(["claude", "agy"]))
    assert steps["agent:claude"].status == "ok"
    assert steps["agent:agy"].status == "warn"
    assert steps["agents-usable"].status == "ok"


@pytest.mark.parametrize("agent", ["claude", "agy", "cursor", "codex"])
def test_each_agent_login_file_detected(box: Dict[str, Path], agent: str) -> None:
    _login(box, agent)
    st = checks.check_agent(agent)
    assert st.status == "ok", st


def test_api_key_alone_is_not_a_subscription(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    _exe(box["bin"] / "claude")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")
    st = checks.check_agent("claude")
    assert st.status == "warn" and "API key" in st.detail
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")
    assert checks.check_agent("claude").status == "ok"


def test_credentials_are_never_read(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    for a in checks.AGENTS:
        _login(box, a)
    guarded = {str(box["home"] / rel) for _, files, _, _ in checks.AGENTS.values() for rel in files}
    real_read_text, real_read_bytes, real_open = Path.read_text, Path.read_bytes, Path.open

    def guard(real):  # type: ignore[no-untyped-def]
        def wrapper(self: Path, *a, **k):  # type: ignore[no-untyped-def]
            if str(self) in guarded:
                raise AssertionError(f"credential file read: {self}")
            return real(self, *a, **k)
        return wrapper

    monkeypatch.setattr(Path, "read_text", guard(real_read_text))
    monkeypatch.setattr(Path, "read_bytes", guard(real_read_bytes))
    monkeypatch.setattr(Path, "open", guard(real_open))
    real_builtin_open = open

    def guarded_open(file, *a, **k):  # type: ignore[no-untyped-def]
        if str(file) in guarded:
            raise AssertionError(f"credential file opened: {file}")
        return real_builtin_open(file, *a, **k)

    monkeypatch.setattr("builtins.open", guarded_open)
    steps = _by_name(checks.check_agents(list(checks.AGENTS)))
    assert steps["agents-usable"].status == "ok"


def test_darklang(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    st = checks.check_darklang()  # conftest hides the native binary
    assert st.status == "warn" and st.fixable
    fake = _exe(box["bin"] / "darklang")
    monkeypatch.setattr(checks, "find_darklang", lambda: fake)
    assert checks.check_darklang().status == "ok"


def test_registry_freshness(box: Dict[str, Path]) -> None:
    assert checks.check_registry().status == "ok"
    old = box["registry"].stat().st_mtime - 30 * 86400
    os.utime(box["registry"], (old, old))
    st = checks.check_registry()
    assert st.status == "warn" and "days old" in st.detail and st.fixable
    box["registry"].write_text(json.dumps({"tools": [{"name": "cvm", "path": "/x"}]}), encoding="utf-8")
    assert "darkos" in checks.check_registry().detail
    box["registry"].unlink()
    assert checks.check_registry().status == "skipped"  # no registry script: the registry is optional


def test_registry_missing_with_script_is_fixable(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(_exe(tmp_path / "tool-registry.py", "exit 0")))
    box["registry"].unlink()
    st = checks.check_registry()
    assert st.status == "warn" and st.fixable


def test_projects_dir(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    default = checks.projects_dir()
    assert default == box["home"] / "darkos-projects"
    assert checks.check_projects_dir(default).fixable
    monkeypatch.setenv("DARKOS_PROJECTS_DIR", str(tmp_path / "pp"))
    assert checks.projects_dir() == tmp_path / "pp"
    (tmp_path / "pp").mkdir()
    assert checks.check_projects_dir(tmp_path / "pp").status == "ok"
    f = tmp_path / "afile"
    f.write_text("x")
    assert checks.check_projects_dir(f).status == "fail"


def test_receipts(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    st = checks.check_receipts()
    assert st.status == "warn" and "CI_RECEIPTS.md" in st.fix_hint
    d, s = tmp_path / "rc", tmp_path / "signers"
    d.mkdir()
    s.write_text("x")
    monkeypatch.setenv("DARKOS_RECEIPT_DIR", str(d))
    monkeypatch.setenv("DARKOS_RECEIPT_SIGNERS", str(s))
    assert checks.check_receipts().status == "ok"


# ---------------------------------------------------------------- state

def test_state_round_trip(box: Dict[str, Path]) -> None:
    assert state.load() == {} and state.default_agent() is None
    p = state.save({"default_agent": "codex", "versions": {"uv": "x"}})
    assert p == box["home"] / ".config" / "darkos" / "bootstrap.json"
    assert state.load()["schema"] == state.SCHEMA
    assert state.default_agent() == "codex"
    p.write_text("not json")
    assert state.load() == {}


def test_state_path_xdg(box: Dict[str, Path], monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("DARKOS_CONFIG_DIR")
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert state.state_path() == tmp_path / "xdg" / "darkos" / "bootstrap.json"


# ---------------------------------------------------------------- registry sync

def _fake_script(tmp_path: Path, body: str, name: str = "tool-registry.py") -> Path:
    p = tmp_path / name
    p.write_text(body, encoding="utf-8")
    return p


OK_SCRIPT = '''
import json, os, sys
args = sys.argv[1:]
roots = [args[i + 1] for i, a in enumerate(args) if a == "--root"]
target = os.environ["TOOL_REGISTRY_PATH"]
json.dump({"tools": [{"name": "darkos", "path": roots[-1], "available": True},
                     {"name": "cvm", "path": os.environ.get("FAKE_CVM_DIR", roots[0]), "available": True}], "roots": roots}, open(target, "w"))
print(json.dumps({"tool_count": 2}))
'''


def test_registry_sync_runs_script_with_both_roots(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = _fake_script(tmp_path, OK_SCRIPT)
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(script))
    box["registry"].unlink()
    res = registry_sync.sync()
    assert res.ok, res.detail
    data = json.loads(box["registry"].read_text())
    assert data["roots"] == [str(box["home"] / "src"), str(box["home"] / "darkos")]


def test_registry_sync_reports_missing_entries(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    script = _fake_script(tmp_path, 'import json, os\njson.dump({"tools": [{"name": "cvm", "path": "/nonexistent", "available": False}]}, open(os.environ["TOOL_REGISTRY_PATH"], "w"))\nprint("{}")\n')
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(script))
    res = registry_sync.sync()
    assert not res.ok and set(res.missing) == {"darkos"}  # cvm is optional


def test_registry_sync_script_failure_and_absent(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    absent = registry_sync.sync()  # no script under fake HOME: skipped, not a failure
    assert absent.ok and absent.skipped and "swe-skills" not in absent.detail
    script = _fake_script(tmp_path, "import sys\nsys.stderr.write('boom\\n')\nsys.exit(4)\n")
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(script))
    res = registry_sync.sync()
    assert not res.ok and "boom" in res.detail


def test_registry_script_default_location(box: Dict[str, Path]) -> None:
    assert registry_sync.find_script() is None  # no sibling-repo default location
    s = _exe(box["bin"] / "tool-registry", "exit 0")  # a generic `tool-registry` on PATH is used
    assert registry_sync.find_script() == s


def test_registry_default_path_and_extra_env_names(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from darkos import toolreg
    monkeypatch.delenv(toolreg.ENV_REGISTRY, raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "xdg"))
    assert toolreg.registry_path() == tmp_path / "xdg" / "darkos" / "tool-registry.json"
    monkeypatch.setenv(registry_sync.ENV_TARGET_NAMES, "LEGACY_REGISTRY_PATH, TOOL_REGISTRY_PATH")
    assert registry_sync.target_env_names() == ["TOOL_REGISTRY_PATH", "LEGACY_REGISTRY_PATH"]


# ---------------------------------------------------------------- runner / command

def _healthy(box: Dict[str, Path]) -> None:
    _login(box, "claude")
    (box["home"] / "darkos-projects").mkdir()


def _args(argv: List[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command")
    BootstrapCommand().register_parser(sub, argparse.ArgumentParser(add_help=False))
    return parser.parse_args(["bootstrap", *argv])


def test_command_registered() -> None:
    assert isinstance(CommandRegistry().get("bootstrap"), BootstrapCommand)


def test_check_mode_exit_codes_and_no_writes(box: Dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    rc = BootstrapCommand().execute(_args(["--agents", "claude"]))
    assert rc == 1  # no agent usable
    assert "agents-usable" in capsys.readouterr().out
    assert not (box["home"] / ".config").exists() and not (box["home"] / "darkos-projects").exists()
    _healthy(box)
    assert BootstrapCommand().execute(_args(["--agents", "claude", "--check"])) == 0


def test_json_schema(box: Dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    _healthy(box)
    rc = BootstrapCommand().execute(_args(["--json", "--agents", "claude"]))
    data = json.loads(capsys.readouterr().out)
    assert rc == 0
    assert data["schema"] == "darkos.bootstrap/v1" and data["mode"] == "check" and data["ok"] is True
    assert set(data["summary"]) == {"ok", "warn", "fail", "skipped"}
    for s in data["steps"]:
        assert set(s) == {"name", "status", "detail", "fix_hint", "fixable"}
        assert s["status"] in {"ok", "warn", "fail", "skipped"}
    names = [s["name"] for s in data["steps"]]
    for n in ("python", "uv", "git", "gh", "container-runtime", "cvm", "agent:claude", "darklang", "tool-registry",
              "projects-dir", "ci-receipts"):
        assert n in names
    assert data["actions"] == []


def test_apply_creates_dir_state_and_is_idempotent(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
                                                    capsys: pytest.CaptureFixture[str]) -> None:
    _login(box, "claude")
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(_fake_script(tmp_path, OK_SCRIPT)))
    monkeypatch.setenv("FAKE_CVM_DIR", str(box["cvm_dir"]))
    argv = ["--apply", "--json", "--agents", "claude,codex"]
    assert BootstrapCommand().execute(_args(argv)) == 0
    first = json.loads(capsys.readouterr().out)
    assert (box["home"] / "darkos-projects").is_dir()
    st1 = state.load()
    assert st1["default_agent"] == "claude" and st1["agents_usable"] == ["claude"]
    assert {a["action"] for a in first["actions"]} == {"projects-dir", "registry-sync", "state"}
    assert all(a["status"] == "ok" for a in first["actions"])
    assert BootstrapCommand().execute(_args(argv)) == 0
    second = json.loads(capsys.readouterr().out)
    st2 = state.load()
    assert {k: v for k, v in st1.items() if k != "last_run"} == {k: v for k, v in st2.items() if k != "last_run"}
    assert [(s["name"], s["status"]) for s in first["steps"]] == [(s["name"], s["status"]) for s in second["steps"]]


def test_apply_no_update_registry_and_default_agent(box: Dict[str, Path]) -> None:
    _login(box, "claude")
    _login(box, "codex")
    rep = runner.run("apply", ["claude", "codex"], update_registry=False, set_default_agent="codex")
    assert [a.status for a in rep.actions if a.action == "registry-sync"] == ["skipped"]
    assert state.default_agent() == "codex"
    runner.run("apply", ["claude", "codex"], update_registry=False)  # does not overwrite an explicit choice
    assert state.default_agent() == "codex"


def test_set_default_agent_requires_apply(box: Dict[str, Path], capsys: pytest.CaptureFixture[str]) -> None:
    assert BootstrapCommand().execute(_args(["--set-default-agent", "claude"])) == 2
    assert not (box["home"] / ".config").exists()


def test_bad_agent_name_rejected() -> None:
    with pytest.raises(SystemExit):
        _args(["--agents", "nope"])


def test_apply_never_touches_credentials(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _login(box, "claude")
    cred = box["home"] / ".claude" / ".credentials.json"
    before = (cred.read_bytes(), cred.stat().st_mtime_ns)
    monkeypatch.setenv(registry_sync.ENV_SCRIPT, str(_fake_script(tmp_path, OK_SCRIPT)))
    runner.run("apply", ["claude"])
    assert (cred.read_bytes(), cred.stat().st_mtime_ns) == before


def test_build_darklang_with_fake_cargo(box: Dict[str, Path], tmp_path: Path) -> None:
    root = tmp_path / "repo"
    (root / "src" / "darklang").mkdir(parents=True)
    (root / "src" / "darklang" / "Cargo.toml").write_text("[package]\n")
    log = tmp_path / "cargo.log"
    _exe(box["bin"] / "cargo", f'echo "$@" > {log}')
    act = runner.build_darklang(root)
    assert act.status == "ok" and "--release" in log.read_text() and str(root / "src" / "darklang" / "Cargo.toml") in log.read_text()
    _exe(box["bin"] / "cargo", "echo broken >&2; exit 101")
    assert runner.build_darklang(root).status == "fail"
    (box["bin"] / "cargo").unlink()
    assert "cargo not on PATH" in runner.build_darklang(root).detail
    assert runner.build_darklang(tmp_path / "nope").status == "skipped"


def test_apply_with_build_darklang_flag(box: Dict[str, Path], tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _login(box, "claude")
    calls: List[int] = []
    monkeypatch.setattr(runner, "build_darklang", lambda *a, **k: (calls.append(1), runner.Action("build-darklang", "ok", "x"))[1])
    runner.run("apply", ["claude"], build_darklang_flag=True, update_registry=False)
    assert calls == [1]
    runner.run("apply", ["claude"], build_darklang_flag=False, update_registry=False)
    assert calls == [1]


def test_table_output_shows_fix_hints(box: Dict[str, Path]) -> None:
    rep = runner.run("check", ["claude"])
    out = runner.render_table(rep)
    assert "FAIL" in out and "fix:" in out and "ok, " in out
    assert "darkos bootstrap --apply" in out


def test_no_host_names_in_sources() -> None:
    root = Path(runner.__file__).parent
    text = "".join(p.read_text() for p in root.glob("*.py")) + Path(root.parent / "commands" / "bootstrap_cmd.py").read_text()
    assert not re.search(r"\b[a-z]+\d+\.local\b|@[a-z]+\d+\b", text)
