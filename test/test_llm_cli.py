"""provider=cli Mode A (propose-only): fake claude/agy executables on PATH; real CLIs never called."""

import argparse
import json
import os
import threading
import time
from pathlib import Path

import pytest

from darkos.control import kill_switch
from darkos.control.budget import BudgetExceededError, BudgetTracker
from darkos.control.llm_cli import CliAgentClient
from darkos.control.synthesizer import CodeSynthesizer

PATCH = {"thought": "t", "files": [{"path": "src/app.py", "content": "x = 1\n"}],
         "test_command": "pytest -q"}
SECRET = "sk-ABCDEFGHIJKLMNOPQRSTUVWX"


def _fake(tmp_path, monkeypatch, name="claude", reply=None, body=None, wrap=True):
    """Install a fake CLI. It dumps argv/env/stdin/cwd beside itself, then runs `body` or prints `reply`."""
    bindir = tmp_path / "bin"
    bindir.mkdir(exist_ok=True)
    out = reply if reply is not None else json.dumps(PATCH)
    payload = json.dumps({"type": "result", "result": out, "usage": {"input_tokens": 7, "output_tokens": 5}}) if wrap else out
    (bindir / "payload").write_text(payload)
    script = bindir / name
    script.write_text(
        '#!/bin/sh\nd=$(dirname "$0")\necho $$ > "$d/pid"\npwd > "$d/cwd"\n'
        'printf "%s\\n" "$@" > "$d/argv"\nenv > "$d/env"\ncat > "$d/stdin"\n'
        + (body or 'cat "$d/payload"\n')
    )
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("DARKOS_CLI_DEPTH", raising=False)
    monkeypatch.setenv("DARKOS_HOME", str(tmp_path / "home"))
    return bindir


def _client(agent="claude", **kw):
    return CliAgentClient(agent=agent, **kw)


def test_valid_patch_applied_through_pipeline(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch)
    repo = tmp_path / "repo"
    repo.mkdir()
    res = CodeSynthesizer.synthesize_and_apply(
        repo, "fix", {"stdout": "", "stderr": "", "exit_code": 1}, llm_client=_client())
    assert res.success, res.error
    assert (repo / "src" / "app.py").read_text() == "x = 1\n"


@pytest.mark.parametrize("agent", ["claude", "agy"])
def test_complete_returns_patch_for_both_agents(tmp_path, monkeypatch, agent):
    _fake(tmp_path, monkeypatch, name=agent)
    assert _client(agent).complete("sys", "user")["files"][0]["path"] == "src/app.py"


def test_garbage_output_fails_and_writes_nothing(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, reply="no json here at all")
    repo = tmp_path / "repo"
    repo.mkdir()
    res = CodeSynthesizer.synthesize_and_apply(
        repo, "fix", {"stdout": "", "stderr": "", "exit_code": 1}, llm_client=_client())
    assert res.success is False
    assert list(repo.iterdir()) == []


def test_nonzero_exit_raises_and_counts_on_breaker(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, body=f'echo "boom {SECRET}" >&2\nexit 1\n')
    c = _client()
    with pytest.raises(RuntimeError) as ei:
        c.complete("s", "u")
    assert SECRET not in str(ei.value)
    assert c.circuit_breaker.failure_count == 1


def test_timeout_kills_child_group(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch, body="sleep 60\n")
    c = _client(timeout=1.0)
    t0 = time.time()
    with pytest.raises(RuntimeError, match="(?i)timed out"):
        c.complete("s", "u")
    assert time.time() - t0 < 15
    assert c.circuit_breaker.failure_count == 1
    _assert_dead(int((bindir / "pid").read_text()))


def _assert_dead(pid):
    for _ in range(50):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    pytest.fail(f"child {pid} survived")


def test_prompt_not_in_argv_and_env_scrubbed(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch)
    monkeypatch.setenv("OPENAI_API_KEY", "oai-secret-zzz")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "ant-secret-zzz")
    monkeypatch.setenv("DARKOS_LLM_API_KEY", "dk-secret-zzz")
    monkeypatch.setenv("LANG", "C.UTF-8")
    _client().complete("SYSTEM-MARKER", "USER-MARKER")
    argv = (bindir / "argv").read_text()
    assert "MARKER" not in argv
    assert "USER-MARKER" in (bindir / "stdin").read_text()
    env = (bindir / "env").read_text()
    assert "secret-zzz" not in env and "_API_KEY" not in env
    names = {ln.split("=", 1)[0] for ln in env.splitlines() if "=" in ln}
    assert not [n for n in names if n.startswith("DARKOS_") and n != "DARKOS_CLI_DEPTH"]
    assert "DARKOS_CLI_DEPTH=1" in env
    assert names <= {"PATH", "HOME", "LANG", "PWD", "SHLVL", "_", "DARKOS_CLI_DEPTH", "OLDPWD"} | {
        n for n in names if n.startswith(("XDG_", "LC_"))}


