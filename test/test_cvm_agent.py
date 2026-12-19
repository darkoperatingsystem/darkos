"""CvmAgentClient, agent_preflight, add_llm_arguments (hermetic: fake cvm, no containers)."""

import argparse
import json
import stat
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from darkos.agents import AGENT_NAMES, CvmAgentClient, add_llm_arguments, agent_preflight
from darkos.agents.cvm_client import build_cvm_env, clean_cvm_output
from darkos.control.boot_session import build_boot_llm_client
from darkos.control.budget import BudgetExceededError, BudgetTracker
from darkos.control.llm import CircuitBreaker

KEYS = ["ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY",
        "CODEX_API_KEY", "CURSOR_API_KEY"]

FAKE = r'''#!{py}
import json, os, sys
rec = {{"argv": sys.argv[1:], "env": dict(os.environ), "stdin": sys.stdin.read(), "cwd": os.getcwd()}}
open({rec!r}, "w").write(json.dumps(rec))
mode = {mode!r}
if mode == "sleep":
    import time; time.sleep(60)
if mode == "fail":
    sys.stderr.write("boom sk-ant-api03-abcdefghijklmnopqrstuvwxyz0123456789\n"); sys.exit(3)
print("[cvm] Task: " + rec["stdin"][:30] + ' {{"decoy": 1}}')
print("[cvm] Agent: x")
print("[cvm] Model: agent default")
print()
if mode == "wrapper":
    print(json.dumps({{"result": 'ok {{"files": [{{"path": "a.py", "content": "x"}}]}}',
                       "usage": {{"input_tokens": 10, "output_tokens": 5}}}}))
else:
    print('thinking... {{"files": [{{"path": "a.py", "content": "x"}}]}}')
print("[cvm] Workspace: no files created")
'''


