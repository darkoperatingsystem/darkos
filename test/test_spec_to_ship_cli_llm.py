"""End-to-end & unit tests for Bottleneck 3: --llm-cli + --test-cmd/--test-timeout in --spec-to-ship."""

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Any, Dict, List, Optional

import pytest

from darkos.commands.boot import BootCommand
from darkos.control.budget import BudgetExceededError, BudgetTracker
from darkos.control.llm_cli import CliAgentClient
from darkos.control.ship_pipeline import ShipPipeline
from darkos.isolation.executor import SubprocessExecutor

CRISP_INTENT = """# Intent: Calculator Multiply Feature

## 1. Problem Statement
Extend `src/calc.py` with a `multiply(a, b)` helper that returns `a * b`.

## 5. Quantitative Acceptance Criteria
- [ ] `src/calc.py` must define `multiply(a, b)` returning `a * b` and pass pytest with exit code 0.

## 6. Non-Goals
- Do not modify unrelated CLI commands.
"""

_FAKE_CLAUDE_PY = f"""#!{sys.executable}
import json, pathlib, sys

d = pathlib.Path(__file__).resolve().parent
prompt = sys.stdin.read()
counter = d / "count.txt"
idx = int(counter.read_text()) + 1 if counter.exists() else 1
counter.write_text(str(idx))
(d / f"prompt_{{idx}}.txt").write_text(prompt, encoding="utf-8")

if "Decompose the specification" in prompt:
    inner = {{
        "tasks": [{{
            "task_id": "t_calc",
            "title": "Add multiply to src/calc.py",
            "acceptance_criteria_refs": [0],
            "owned_files": ["src/calc.py"],
            "read_only_files": [],
            "depends_on": [],
            "estimated_loc": 40,
        }}]
    }}
elif "Generate acceptance test files under test/" in prompt:
    test_src = (
        "import sys\\n"
        "from pathlib import Path\\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\\n\\n"
        "def test_multiply():\\n"
        "    from src.calc import add, multiply\\n"
        "    assert add(2, 3) == 5\\n"
        "    assert multiply(3, 4) == 12\\n"
    )
    inner = {{"files": [{{"path": "test/test_calc_acceptance.py", "content": test_src}}]}}
elif "Task t_calc:" in prompt:
    calc_src = (
        "def add(a, b):\\n"
        "    return a + b\\n\\n\\n"
        "def multiply(a, b):\\n"
        "    return a * b\\n"
    )
    inner = {{"files": [{{"path": "src/calc.py", "content": calc_src}}]}}
else:
    sys.stderr.write("Unexpected prompt\\n")
    sys.exit(2)

envelope = {{
    "type": "result",
    "result": json.dumps(inner),
    "usage": {{"input_tokens": 11, "output_tokens": 9}},
}}
sys.stdout.write(json.dumps(envelope))
"""


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True).stdout


def _install_fake_claude(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, script_body: str) -> Path:
    bindir = tmp_path / "fake_bin"
    bindir.mkdir(exist_ok=True)
    script = bindir / "claude"
    script.write_text(script_body, encoding="utf-8")
    script.chmod(0o755)
    monkeypatch.setenv("PATH", f"{bindir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("DARKOS_CLI_DEPTH", raising=False)
    monkeypatch.setenv("DARKOS_HOME", str(tmp_path / "home"))
    return bindir


@pytest.fixture
def calc_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "planning").mkdir()
    (repo / "planning" / "INTENT.md").write_text(CRISP_INTENT, encoding="utf-8")
    (repo / "src").mkdir()
    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "src" / "calc.py").write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "t@example.com")
    _git(repo, "config", "user.name", "t")
    _git(repo, "add", "-A")
    _git(repo, "-c", "commit.gpgsign=false", "commit", "-qm", "init")
    return repo


class _SpyExecutor(SubprocessExecutor):
    def __init__(self) -> None:
        self.calls: List[Dict[str, Any]] = []

    def run_command(
        self,
        command: Any,
        cwd: Any,
        timeout_seconds: float = 30.0,
        env_overrides: Optional[Dict[str, str]] = None,
    ) -> Any:
        self.calls.append({"command": command, "cwd": Path(cwd), "timeout_seconds": timeout_seconds})
        return SubprocessExecutor.run_command(
            command, cwd=cwd, timeout_seconds=timeout_seconds, env_overrides=env_overrides
        )