def test_tools_disabled_flags(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch)
    _client("claude").complete("s", "u")
    a = (bindir / "argv").read_text().split()
    assert "-p" in a and "plan" in a and "--dangerously-skip-permissions" not in a
    _fake(tmp_path, monkeypatch, name="agy")
    _client("agy", timeout=30).complete("s", "u")
    a = (bindir / "argv").read_text().split()
    assert "--mode" in a and "plan" in a and "--print-timeout" in a


def test_runs_in_fresh_empty_tempdir_removed_after(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch)
    _client().complete("s", "u")
    cwd = Path((bindir / "cwd").read_text().strip())
    assert not cwd.exists()
    assert cwd.resolve() != Path.cwd().resolve()


def test_depth_guard_refuses(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch)
    monkeypatch.setenv("DARKOS_CLI_DEPTH", "1")
    with pytest.raises(RuntimeError, match="DARKOS_CLI_DEPTH"):
        _client().complete("s", "u")
    assert not (bindir / "argv").exists()


def test_budget_records_usage_and_enforces_calls(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch)
    b = BudgetTracker(max_calls=1)
    c = _client(budget=b)
    c.complete("s", "u")
    assert b.calls == 1 and b.tokens_used == 12
    with pytest.raises(BudgetExceededError):
        c.complete("s", "u")


def test_budget_estimates_without_usage(tmp_path, monkeypatch):
    _fake(tmp_path, monkeypatch, wrap=False, reply=json.dumps(PATCH))
    b = BudgetTracker(max_calls=5)
    _client(budget=b).complete("s" * 40, "u" * 40)
    assert b.tokens_used >= 80 // 4


@pytest.mark.parametrize("rel,content", [
    ("tests/test_a.py", "def test_x():\n    assert True\n"),
    ("src/app.py", "def f(s):\n    return eval(s)\n"),
])
def test_cli_patch_rejected_like_http(tmp_path, monkeypatch, rel, content):
    reply = json.dumps({"thought": "t", "files": [{"path": rel, "content": content}]})
    _fake(tmp_path, monkeypatch, reply=reply)
    repo = tmp_path / "repo"
    (repo / "tests").mkdir(parents=True)
    (repo / "src").mkdir()
    res = CodeSynthesizer.synthesize_and_apply(
        repo, "fix", {"stdout": "", "stderr": "", "exit_code": 1}, llm_client=_client())
    assert res.success is False
    assert not (repo / rel).exists()


def test_kill_switch_sentinel_kills_child_group(tmp_path, monkeypatch):
    bindir = _fake(tmp_path, monkeypatch, body="sleep 60\n")
    c = _client(timeout=60, poll_interval=0.1)

    def engage():
        for _ in range(100):
            if (bindir / "stdin").exists():
                break
            time.sleep(0.05)
        time.sleep(0.3)
        kill_switch.engage("*", "test stop")

    th = threading.Thread(target=engage)
    th.start()
    t0 = time.time()
    with pytest.raises(RuntimeError, match="(?i)kill"):
        c.complete("s", "u")
    th.join()
    assert time.time() - t0 < 20
    _assert_dead(int((bindir / "pid").read_text()))


def test_build_boot_client_selects_cli(monkeypatch):
    from darkos.control.boot_session import build_boot_llm_client
    monkeypatch.delenv("DARKOS_CLI_DEPTH", raising=False)
    args = argparse.Namespace(llm_cli="agy", mock=False, max_tokens=None, max_seconds=None, max_llm_calls=3)
    c = build_boot_llm_client(args)
    assert isinstance(c, CliAgentClient) and c.agent == "agy" and c.budget.max_calls == 3
    monkeypatch.setenv("DARKOS_LLM_PROVIDER", "cli")
    monkeypatch.setenv("DARKOS_CLI_AGENT", "claude")
    args = argparse.Namespace(mock=False, max_tokens=None, max_seconds=None, max_llm_calls=None)
    assert build_boot_llm_client(args).agent == "claude"


def test_boot_parser_has_llm_cli_flag():
    from darkos.cli import build_parser
    ns = build_parser().parse_args(["boot", "--llm-cli", "agy"])
    assert ns.llm_cli == "agy"
    with pytest.raises(SystemExit):
        build_parser().parse_args(["boot", "--llm-cli", "bogus"])
