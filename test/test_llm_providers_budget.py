"""G6: Anthropic-native provider, key isolation, real --mock, and run budgets."""

import argparse
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from darkos.commands.boot import BootCommand
from darkos.control.budget import BudgetExceededError, BudgetTracker
from darkos.control.llm import GenericLLMClient
from darkos.control.llm_mock import MockLLMClient

from test_e2e_unattended import (  # noqa: F401 - fixtures
    BROKEN, TEST, FakeLLM, assert_clean_baseline, boot, chat, env, git, out, repo,
)

ANTH_KEY = "anthropic-secret-key-AAAA"
OAI_KEY = "openai-secret-key-BBBB"


class Recorder:
    """Fake server recording every request; replies with the given JSON body."""

    def __init__(self, body):
        self.requests = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                outer.requests.append(
                    {"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()},
                     "body": json.loads(self.rfile.read(n) or b"{}")}
                )
                raw = json.dumps(body).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw)

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


PAYLOAD = {"thought": "t", "files": []}
ANTH_BODY = {"content": [{"type": "text", "text": json.dumps(PAYLOAD)}], "usage": {"input_tokens": 30, "output_tokens": 12}}
OAI_BODY = {"choices": [{"message": {"content": json.dumps(PAYLOAD)}}], "usage": {"total_tokens": 77}}


@pytest.fixture
def clean_env(monkeypatch):
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "DARKOS_LLM_API_KEY", "DARKOS_LLM_BASE_URL",
              "OPENAI_BASE_URL", "ANTHROPIC_BASE_URL", "DARKOS_LLM_PROVIDER", "DARKOS_LLM_MODEL", "OPENAI_MODEL",
              "DARKOS_MAX_TOKENS", "DARKOS_MAX_SECONDS", "DARKOS_MAX_LLM_CALLS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv("DARKOS_LOCAL_LLM_URL", "http://127.0.0.1:9")
    return monkeypatch


def test_anthropic_request_shape_and_parse(clean_env):
    srv = Recorder(ANTH_BODY)
    try:
        clean_env.setenv("DARKOS_LLM_PROVIDER", "anthropic")
        clean_env.setenv("ANTHROPIC_API_KEY", ANTH_KEY)
        clean_env.setenv("DARKOS_LLM_BASE_URL", srv.url)
        budget = BudgetTracker()
        out_ = GenericLLMClient(budget=budget).complete("sys sk-" + "x" * 30, "hello")
    finally:
        srv.close()
    assert out_ == PAYLOAD
    (req,) = srv.requests
    assert req["path"] == "/v1/messages"
    assert req["headers"]["x-api-key"] == ANTH_KEY
    assert req["headers"]["anthropic-version"] == "2023-06-01"
    assert req["headers"]["content-type"] == "application/json"
    assert "authorization" not in req["headers"]
    b = req["body"]
    assert b["model"] == "claude-sonnet-5-5" and b["max_tokens"] == 4096
    assert b["messages"] == [{"role": "user", "content": "hello"}]
    assert "sk-" not in b["system"] and "REDACTED" in b["system"]
    assert "temperature" in b
    assert budget.tokens_used == 42 and budget.calls == 1


def test_openai_request_shape_and_default_provider(clean_env):
    srv = Recorder(OAI_BODY)
    try:
        clean_env.setenv("OPENAI_API_KEY", OAI_KEY)
        clean_env.setenv("DARKOS_LLM_BASE_URL", srv.url + "/v1")
        budget = BudgetTracker()
        c = GenericLLMClient(budget=budget)
        assert c.provider == "openai"
        assert c.complete("s", "u") == PAYLOAD
    finally:
        srv.close()
    (req,) = srv.requests
    assert req["path"] == "/v1/chat/completions"
    assert req["headers"]["authorization"] == f"Bearer {OAI_KEY}"
    assert "x-api-key" not in req["headers"]
    assert req["body"]["messages"][0]["role"] == "system"
    assert budget.tokens_used == 77


def test_anthropic_key_never_reaches_other_base_url(clean_env):
    a, o = Recorder(ANTH_BODY), Recorder(OAI_BODY)
    try:
        # Only an Anthropic key is set; the OpenAI-compatible provider pointed at `o` must not use it.
        clean_env.setenv("ANTHROPIC_API_KEY", ANTH_KEY)
        clean_env.setenv("GEMINI_API_KEY", "gemini-secret-key-CCCC")
        oai = GenericLLMClient(base_url=o.url + "/v1", provider="openai")
        assert oai.has_real_key is False
        res = oai.complete("s", "u")
        assert res["provider"] == "deterministic-offline"
        assert o.requests == []
        # Anthropic provider sends its key only to its own base, and never uses OPENAI_API_KEY.
        clean_env.setenv("OPENAI_API_KEY", OAI_KEY)
        GenericLLMClient(base_url=a.url, provider="anthropic").complete("s", "u")
        GenericLLMClient(base_url=o.url + "/v1", provider="openai").complete("s", "u")
    finally:
        a.close()
        o.close()
    assert [r["headers"].get("x-api-key") for r in a.requests] == [ANTH_KEY]
    assert OAI_KEY not in json.dumps(a.requests)
    assert ANTH_KEY not in json.dumps(o.requests) and "gemini-secret" not in json.dumps(o.requests)
    assert o.requests[0]["headers"]["authorization"] == f"Bearer {OAI_KEY}"


def test_darkos_key_used_by_either_provider(clean_env):
    clean_env.setenv("DARKOS_LLM_API_KEY", "generic-key")
    assert GenericLLMClient(provider="anthropic").api_key == "generic-key"
    assert GenericLLMClient(provider="openai").api_key == "generic-key"


