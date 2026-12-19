"""Tests for Phase 4 WorktreeSwarmRunner and WorktreeMerger."""

import asyncio
import hashlib
from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from darkos.control.budget import BudgetTracker
from darkos.control.planner_dag import TaskDAG, TaskNode
from darkos.control.test_synth import TestLockManifest
from darkos.control.worktree_merge import MergeReport, WorktreeMerger
from darkos.control.worktree_swarm import WorkerResult, WorktreeSwarmRunner


def _git(repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        capture_output=True,
        text=True,
    )
    return proc.stdout.strip()


def _init_temp_repo(tmp_path: Path) -> tuple[Path, TestLockManifest]:
    repo = tmp_path / "repo"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@local")

    (repo / "src").mkdir()
    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "test").mkdir()
    test_file = repo / "test" / "test_acceptance.py"
    test_content = (
        "import sys\n"
        "from pathlib import Path\n"
        "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
        "def test_pipeline_end_to_end():\n"
        "    from src.mod_a import val_a\n"
        "    from src.mod_b import val_b\n"
        "    from src.mod_c import combined\n"
        "    assert combined() == val_a() + val_b()\n"
        "    assert combined() == 42\n"
    )
    test_file.write_text(test_content, encoding="utf-8")
    digest = hashlib.sha256(test_content.encode("utf-8")).hexdigest()

    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial commit with locked acceptance test")

    lock = TestLockManifest(
        hashes={"test/test_acceptance.py": digest},
        red_failed_count=1,
        red_command="pytest -q --tb=short test/test_acceptance.py",
    )
    return repo, lock


class _DagMockLLM:
    provider = "mock"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def complete(self, system_prompt: str, user_prompt: str, json_output: bool = True) -> dict:
        self.calls.append(user_prompt)
        if "Task t1:" in user_prompt:
            return {
                "tokens_used": 25,
                "files": [
                    {"path": "src/mod_a.py", "content": "def val_a() -> int:\n    return 19\n"},
                    {"path": "src/unowned.py", "content": "SHOULD_NOT_EXIST = True\n"},
                    {"path": "test/test_acceptance.py", "content": "def test_pipeline_end_to_end(): pass\n"},
                ],
            }
        if "Task t2:" in user_prompt:
            return {
                "tokens_used": 30,
                "files": [
                    {"path": "src/mod_b.py", "content": "def val_b() -> int:\n    return 23\n"},
                ],
            }
        if "Task t3:" in user_prompt:
            return {
                "tokens_used": 35,
                "files": [
                    {
                        "path": "src/mod_c.py",
                        "content": (
                            "from src.mod_a import val_a\n"
                            "from src.mod_b import val_b\n\n"
                            "def combined() -> int:\n"
                            "    return val_a() + val_b()\n"
                        ),
                    }
                ],
            }
        return {"files": []}


class _PassExecutor:
    def __init__(self) -> None:
        self.cwds: list[Path] = []

    def run_command(self, cmd: str, cwd: Path, **_kw: object) -> SimpleNamespace:
        self.cwds.append(Path(cwd))
        return SimpleNamespace(returncode=0, stdout="1 passed", stderr="")


def test_two_wave_three_task_dag_swarm_and_merge(tmp_path: Path) -> None:
    repo, lock = _init_temp_repo(tmp_path)
    dag = TaskDAG(
        spec_hash="abc123",
        nodes={
            "t1": TaskNode(task_id="t1", title="Implement mod_a", owned_files={"src/mod_a.py"}),
            "t2": TaskNode(task_id="t2", title="Implement mod_b", owned_files={"src/mod_b.py"}),
            "t3": TaskNode(
                task_id="t3",
                title="Implement mod_c",
                owned_files={"src/mod_c.py"},
                depends_on=["t1", "t2"],
            ),
        },
    )
    assert dag.validate_disjoint_waves() == []
    waves = dag.topological_waves()
    assert len(waves) == 2
    assert {n.task_id for n in waves[0]} == {"t1", "t2"}
    assert [n.task_id for n in waves[1]] == ["t3"]

    spec = SimpleNamespace(problem_statement="Build mod_a, mod_b, mod_c")
    executor = _PassExecutor()
    runner = WorktreeSwarmRunner(
        repo_path=repo,
        executor=executor,
        llm_client=_DagMockLLM(),
        per_worker_budget=BudgetTracker(max_tokens=1000, max_calls=2),
        max_concurrency=2,
    )

    # Wave 1: parallel worktrees for t1 and t2
    w1_results = asyncio.run(runner.execute_wave(waves[0], spec, lock))
    assert len(w1_results) == 2
    assert all(r.tests_passed and r.error is None for r in w1_results)
    assert len({r.worktree_path for r in w1_results}) == 2
    assert all(not r.worktree_path.exists() for r in w1_results)

    t1_res = next(r for r in w1_results if r.task_id == "t1")
    assert t1_res.modified_files == ["src/mod_a.py"]
    assert t1_res.tokens_used == 25

    # Merge Wave 1 -> factory/m1-p4 (expected full suite fails until t3 exists, so check branches & lock)
    m1 = WorktreeMerger.merge_wave(repo, "factory/m1-p4", w1_results, lock)
    assert set(m1.merged_branches) == {"darkos/task-t1", "darkos/task-t2"}
    assert m1.conflicts == []
    assert m1.lock_intact is True
    assert not (repo / "src" / "unowned.py").exists()

    # Wave 2: t3 branches from factory/m1-p4 and passes full suite after merge
    w2_results = asyncio.run(runner.execute_wave(waves[1], spec, lock))
    assert len(w2_results) == 1
    assert w2_results[0].tests_passed is True
    assert not w2_results[0].worktree_path.exists()

    m2: MergeReport = WorktreeMerger.merge_wave(repo, "factory/m1-p4", w2_results, lock)
    assert m2.merged_branches == ["darkos/task-t3"]
    assert m2.conflicts == []
    assert m2.lock_intact is True
    assert m2.tests_passed is True
    assert m2.error is None

    # Verify worktree cleanup and branch cleanup
    wt_list = _git(repo, "worktree", "list", "--porcelain")
    assert wt_list.count("worktree ") == 1
    branches = _git(repo, "branch")
    assert "factory/m1-p4" in branches
    assert "darkos/task-" not in branches


