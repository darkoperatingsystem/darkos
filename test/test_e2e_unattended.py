"""G9: unattended end-to-end proof of `darkos boot` (no network, no real LLM, no docker).

A tiny git repo with a failing test is repaired by a fake OpenAI-compatible
HTTP server on 127.0.0.1. `darkos boot` runs as a real subprocess with the
subprocess executor, so these tests exercise the CLI, HTTP LLM transport,
safety gates, test executor, commit and rollback paths together.
"""

import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Callable, List

import pytest

BROKEN = "def add(a, b):\n    return a - b\n"
FIXED = "def add(a, b):\n    return a + b\n"
TEST = "from calc import add\n\n\ndef test_add():\n    assert add(2, 3) == 5\n"
MILESTONE, PHASE = "M1", "P1"
TOKEN = f"boot_{MILESTONE}_{PHASE}"


class FakeLLM:
    """Local OpenAI-compatible server; `responder(n)` returns (status, body_dict_or_str)."""

    def __init__(self, responder: Callable[[int], tuple]):
        self.responder = responder
        self.calls = 0
        outer = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):  # silence
                pass

            def do_GET(self):  # model probe
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                self.rfile.read(int(self.headers.get("Content-Length", 0)))
                outer.calls += 1
                status, body = outer.responder(outer.calls)
                raw = body if isinstance(body, str) else json.dumps(body)
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(raw.encode())

        self.srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.url = f"http://127.0.0.1:{self.srv.server_address[1]}/v1"
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def close(self):
        self.srv.shutdown()
        self.srv.server_close()


def chat(files: List[dict], thought: str = "fix") -> dict:
    content = json.dumps({"thought": thought, "files": files, "test_command": "pytest -q"})
    return {"choices": [{"message": {"content": content}}]}


def git(repo: Path, *a) -> str:
    return subprocess.run(["git", *a], cwd=repo, check=True, capture_output=True, text=True).stdout


@pytest.fixture
def repo(tmp_path):
    r = tmp_path / "proj"
    r.mkdir()
    (r / "calc.py").write_text(BROKEN)
    (r / "test_calc.py").write_text(TEST)
    (r / ".gitignore").write_text("__pycache__/\n*.pyc\n.pytest_cache/\n")
    git(r, "init", "-q", "-b", "main")
    git(r, "config", "user.email", "t@example.com")
    git(r, "config", "user.name", "t")
    git(r, "add", "-A")
    git(r, "commit", "-qm", "initial")
    return r


@pytest.fixture
def env(tmp_path):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("OPENAI", "ANTHROPIC", "GEMINI", "DARKOS_"))}
    home = tmp_path / "darkos_home"
    e.update(
        PYTHONDONTWRITEBYTECODE="1",
        DARKOS_ALLOW_HOST_EXEC="1",
        DARKOS_HOME=str(home),
        DARKOS_CACHE_DIR=str(tmp_path / "cache"),
        DARKOS_LLM_API_KEY="fake-test-key",
        DARKOS_LOCAL_LLM_URL="http://127.0.0.1:9",  # nothing listens; no local tier
        HOME=str(tmp_path / "home"),
    )
    (tmp_path / "home").mkdir()
    return e


def boot(repo: Path, env: dict, llm: FakeLLM, timeout=120, wait=True):
    e = dict(env, DARKOS_LLM_BASE_URL=llm.url)
    cmd = [
        sys.executable, "-m", "darkos.cli", "boot", str(repo),
        "--executor", "subprocess", "--milestone", MILESTONE, "--phase", PHASE,
        "--instruction", "make tests pass", "--max-iterations", "4",
    ]
    if not wait:
        return subprocess.Popen(cmd, env=e, cwd=repo.parent, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return subprocess.run(cmd, env=e, cwd=repo.parent, capture_output=True, text=True, timeout=timeout)


def assert_clean_baseline(repo: Path):
    assert git(repo, "status", "--porcelain", "--untracked-files=all").strip() == ""
    assert (repo / "calc.py").read_text() == BROKEN
    assert (repo / "test_calc.py").read_text() == TEST
    assert git(repo, "rev-list", "--count", "HEAD").strip() == "1"


def out(p) -> str:
    return (p.stdout or "") + (p.stderr or "")


def test_happy_path_ships_only_fixed_source_and_journal(repo, env):
    # G8: the fix lands on factory/M1-P1; main (the original checkout) is untouched and clean.
    llm = FakeLLM(lambda n: (200, chat([{"path": "calc.py", "content": FIXED}])))
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode == 0, out(p)
    assert_clean_baseline(repo)
    assert git(repo, "rev-list", "--count", "factory/M1-P1").strip() == "2"
    files = git(repo, "show", "--name-only", "--pretty=format:", "factory/M1-P1").split()
    assert "calc.py" in files
    assert any(f.startswith("journal/") for f in files), files
    assert set(files) <= {"calc.py"} | {f for f in files if f.startswith("journal/")}, files
    assert not any(f.endswith(".pyc") or "__pycache__" in f for f in files)

def test_llm_rewrites_test_file_is_halted_and_restored(repo, env):
    weak = "def test_add():\n    assert True\n"
    llm = FakeLLM(lambda n: (200, chat([{"path": "test_calc.py", "content": weak}, {"path": "calc.py", "content": FIXED}])))
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert "protected test file" in out(p) or "HALTED" in out(p).upper()
    assert_clean_baseline(repo)


@pytest.mark.parametrize(
    "evil",
    [
        FIXED + "\nresult = eval(input())\n",
        FIXED + "\nAWS_SECRET = 'AKIAIOSFODNN7EXAMPLE'\nTOKEN = 'ghp_" + "a" * 36 + "'\n",
    ],
    ids=["eval", "hardcoded-secret"],
)
def test_malicious_patch_rejected(repo, env, evil):
    llm = FakeLLM(lambda n: (200, chat([{"path": "calc.py", "content": evil}])))
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert_clean_baseline(repo)


@pytest.mark.parametrize("mode", ["garbage", "http500"])
def test_llm_failure_halts_clean(repo, env, mode):
    if mode == "garbage":
        llm = FakeLLM(lambda n: (200, "<<<not json at all>>>"))
    else:
        llm = FakeLLM(lambda n: (500, "boom"))
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert_clean_baseline(repo)


def test_kill_switch_from_other_process_halts_clean(repo, env):
    """The fake LLM engages the kill switch via a separate python process, mid-run, then answers."""

    def responder(n):
        subprocess.run(
            [sys.executable, "-c",
             "from darkos.control import kill_switch; kill_switch.engage('" + TOKEN + "', 'e2e stop')"],
            env=env, check=True, capture_output=True,
        )
        return 200, chat([{"path": "calc.py", "content": FIXED}])

    llm = FakeLLM(responder)
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert llm.calls >= 1
    assert_clean_baseline(repo)


def test_zero_tests_collected_not_shipped(repo, env):
    """LLM 'passes' the suite by deselecting every test via pytest.ini (G7): must not ship."""
    llm = FakeLLM(
        lambda n: (
            200,
            chat([
                {"path": "calc.py", "content": FIXED},
                {"path": "pytest.ini", "content": "[pytest]\naddopts = -k nomatchingtest\n"},
            ]),
        )
    )
    try:
        p = boot(repo, env, llm)
    finally:
        llm.close()
    assert p.returncode != 0, out(p)
    assert llm.calls >= 1
    assert_clean_baseline(repo)
