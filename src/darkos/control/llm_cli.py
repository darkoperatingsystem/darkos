"""provider=cli, Mode A (propose-only): shell out to a logged-in coding CLI (claude / agy).

The CLI runs tools-off in a throwaway empty cwd with a scrubbed env; its reply is parsed as an
ordinary completion and never trusted as an applied change. The prompt travels on stdin.
"""

import json
import os
import shutil
import signal
import subprocess
import tempfile
import time
from typing import Any, Dict, List, Optional, Tuple

from . import kill_switch
from .budget import BudgetTracker
from .llm import CircuitBreaker, extract_balanced_json, strip_secrets

AGENTS = ("claude", "agy")
DEPTH_VAR = "DARKOS_CLI_DEPTH"
DEFAULT_TIMEOUT = 120.0
_ENV_PREFIXES = ("XDG_", "LC_")
_ENV_NAMES = ("PATH", "HOME", "LANG")


def scrubbed_env() -> Dict[str, str]:
    """Only PATH/HOME/XDG*/locale; never DARKOS_* or any API key."""
    env = {k: v for k, v in os.environ.items() if k in _ENV_NAMES or k.startswith(_ENV_PREFIXES)}
    env[DEPTH_VAR] = "1"
    return env


def build_argv(agent: str, model: Optional[str], timeout: float) -> List[str]:
    if agent == "claude":
        argv = ["claude", "-p", "--output-format", "json", "--permission-mode", "plan",
                "--disable-slash-commands"]
    else:
        argv = ["agy", "-p", "--output-format", "json", "--mode", "plan",
                "--disable-slash-commands", "--print-timeout", f"{int(max(1, timeout))}s"]
    if model:
        argv += ["--model", model]
    return argv


def unwrap(stdout: str) -> Tuple[str, Optional[int], Optional[float], bool]:
    """Return (reply text, total_tokens, cost_usd, measured).

    Parses the ``claude --output-format json`` envelope.  total_tokens includes
    input, output, cache_read and cache_creation tokens.  measured=True when
    usage data came from the real API response.
    """
    try:
        data = json.loads(stdout)
    except ValueError:
        return stdout, None, None, False
    if not isinstance(data, dict) or not isinstance(data.get("result"), str):
        return stdout, None, None, False
    raw_usage = data.get("usage")
    usage: dict = raw_usage if isinstance(raw_usage, dict) else {}
    cost_raw = data.get("cost_usd") or data.get("total_cost_usd")
    cost_usd = float(cost_raw) if cost_raw is not None else None
    used: Optional[int] = None
    measured = False
    if "input_tokens" in usage or "output_tokens" in usage:
        input_t = int(usage.get("input_tokens", 0) or 0)
        output_t = int(usage.get("output_tokens", 0) or 0)
        cache_read = int(usage.get("cache_read_input_tokens", 0) or 0)
        cache_create = int(usage.get("cache_creation_input_tokens", 0) or 0)
        used = input_t + output_t + cache_read + cache_create
        measured = True
    return data["result"], used, cost_usd, measured


def _killpg(proc: "subprocess.Popen[str]") -> None:
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass  # group already gone


class CliAgentClient:
    """Drop-in for GenericLLMClient.complete() backed by a coding-agent CLI."""

    provider = "cli"

    def __init__(
        self,
        agent: str = "claude",
        model: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        budget: Optional[BudgetTracker] = None,
        circuit_breaker: Optional[CircuitBreaker] = None,
        kill_token: Optional[str] = None,
        poll_interval: float = 0.25,
    ):
        if agent not in AGENTS:
            raise ValueError(f"Unknown CLI agent {agent!r}; expected one of {AGENTS}")
        self.agent, self.model, self.timeout = agent, model, timeout
        self.budget = budget
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.kill_token = kill_token
        self.poll_interval = poll_interval

    def _run(self, prompt: str) -> str:
        argv = build_argv(self.agent, self.model, self.timeout)
        started = time.time()
        workdir = tempfile.mkdtemp(prefix="darkos-cli-")
        try:
            proc = subprocess.Popen(  # nosec B603 - fixed argv, shell=False, prompt on stdin
                argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, cwd=workdir, env=scrubbed_env(), shell=False, start_new_session=True,
            )
            return self._wait(proc, prompt, started)
        except FileNotFoundError as err:
            raise RuntimeError(f"CLI agent {self.agent!r} not found on PATH") from err
        finally:
            shutil.rmtree(workdir, ignore_errors=True)

    def _wait(self, proc: "subprocess.Popen[str]", prompt: str, started: float) -> str:
        deadline = time.monotonic() + self.timeout
        pending: Optional[str] = prompt
        while True:
            try:
                out, err = proc.communicate(input=pending, timeout=self.poll_interval)
                break
            except subprocess.TimeoutExpired:
                pending = None  # stdin already delivered
            if kill_switch.is_engaged(self.kill_token, since=started - 1):
                _killpg(proc)
                proc.communicate()
                raise RuntimeError("CLI agent killed by kill-switch sentinel")
            if time.monotonic() >= deadline:
                _killpg(proc)
                proc.communicate()
                raise RuntimeError(f"CLI agent timed out after {self.timeout:g}s")
        _killpg(proc)  # reap stragglers left in the process group
        if proc.returncode != 0:
            raise RuntimeError(
                f"CLI agent exited {proc.returncode}: {strip_secrets((err or out or '')[:500])}")
        return out

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_output: bool = True,
        fallback: Optional[bool] = None,
    ) -> Dict[str, Any]:
        if os.environ.get(DEPTH_VAR):
            raise RuntimeError(f"{DEPTH_VAR} is set: refusing recursive CLI agent invocation")
        if self.budget is not None:
            self.budget.before_call()
        prompt = strip_secrets(f"{system_prompt}\n\n{user_prompt}")
        if json_output:
            prompt += "\n\nReply with a single JSON object only. Do not use tools."
        try:
            stdout = self._run(prompt)
            text, used, cost_usd, measured = unwrap(stdout)
            result = extract_balanced_json(text) if json_output else {"text": strip_secrets(text)}
        except (RuntimeError, ValueError) as err:
            self.circuit_breaker.record_failure()
            msg = strip_secrets(str(err))
            raise RuntimeError(f"CLI agent failure: {msg}") from err
        self.circuit_breaker.record_success()
        if self.budget is not None:
            if used is not None:
                self.budget.record_tokens(used, measured=measured, cost_usd=cost_usd)
            else:
                self.budget.record_tokens((len(prompt) + len(text)) // 4, measured=False)
        return result
