"""CvmAgentClient: a coding agent inside a cvm sandbox as a drop-in LLM client.

Drop-in for CliAgentClient: same `.complete()` contract, budget, circuit breaker, kill switch and
recursion guard. cvm runs the agent headless in a container with an empty scratch workspace and a
staged copy of the user's subscription login; its stdout is parsed for the JSON reply.
"""

import os
import re
import shutil
import signal
import subprocess
import tempfile
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional

from ..control import kill_switch
from ..control.budget import BudgetTracker
from ..control.llm import CircuitBreaker, extract_balanced_json, strip_secrets
from ..control.llm_cli import DEPTH_VAR, unwrap
from ..toolreg import resolve_executable
from .spec import ALL_API_KEY_VARS, API_KEY_ENV, AGENT_NAMES, AUTH_MODES, SUBSCRIPTION_ENV

DEFAULT_TIMEOUT = 900.0
_ENV_PREFIXES = ("XDG_", "LC_")
_ENV_NAMES = ("PATH", "HOME", "LANG", "USER", "LOGNAME", "TMPDIR", "SHELL",
              "DOCKER_HOST", "DOCKER_CONFIG", "CONTAINER_HOST", "CVM_BIN")
_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_MODEL_LINE = re.compile(r"^\[cvm\]\s+(Model|Budget):")
_CVM_LINE = re.compile(r"^\[cvm\]\s")


def build_cvm_env(agent: str, auth: str, base: Optional[Mapping[str, str]] = None) -> Dict[str, str]:
    """Environment for the cvm child: basics, no API keys unless auth='api-key' (then only this agent's)."""
    src = os.environ if base is None else base
    env = {k: v for k, v in src.items() if k in _ENV_NAMES or k.startswith(_ENV_PREFIXES)}
    if auth == "api-key":
        for name in API_KEY_ENV[agent]:
            if src.get(name):
                env[name] = src[name]
    else:
        for name in SUBSCRIPTION_ENV[agent]:
            if src.get(name):
                env[name] = src[name]
    for name in ALL_API_KEY_VARS:
        if auth != "api-key" or name not in API_KEY_ENV[agent]:
            env.pop(name, None)
    env[DEPTH_VAR] = "1"
    return env


def clean_cvm_output(stdout: str) -> str:
    """Drop cvm's banner (up to its Model/Budget line) and trailing '[cvm]' status lines."""
    lines = [_ANSI.sub("", ln) for ln in stdout.splitlines()]
    # The banner echoes the whole task (possibly hundreds of lines, containing JSON examples);
    # the agent's reply starts after the first Model line and an optional Budget line.
    last_banner = -1
    for i, ln in enumerate(lines):
        if _MODEL_LINE.match(ln):
            last_banner = i
            if i + 1 < len(lines) and _MODEL_LINE.match(lines[i + 1]):
                last_banner = i + 1
            break
    if last_banner >= 0:
        lines = lines[last_banner + 1:]
    lines = [ln for ln in lines if not _CVM_LINE.match(ln)]
    return "\n".join(lines).strip()