@pytest.fixture(autouse=True)
def _clean(monkeypatch, tmp_path):
    monkeypatch.delenv("DARKOS_CLI_DEPTH", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    for k in KEYS:
        monkeypatch.setenv(k, "secret-" + k)
    monkeypatch.setenv("CLAUDE_CODE_OAUTH_TOKEN", "tok")


@pytest.fixture
def fake(tmp_path):
    rec = tmp_path / "rec.json"

    def make(mode="ok"):
        p = tmp_path / "cvm"
        p.write_text(FAKE.format(py=sys.executable, rec=str(rec), mode=mode))
        p.chmod(p.stat().st_mode | stat.S_IEXEC)
        return str(p)

    make.rec = lambda: json.loads(rec.read_text())
    return make


def test_agent_names():
    assert AGENT_NAMES == ("claude", "agy", "cursor", "codex")


@pytest.mark.parametrize("agent", AGENT_NAMES)
def test_argv_per_agent_and_noise_parse(fake, agent):
    c = CvmAgentClient(agent=agent, cvm_bin=fake(), backend="docker", network="allow-agent-only")
    out = c.complete("sys", "user")
    assert out == {"files": [{"path": "a.py", "content": "x"}]}
    rec = fake.rec()
    a = rec["argv"]
    assert a[a.index("--agent") + 1] == agent
    assert a[a.index("--backend") + 1] == "docker"
    assert a[a.index("--network") + 1] == "allow-agent-only"
    assert "--model" not in a and "--no-color" in a
    d = a[a.index("--dir") + 1]
    assert rec["cwd"] == d and not Path(d).exists()  # scratch removed afterwards
    assert "sys" in rec["stdin"] and "single JSON object" in rec["stdin"]


def test_backend_auto_omitted_and_model_passthrough_cursor(fake):
    c = CvmAgentClient(agent="cursor", model="grok-4-fast", cvm_bin=fake())
    c.complete("s", "u")
    a = fake.rec()["argv"]
    assert "--backend" not in a
    assert a[a.index("--model") + 1] == "grok-4-fast"
    assert a[a.index("--agent") + 1] == "cursor"


def test_subscription_scrubs_api_keys(fake):
    CvmAgentClient(agent="claude", cvm_bin=fake()).complete("s", "u")
    env = fake.rec()["env"]
    for k in KEYS:
        assert k not in env
    assert env["CLAUDE_CODE_OAUTH_TOKEN"] == "tok"
    assert env["DARKOS_CLI_DEPTH"] == "1" and "PATH" in env and "HOME" in env


@pytest.mark.parametrize("agent,expected", [
    ("claude", {"ANTHROPIC_API_KEY"}), ("agy", {"GEMINI_API_KEY"}),
    ("cursor", {"CURSOR_API_KEY"}), ("codex", {"CODEX_API_KEY", "OPENAI_API_KEY"}),
])
def test_api_key_mode_passes_only_right_keys(fake, agent, expected):
    CvmAgentClient(agent=agent, auth="api-key", cvm_bin=fake()).complete("s", "u")
    env = fake.rec()["env"]
    assert {k for k in KEYS if k in env} == expected
    assert "CLAUDE_CODE_OAUTH_TOKEN" not in env


def test_auto_is_subscription():
    env = build_cvm_env("codex", "subscription", {"PATH": "/x", "OPENAI_API_KEY": "k", "FOO": "1"})
    assert env == {"PATH": "/x", "DARKOS_CLI_DEPTH": "1"}
    assert CvmAgentClient(auth="auto").auth == "subscription"


def test_wrapper_unwrap_and_budget(fake):
    b = BudgetTracker(max_calls=1)
    c = CvmAgentClient(cvm_bin=fake("wrapper"), budget=b)
    assert c.complete("s", "u")["files"][0]["path"] == "a.py"
    assert b.tokens_used == 15 and b.calls == 1
    with pytest.raises(BudgetExceededError):
        c.complete("s", "u")  # call ceiling reached


def test_budget_estimate_without_usage(fake):
    b = BudgetTracker()
    CvmAgentClient(cvm_bin=fake(), budget=b).complete("s", "u")
    assert b.tokens_used > 0


def test_nonzero_exit_strips_secrets_and_trips_breaker(fake):
    cb = CircuitBreaker()
    c = CvmAgentClient(cvm_bin=fake("fail"), circuit_breaker=cb)
    with pytest.raises(RuntimeError, match=r"CVM agent failure: .*exited 3") as ei:
        c.complete("s", "u")
    assert "sk-ant-api03-abcdefghijklmnopqrstuvwxyz" not in str(ei.value)
    assert cb.failure_count == 1


def test_timeout(fake):
    c = CvmAgentClient(cvm_bin=fake("sleep"), timeout=0.6, poll_interval=0.05)
    with pytest.raises(RuntimeError, match="timed out"):
        c.complete("s", "u")


def test_kill_switch(fake, monkeypatch):
    from darkos.control import kill_switch
    monkeypatch.setattr(kill_switch, "is_engaged", lambda *a, **k: True)
    c = CvmAgentClient(cvm_bin=fake("sleep"), timeout=30, poll_interval=0.05)
    with pytest.raises(RuntimeError, match="kill-switch"):
        c.complete("s", "u")


def test_recursion_guard(fake, monkeypatch):
    monkeypatch.setenv("DARKOS_CLI_DEPTH", "1")
    with pytest.raises(RuntimeError, match="recursive"):
        CvmAgentClient(cvm_bin=fake()).complete("s", "u")


def test_missing_cvm_binary(tmp_path):
    with pytest.raises(RuntimeError, match="CVM agent failure"):
        CvmAgentClient(cvm_bin=str(tmp_path / "nope")).complete("s", "u")


def test_workdir_factory_not_deleted(fake, tmp_path):
    w = tmp_path / "scratch"
    w.mkdir()
    CvmAgentClient(cvm_bin=fake(), workdir_factory=lambda: w).complete("s", "u")
    assert w.exists() and fake.rec()["argv"][fake.rec()["argv"].index("--dir") + 1] == str(w)


def test_bad_agent_and_auth():
    with pytest.raises(ValueError):
        CvmAgentClient(agent="nope")
    with pytest.raises(ValueError):
        CvmAgentClient(auth="x")


def test_clean_output_strips_banner_and_ansi():
    raw = "\x1b[36m[cvm]\x1b[0m Task: {\"a\": 1}\n[cvm] Model: m\n\nanswer {\"b\": 2}\n[cvm] done\n"
    assert clean_cvm_output(raw) == 'answer {"b": 2}'


# ---- preflight ----

def _fake_cvm(tmp_path):
    p = tmp_path / "cvm"
    p.write_text("#!/bin/sh\n")
    p.chmod(0o755)
    return str(p)


@pytest.mark.parametrize("agent,rel", [
    ("claude", ".claude/.credentials.json"), ("agy", ".gemini/antigravity-cli/antigravity-oauth-token"),
    ("codex", ".codex/auth.json"), ("cursor", ".config/cursor/auth.json"),
])
def test_preflight_subscription(tmp_path, monkeypatch, agent, rel):
    monkeypatch.delenv("CLAUDE_CODE_OAUTH_TOKEN")
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/" + n if n == "docker" else None)
    cvm = _fake_cvm(tmp_path)
    r = agent_preflight(agent, cvm_bin=cvm)
    assert not r.ok and any("subscription login" in p for p in r.problems) and r.hints
    f = tmp_path / "home" / rel
    f.parent.mkdir(parents=True)
    f.write_text("SECRET-CONTENT")
    r = agent_preflight(agent, cvm_bin=cvm)
    assert r.ok, r.problems
    assert "SECRET-CONTENT" not in repr(r)


def test_preflight_claude_token_and_runtime_and_cvm(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: None)
    r = agent_preflight("claude", cvm_bin=_fake_cvm(tmp_path))  # token set by fixture
    assert not r.ok and any("container runtime" in p for p in r.problems)
    assert agent_preflight("claude", cvm_bin=_fake_cvm(tmp_path), backend="seatbelt").ok
    r = agent_preflight("claude", cvm_bin=str(tmp_path / "missing"), backend="seatbelt")
    assert "cvm not found" in r.problems


def test_preflight_api_key(tmp_path, monkeypatch):
    monkeypatch.setattr("shutil.which", lambda n: "/usr/bin/" + n)
    cvm = _fake_cvm(tmp_path)
    assert agent_preflight("agy", auth="api-key", cvm_bin=cvm).ok
    monkeypatch.delenv("GEMINI_API_KEY")
    r = agent_preflight("agy", auth="api-key", cvm_bin=cvm)
    assert not r.ok and "GEMINI_API_KEY" in r.problems[0]


def test_preflight_unknown_agent():
    assert not agent_preflight("zzz").ok


# ---- args & wiring ----

def test_add_llm_arguments_idempotent_and_skips_existing():
    p = argparse.ArgumentParser()
    p.add_argument("--mock", action="store_true", help="mine")
    p.add_argument("--max-tokens", type=int, default=7)
    add_llm_arguments(p)
    add_llm_arguments(p)  # twice: no conflict
    a = p.parse_args(["--llm-cvm", "cursor", "--model", "grok-4", "--auth", "api-key"])
    assert (a.llm_cvm, a.model, a.auth, a.cvm_network, a.cvm_backend) == (
        "cursor", "grok-4", "api-key", "allow-agent-only", "auto")
    assert p.parse_args([]).max_tokens == 7
    assert p.parse_args([]).auth == "auto"
    with pytest.raises(SystemExit):
        p.parse_args(["--llm-cvm", "bogus"])


def test_boot_parser_has_flags():
    from darkos.commands.boot import BootCommand
    root = argparse.ArgumentParser()
    sub = root.add_subparsers()
    BootCommand().register_parser(sub, argparse.ArgumentParser(add_help=False))
    a = root.parse_args(["boot", "--llm-cvm", "claude", "--cvm-backend", "podman"])
    assert a.llm_cvm == "claude" and a.cvm_backend == "podman" and a.llm_cli is None


def test_build_boot_llm_client_cvm(monkeypatch):
    args = SimpleNamespace(llm_cvm="cursor", model="grok-4", auth="api-key", cvm_backend="podman",
                           cvm_network="none", max_llm_calls=3, mock=False)
    c = build_boot_llm_client(args)
    assert isinstance(c, CvmAgentClient)
    assert (c.agent, c.model, c.auth, c.backend, c.network) == ("cursor", "grok-4", "api-key", "podman", "none")
    assert c.budget is not None and c.budget.max_calls == 3


def test_build_boot_llm_client_env_provider_and_mock(monkeypatch):
    monkeypatch.setenv("DARKOS_LLM_PROVIDER", "cvm")
    monkeypatch.setenv("DARKOS_CVM_AGENT", "codex")
    c = build_boot_llm_client(SimpleNamespace())
    assert isinstance(c, CvmAgentClient) and c.agent == "codex"
    assert not isinstance(build_boot_llm_client(SimpleNamespace(mock=True)), CvmAgentClient)
    monkeypatch.delenv("DARKOS_LLM_PROVIDER")
    assert build_boot_llm_client(SimpleNamespace(llm_cli="claude")).provider == "cli"


def test_clean_cvm_output_skips_long_task_echo_with_json_examples():
    from darkos.agents.cvm_client import clean_cvm_output
    task = "\n".join(["[cvm] Task: Task T1"] + [f"- REQ-{i}: returns {{\"hello\": {i}}}" for i in range(120)])
    out = f"[cvm] Backend: docker\n\n{task}\n[cvm] Agent: claude\n[cvm] Model: agent default\n\n" \
          '{"files": [{"path": "a.py", "content": "x"}]}\n[cvm] Workspace: no files created\n'
    assert clean_cvm_output(out) == '{"files": [{"path": "a.py", "content": "x"}]}'