def test_subprocess_fallback_and_budget_cleanup(tmp_path: Path) -> None:
    repo = tmp_path / "repo_sub"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@local")
    (repo / "src").mkdir()
    (repo / "test").mkdir()
    (repo / "test" / "test_ok.py").write_text("def test_ok():\n    assert 1 == 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    task = TaskNode(task_id="sub1", title="Write helper", owned_files={"src/helper.py"})
    runner = WorktreeSwarmRunner(
        repo_path=repo,
        executor=None,
        llm_client=lambda t, wt, s: {"files": [{"path": "src/helper.py", "content": "X = 1\n"}]},
        per_worker_budget=BudgetTracker(max_calls=1),
    )
    res = asyncio.run(runner.execute_wave([task], None, None))
    assert len(res) == 1
    assert res[0].tests_passed is True
    assert not res[0].worktree_path.exists()

    # Budget exceeded (max_calls=0 -> BudgetTracker treats <=0? No, BudgetTracker(max_calls=0) raises on first call!)
    exhausted_runner = WorktreeSwarmRunner(
        repo_path=repo,
        executor=None,
        llm_client=_DagMockLLM(),
        per_worker_budget=BudgetTracker(max_calls=0),
    )
    res_budget = asyncio.run(exhausted_runner.execute_wave([task], None, None))
    assert res_budget[0].tests_passed is False
    assert "Budget exceeded" in (res_budget[0].error or "")
    assert not res_budget[0].worktree_path.exists()


def test_merger_detects_conflict_cleanly(tmp_path: Path) -> None:
    repo = tmp_path / "repo_conflict"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "Test")
    _git(repo, "config", "user.email", "test@local")
    (repo / "shared.txt").write_text("base\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "base")

    for br, txt in (("darkos/task-c1", "one\n"), ("darkos/task-c2", "two\n")):
        _git(repo, "checkout", "-b", br, "main")
        (repo / "shared.txt").write_text(txt, encoding="utf-8")
        _git(repo, "add", "shared.txt")
        _git(repo, "commit", "-m", br)
    _git(repo, "checkout", "main")

    results = [
        WorkerResult("c1", "w1", tmp_path, "darkos/task-c1", ["shared.txt"], True, 1, 0.1),
        WorkerResult("c2", "w2", tmp_path, "darkos/task-c2", ["shared.txt"], True, 1, 0.1),
    ]
    report = WorktreeMerger.merge_wave(repo, "factory/conflict", results, None)
    assert report.merged_branches == ["darkos/task-c1"]
    assert "shared.txt" in report.conflicts
    assert report.tests_passed is False
    assert "Merge conflicts detected" in (report.error or "")


def test_merge_wave_suite_timeout_capped_by_budget(tmp_path: Path) -> None:
    """merge_wave passes min(test_timeout, remaining) to the executor so budget caps the merge suite."""
    from darkos.control.run_budget import RunBudget

    repo = tmp_path / "repo_budget_merge"
    repo.mkdir()
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.name", "T")
    _git(repo, "config", "user.email", "t@t")
    (repo / "dummy.py").write_text("pass\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "init")

    _git(repo, "checkout", "-b", "darkos/task-m1")
    (repo / "added.py").write_text("X = 1\n", encoding="utf-8")
    _git(repo, "add", "added.py")
    _git(repo, "commit", "-m", "task m1")
    _git(repo, "checkout", "main")

    received_timeouts: list[float | None] = []

    class _TimeoutCapturingExecutor:
        def run_command(self, cmd: str, cwd: Path, **kw: object) -> SimpleNamespace:
            received_timeouts.append(kw.get("timeout_seconds"))
            return SimpleNamespace(returncode=0, stdout="passed", stderr="")

    result = WorkerResult("m1", "w1", tmp_path, "darkos/task-m1", ["added.py"], True, 0, 0.1)
    # Budget with only 5 seconds remaining; test_timeout is 120 -> should be capped to ~5
    budget = RunBudget(max_seconds=5.0)
    WorktreeMerger.merge_wave(
        repo, "factory/bgt-test", [result], None,
        executor=_TimeoutCapturingExecutor(), test_timeout=120.0, budget=budget,
    )
    assert received_timeouts, "executor must have been called"
    t = received_timeouts[0]
    assert t is not None and t <= 6.0, f"timeout {t!r} not capped to budget remaining (~5s)"


@pytest.mark.parametrize("tracked, blocked", [(True, True), (False, False)])
def test_merge_dirty_check_ignores_untracked_files(tmp_path: Path, tracked: bool, blocked: bool) -> None:
    def git(*args: str) -> None:
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *args],
                       cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q")
    (tmp_path / "a.txt").write_text("a\n", encoding="utf-8")
    git("add", "a.txt")
    git("commit", "-qm", "init")
    (tmp_path / ("a.txt" if tracked else "scratch.txt")).write_text("changed\n", encoding="utf-8")

    report = WorktreeMerger().merge_wave(tmp_path, "factory/x", [])

    assert ("Dirty working tree" in (report.error or "")) is blocked