def _terminate(proc: "subprocess.Popen[str]", grace: float = 5.0) -> None:
    """SIGTERM first (cvm traps it and stops its container), then SIGKILL the group."""
    try:
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.communicate(timeout=grace)
            return
        except subprocess.TimeoutExpired:
            pass
        os.killpg(proc.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    proc.communicate()


class CvmAgentClient:
    """Drop-in for GenericLLMClient.complete() backed by a coding agent in a cvm sandbox."""

    provider = "cvm"

    def __init__(
        self,
        agent: str = "claude",
        model: Optional[str] = None,
        backend: str = "auto",
        network: str = "allow-agent-only",
        auth: str = "auto",
        cvm_bin: Optional[str] = None,
        timeout: float = DEFAULT_TIMEOUT,
        budget: Optional[BudgetTracker] = None,
        circuit_breaker: Optional[CircuitBreaker] = None,
        kill_token: Optional[str] = None,
        workdir_factory: Optional[Callable[[], Path]] = None,
        poll_interval: float = 0.25,
    ):
        if agent not in AGENT_NAMES:
            raise ValueError(f"Unknown cvm agent {agent!r}; expected one of {AGENT_NAMES}")
        if auth not in AUTH_MODES:
            raise ValueError(f"Unknown auth mode {auth!r}; expected one of {AUTH_MODES}")
        self.agent, self.model, self.backend, self.network = agent, model, backend, network
        self.auth = "subscription" if auth == "auto" else auth
        self.cvm_bin, self.timeout = cvm_bin, timeout
        self.budget = budget
        self.circuit_breaker = circuit_breaker or CircuitBreaker()
        self.kill_token = kill_token
        self.workdir_factory = workdir_factory
        self.poll_interval = poll_interval

    def _resolve_cvm(self) -> str:
        if self.cvm_bin:
            return str(Path(self.cvm_bin).expanduser())
        found = resolve_executable("cvm", "CVM_BIN", relative="cvm")
        if found is None:
            raise RuntimeError("cvm executable not found (set CVM_BIN or register cvm)")
        return str(found)

    def build_argv(self, workdir: str) -> List[str]:
        argv = [self._resolve_cvm(), "--agent", self.agent, "--no-color",
                "--network", self.network, "--dir", workdir]
        if self.backend and self.backend != "auto":
            argv += ["--backend", self.backend]
        if self.model:
            argv += ["--model", self.model]
        return argv

    def _run(self, prompt: str) -> str:
        started = time.time()
        if self.workdir_factory is not None:
            workdir, owned = str(self.workdir_factory()), False
        else:
            workdir, owned = tempfile.mkdtemp(prefix="darkos-cvm-"), True
        try:
            argv = self.build_argv(workdir)
            proc = subprocess.Popen(  # nosec B603 - fixed argv, shell=False, prompt on stdin
                argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, cwd=workdir, env=build_cvm_env(self.agent, self.auth),
                shell=False, start_new_session=True,
            )
            return self._wait(proc, prompt, started)
        except FileNotFoundError as err:
            raise RuntimeError("cvm executable not found") from err
        finally:
            if owned:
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
                _terminate(proc)
                raise RuntimeError("CVM agent killed by kill-switch sentinel")
            if time.monotonic() >= deadline:
                _terminate(proc)
                raise RuntimeError(f"CVM agent timed out after {self.timeout:g}s")
        try:
            os.killpg(proc.pid, signal.SIGKILL)  # reap stragglers left in the group
        except ProcessLookupError:
            pass
        if proc.returncode != 0:
            tail = _ANSI.sub("", (err or out or ""))[-500:]
            raise RuntimeError(f"CVM agent exited {proc.returncode}: {strip_secrets(tail)}")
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
            raise RuntimeError(f"{DEPTH_VAR} is set: refusing recursive CVM agent invocation")
        if self.budget is not None:
            self.budget.before_call()
        prompt = strip_secrets(f"{system_prompt}\n\n{user_prompt}")
        if json_output:
            prompt += ("\n\nReply with a single JSON object only, printed to stdout. "
                       "Do not create or modify files.")
        try:
            stdout = self._run(prompt)
            text, used, cost_usd, measured = unwrap(clean_cvm_output(stdout))
            result = extract_balanced_json(text) if json_output else {"text": strip_secrets(text)}
        except (RuntimeError, ValueError) as err:
            self.circuit_breaker.record_failure()
            raise RuntimeError(f"CVM agent failure: {strip_secrets(str(err))}") from err
        self.circuit_breaker.record_success()
        if self.budget is not None:
            if used is not None:
                self.budget.record_tokens(used, measured=measured, cost_usd=cost_usd)
            else:
                self.budget.record_tokens((len(prompt) + len(text)) // 4, measured=False)
        return result