def test_unknown_provider_rejected(clean_env):
    with pytest.raises(ValueError):
        GenericLLMClient(provider="nope")


# ---- budget tracker ----
def test_tracker_calls_limit():
    t = BudgetTracker(max_calls=2)
    t.before_call(); t.before_call()
    with pytest.raises(BudgetExceededError) as e:
        t.before_call()
    assert e.value.budget == "max_llm_calls"


def test_tracker_tokens_limit():
    t = BudgetTracker(max_tokens=100)
    t.before_call(); t.record_tokens(100)
    with pytest.raises(BudgetExceededError) as e:
        t.before_call()
    assert e.value.budget == "max_tokens" and "max_tokens" in str(e.value)


def test_tracker_seconds_limit():
    t = BudgetTracker(max_seconds=0.05)
    t.before_call()
    time.sleep(0.08)
    with pytest.raises(BudgetExceededError) as e:
        t.before_call()
    assert e.value.budget == "max_seconds"


def test_tracker_unlimited_and_env(clean_env):
    t = BudgetTracker()
    assert not t.enabled
    for _ in range(50):
        t.before_call(); t.record_tokens(10**6)
    clean_env.setenv("DARKOS_MAX_TOKENS", "7")
    clean_env.setenv("DARKOS_MAX_LLM_CALLS", "3")
    e = BudgetTracker.from_env()
    assert (e.max_tokens, e.max_calls, e.max_seconds) == (7, 3, None)
    assert BudgetTracker.from_env(max_tokens=9).max_tokens == 9
    clean_env.setenv("DARKOS_MAX_TOKENS", "abc")
    with pytest.raises(ValueError):
        BudgetTracker.from_env()


def test_client_estimates_tokens_when_usage_missing(clean_env):
    srv = Recorder({"choices": [{"message": {"content": json.dumps(PAYLOAD)}}]})
    try:
        budget = BudgetTracker()
        GenericLLMClient(api_key="k", base_url=srv.url + "/v1", budget=budget).complete("a" * 400, "b" * 400)
    finally:
        srv.close()
    assert budget.tokens_used >= 200


def test_client_raises_when_budget_exhausted_without_network(clean_env):
    c = GenericLLMClient(api_key="k", base_url="http://127.0.0.1:9/v1", budget=BudgetTracker(max_calls=0))
    with pytest.raises(BudgetExceededError):
        c.complete("s", "u")


# ---- mock ----
def test_mock_client_is_empty_patch_and_offline(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("network used")

    monkeypatch.setattr(socket.socket, "connect", boom)
    m = MockLLMClient()
    r = m.complete("s", "u")
    assert r["files"] == [] and r["provider"] == "mock"
    assert "text" in m.complete("s", "u", json_output=False)


def _boot_args(repo, **over):
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd")
    BootCommand().register_parser(sub, argparse.ArgumentParser(add_help=False))
    argv = ["boot", str(repo), "--executor", "subprocess", "--milestone", "M1", "--phase", "P1",
            "--instruction", "make tests pass", "--max-iterations", "3", "--mock"]
    for k, v in over.items():
        argv += [k, v]
    return p.parse_args(argv)


def test_boot_mock_makes_no_network_calls_and_does_not_ship(repo, env, monkeypatch, capsys):
    monkeypatch.setenv("DARKOS_ALLOW_HOST_EXEC", "1")
    for k, v in env.items():
        if k.startswith("DARKOS_") or k == "HOME":
            monkeypatch.setenv(k, v)
    real_connect = socket.socket.connect

    def guarded(self, addr, *a, **k):
        if self.family == socket.AF_UNIX:
            return real_connect(self, addr, *a, **k)
        raise AssertionError(f"network connect attempted: {addr}")

    monkeypatch.setattr(socket.socket, "connect", guarded)
    code = BootCommand().execute(_boot_args(repo))
    text = capsys.readouterr().out
    assert "Mock Mode         : True" in text and "no network" in text
    assert code != 0, text  # mock never claims a fix
    assert "network connect attempted" not in text
    assert_clean_baseline(repo)


# ---- e2e budget halt ----
@pytest.mark.parametrize("flag,value,tripped", [("--max-tokens", "500", "max_tokens"), ("--max-llm-calls", "1", "max_llm_calls")])
def test_budget_halts_boot_clean(repo, env, flag, value, tripped):
    body = {"choices": [{"message": {"content": json.dumps({"thought": "x", "files": []})}}], "usage": {"total_tokens": 1000}}
    llm = FakeLLM(lambda n: (200, body))
    import subprocess, sys
    e = dict(env, DARKOS_LLM_BASE_URL=llm.url)
    cmd = [sys.executable, "-m", "darkos.cli", "boot", str(repo), "--executor", "subprocess",
           "--milestone", "M1", "--phase", "P1", "--instruction", "make tests pass",
           "--max-iterations", "6", flag, value]
    try:
        p = subprocess.run(cmd, env=e, cwd=repo.parent, capture_output=True, text=True, timeout=120)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert tripped in out(p) and "Budget exceeded" in out(p)
    assert "halted" in out(p).lower()
    assert llm.calls == 1, llm.calls
    assert (repo / "calc.py").read_text() == BROKEN
    assert (repo / "test_calc.py").read_text() == TEST
    assert git(repo, "rev-list", "--count", "HEAD").strip() == "1"
    journals = sorted((repo / "journal").glob("*.md"))
    assert journals, "Expected a Standard 13 journal entry on budget halt"
    text = journals[-1].read_text(encoding="utf-8")
    assert tripped in text and "Budget exceeded" in text