def test_ship_pipeline_end_to_end_with_cli_llm(
    tmp_path: Path, calc_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bindir = _install_fake_claude(tmp_path, monkeypatch, _FAKE_CLAUDE_PY)
    budget = BudgetTracker(max_calls=10, max_tokens=5000)
    client = CliAgentClient(agent="claude", budget=budget)
    spy_exec = _SpyExecutor()
    custom_cmd = f"{sys.executable} -m pytest -q --tb=short test/test_calc_acceptance.py"
    events: List[str] = []

    pipeline = ShipPipeline(
        ambiguity_threshold=0.25,
        allow_mock_smt=True,
        llm_client=client,
        executor=spy_exec,
        budget=budget,
        sign=False,
        on_event=lambda node, _payload: events.append(node),
        test_cmd=custom_cmd,
        test_timeout=25.0,
    )
    state = pipeline.run(calc_repo, milestone="M99", phase="Phase 1")
    assert state["status"] == "shipped", state
    assert events == ["spec_gate", "planner_dag", "plan_graph", "test_synth", "worktree_swarm", "release_packager"]
    assert "t_calc" in state["task_dag"]["nodes"]
    assert "test/test_calc_acceptance.py" in state["test_lock_hashes"]
    assert "def multiply(a, b):" in (calc_repo / "src" / "calc.py").read_text(encoding="utf-8")
    assert budget.calls == 3 and budget.tokens_used == 60

    # Verify Phase 3 prompt included existing source snippets & Phase 4 prompt included owned + locked test files
    prompts = [p.read_text(encoding="utf-8") for p in sorted(bindir.glob("prompt_*.txt"))]
    assert len(prompts) == 3
    assert "def add(a, b):" in prompts[1]
    assert "OWNED FILE: `src/calc.py`" in prompts[2]
    assert "def add(a, b):" in prompts[2]
    assert "LOCKED TEST - DO NOT MODIFY: `test/test_calc_acceptance.py`" in prompts[2]
    assert "multiply(3, 4) == 12" in prompts[2]

    # Verify custom test_cmd and test_timeout propagated to Phase 3, Phase 4 worker, and Phase 4 merge calls
    assert len(spy_exec.calls) >= 3
    assert all(c["timeout_seconds"] == pytest.approx(25.0) for c in spy_exec.calls)
    assert sum(1 for c in spy_exec.calls if c["command"] == custom_cmd) >= 2


def test_boot_command_wires_cli_llm_and_test_flags_into_ship_pipeline(
    calc_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("DARKOS_CLI_DEPTH", raising=False)
    monkeypatch.setattr("sys.stdin.isatty", lambda: True)  # an operator at a terminal may pass --test-cmd
    cmd = BootCommand()
    parent = argparse.ArgumentParser(add_help=False)
    root = argparse.ArgumentParser()
    sub = root.add_subparsers(dest="command")
    cmd.register_parser(sub, parent)

    args = root.parse_args([
        "boot", str(calc_repo),
        "--spec-to-ship", "--llm-cli", "claude",
        "--executor", "subprocess",
        "--test-cmd", "pytest -q test/test_calc_acceptance.py",
        "--test-timeout", "42.5",
    ])

    captured: Dict[str, Any] = {}
    orig_init = ShipPipeline.__init__

    def _spy_init(self: ShipPipeline, *a: Any, **kw: Any) -> None:
        orig_init(self, *a, **kw)
        captured["llm_client"] = self.llm_client
        captured["executor_kind"] = self.executor_kind
        captured["test_cmd"] = self.test_cmd
        captured["test_timeout"] = self.test_timeout

    monkeypatch.setattr(ShipPipeline, "__init__", _spy_init)
    monkeypatch.setattr(
        ShipPipeline,
        "run",
        lambda self, repo_path, milestone="M1", phase="Phase 1", instruction="": {
            "status": "shipped", "branch": "factory/M1-P1", "commit_sha": "abc1234", "errors": [],
        },
    )

    rc = cmd.execute(args)
    assert rc == 0
    assert isinstance(captured["llm_client"], CliAgentClient)
    assert captured["llm_client"].agent == "claude"
    assert captured["executor_kind"] == "subprocess"
    assert captured["test_cmd"] == "pytest -q test/test_calc_acceptance.py"
    assert captured["test_timeout"] == pytest.approx(42.5)


def test_phase2_cli_failure_halts_cleanly(
    tmp_path: Path, calc_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch, "#!/bin/sh\necho 'cli exploded' >&2\nexit 1\n")
    client = CliAgentClient(agent="claude")
    pipeline = ShipPipeline(allow_mock_smt=True, llm_client=client, sign=False)
    state = pipeline.run(calc_repo, milestone="M99", phase="Phase 1")
    assert state["status"] == "halted"
    assert any("CLI agent failure" in e for e in state["errors"])
    assert any("Phase 2 halted:" in h for h in state["history"])


def test_phase2_budget_exceeded_halts_cleanly(
    tmp_path: Path, calc_repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install_fake_claude(tmp_path, monkeypatch, _FAKE_CLAUDE_PY)
    budget = BudgetTracker(max_calls=0)
    client = CliAgentClient(agent="claude", budget=budget)
    pipeline = ShipPipeline(allow_mock_smt=True, llm_client=client, budget=budget, sign=False)
    state = pipeline.run(calc_repo, milestone="M99", phase="Phase 1")
    assert state["status"] == "halted"
    assert any("Budget exceeded" in e for e in state["errors"])
    assert any("Phase 2 halted:" in h for h in state["history"])


def test_budget_tracker_thread_safety() -> None:
    workers = 16
    iters = 100
    budget = BudgetTracker(max_calls=workers * iters + 10)
    barrier = threading.Barrier(workers)

    def _hammer() -> None:
        barrier.wait()
        for _ in range(iters):
            budget.before_call()
            budget.record_tokens(7)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futs = [pool.submit(_hammer) for _ in range(workers)]
        for f in futs:
            f.result()

    assert budget.calls == workers * iters
    assert budget.tokens_used == workers * iters * 7

    # Exact ceiling enforcement under contention
    capped = BudgetTracker(max_calls=20)
    barrier2 = threading.Barrier(workers)

    def _race() -> int:
        barrier2.wait()
        ok = 0
        for _ in range(5):
            try:
                capped.before_call()
                ok += 1
            except BudgetExceededError:
                pass
        return ok

    with ThreadPoolExecutor(max_workers=workers) as pool:
        total_ok = sum(f.result() for f in [pool.submit(_race) for _ in range(workers)])

    assert total_ok == 20
    assert capped.calls == 20


def test_worktree_swarm_no_executor_uses_custom_test_cmd_and_timeout(calc_repo: Path) -> None:
    from darkos.control.worktree_swarm import WorktreeSwarmRunner

    runner = WorktreeSwarmRunner(
        repo_path=calc_repo,
        executor=None,
        test_cmd=f"{sys.executable} -c 'import src.calc as c; assert c.add(2, 3) == 5'",
        test_timeout=15.0,
    )
    ok, err = runner._run_verification(calc_repo)
    assert ok is True and err is None

    runner_fail = WorktreeSwarmRunner(
        repo_path=calc_repo,
        executor=None,
        test_cmd=f"{sys.executable} -c 'import sys; sys.exit(3)'",
        test_timeout=15.0,
    )
    ok2, err2 = runner_fail._run_verification(calc_repo)
    assert ok2 is False and "exit_code=3" in (err2 or "")


def test_sync_locked_tests_rejects_traversal_and_dangling_symlinks(
    tmp_path: Path, calc_repo: Path
) -> None:
    import hashlib
    from darkos.control.test_synth import TestLockManifest
    from darkos.control.worktree_swarm import WorktreeSwarmRunner

    # Place real files inside repo & outside repo so an unguarded copy would actually write outside wt_path
    outside_src = tmp_path / "outside.py"
    outside_src.write_text("# source outside\n", encoding="utf-8")
    (calc_repo / "test").mkdir(exist_ok=True)
    dangling_src = calc_repo / "test" / "test_dangling.py"
    dangling_src.write_text("def test_x(): assert True\n", encoding="utf-8")
    (calc_repo / "test_dir_link").mkdir(exist_ok=True)
    dir_link_src = calc_repo / "test_dir_link" / "test_nested.py"
    dir_link_src.write_text("def test_y(): assert True\n", encoding="utf-8")

    # Nest wt_path two levels deep under wt_parent so ..\..\outside.py would resolve inside wt_parent
    wt_parent = tmp_path / "wt_parent"
    wt_path = wt_parent / "a" / "b"
    (wt_path / "test").mkdir(parents=True)
    pwned_target = tmp_path / "pwned_dangling_target.py"
    (wt_path / "test" / "test_dangling.py").symlink_to(pwned_target)
    outside_dir = tmp_path / "outside_dir"
    outside_dir.mkdir()
    (wt_path / "test_dir_link").symlink_to(outside_dir)

    lock = TestLockManifest(
        hashes={
            "..\\..\\outside.py": hashlib.sha256(outside_src.read_bytes()).hexdigest(),
            "/tmp/evil.py": "deadbeef",
            "test/test_dangling.py": hashlib.sha256(dangling_src.read_bytes()).hexdigest(),
            "test_dir_link/test_nested.py": hashlib.sha256(dir_link_src.read_bytes()).hexdigest(),
        },
        red_failed_count=1,
        red_command="pytest",
    )
    runner = WorktreeSwarmRunner(repo_path=calc_repo)
    runner._sync_locked_tests(wt_path, lock)

    assert not (wt_parent / "outside.py").exists()
    assert not pwned_target.exists()
    assert (wt_path / "test" / "test_dangling.py").is_symlink()
    assert not (outside_dir / "test_nested.py").exists()


def test_sync_locked_tests_refreshes_stale_tracked_test_in_worktree(calc_repo: Path) -> None:
    import asyncio
    import hashlib
    from darkos.control.planner_dag import TaskNode
    from darkos.control.test_synth import TestLockManifest
    from darkos.control.worktree_swarm import WorktreeSwarmRunner

    test_file = calc_repo / "test" / "test_tracked.py"
    test_file.parent.mkdir(parents=True, exist_ok=True)
    test_file.write_text("def test_tracked():\n    assert False  # stale HEAD version\n", encoding="utf-8")
    _git(calc_repo, "add", "test/test_tracked.py")
    _git(calc_repo, "-c", "commit.gpgsign=false", "commit", "-qm", "track stale test")

    # Simulate Phase 3 overwriting the tracked test file without committing
    updated = (
        "import sys\nfrom pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
        "def test_tracked():\n    from src.calc import add\n    assert add(2, 3) == 5\n"
    )
    test_file.write_text(updated, encoding="utf-8")
    lock = TestLockManifest(
        hashes={"test/test_tracked.py": hashlib.sha256(updated.encode("utf-8")).hexdigest()},
        red_failed_count=1,
        red_command="pytest -q --tb=short test/test_tracked.py",
    )

    seen_in_wt: List[str] = []

    def _inspect_worker(_task: Any, wt_path: Path, _spec: Any) -> Dict[str, Any]:
        seen_in_wt.append((wt_path / "test" / "test_tracked.py").read_text(encoding="utf-8"))
        return {"files": []}

    task = TaskNode(task_id="t_refresh", title="Verify refreshed test", owned_files={"src/calc.py"})
    runner = WorktreeSwarmRunner(
        repo_path=calc_repo,
        executor=None,
        llm_client=_inspect_worker,
        test_cmd=f"{sys.executable} -m pytest -q --tb=short test/test_tracked.py",
        test_timeout=20.0,
    )
    results = asyncio.run(runner.execute_wave([task], None, lock))
    assert len(results) == 1
    assert seen_in_wt == [updated]
    assert results[0].tests_passed is True, results[0].error


def test_worktree_merger_honors_executor_test_cmd_and_timeout(calc_repo: Path) -> None:
    from darkos.control.worktree_merge import WorktreeMerger
    from darkos.control.worktree_swarm import WorkerResult

    _git(calc_repo, "checkout", "-b", "darkos/task-m1", "main")
    (calc_repo / "src" / "calc.py").write_text(
        "def add(a, b):\n    return a + b\n\ndef sub(a, b):\n    return a - b\n", encoding="utf-8"
    )
    _git(calc_repo, "add", "src/calc.py")
    _git(calc_repo, "-c", "commit.gpgsign=false", "commit", "-qm", "add sub")
    _git(calc_repo, "checkout", "main")

    spy = _SpyExecutor()
    custom_cmd = f"{sys.executable} -c 'import src.calc as c; assert c.sub(5, 2) == 3'"
    res = WorkerResult("m1", "w1", calc_repo, "darkos/task-m1", ["src/calc.py"], True, 5, 0.1)
    report = WorktreeMerger.merge_wave(
        calc_repo, "factory/m-exec", [res], lock=None, executor=spy, test_cmd=custom_cmd, test_timeout=17.5
    )
    assert report.success is True, report
    assert len(spy.calls) == 1
    assert spy.calls[0]["command"] == custom_cmd
    assert spy.calls[0]["timeout_seconds"] == pytest.approx(17.5)

    # Also verify executor=None honors test_cmd and test_timeout
    report_noexec = WorktreeMerger.merge_wave(
        calc_repo, "factory/m-exec", [], lock=None, executor=None, test_cmd=custom_cmd, test_timeout=19.0
    )
    assert report_noexec.success is True, report_noexec

    report_fail = WorktreeMerger.merge_wave(
        calc_repo,
        "factory/m-exec",
        [],
        lock=None,
        executor=None,
        test_cmd=f"{sys.executable} -c 'import sys; sys.exit(4)'",
        test_timeout=19.0,
    )
    assert report_fail.tests_passed is False
    assert "exit_code=4" in (report_fail.error or "")

