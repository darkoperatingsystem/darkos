"""B3.3: ADaPT as-needed split, critical-path time feasibility, complexity and the worker LOC cap."""

import asyncio
from dataclasses import dataclass, field
import hashlib
import math
from pathlib import Path
import subprocess
import sys
import types
from types import SimpleNamespace
from typing import Any, List, Set

import pytest

from darkos.control.llm_mock import MockLLMClient
from darkos.control.plan_amend import (
    AmendBounds, DependencyDiscovered, PlanAmender, TimeFeasibility, amend_from_results, complexity,
    critical_path_tasks, ready_tasks,
)
from darkos.control.planner_dag import PlannerNode, TaskDAG, TaskNode
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.test_synth import TestLockManifest
from darkos.control.worktree_swarm import WorktreeSwarmRunner
from darkos.langs.python_profile import PythonProfile
from test_ship_pipeline import git_repo  # noqa: F401

REQS = ("REQ-001", "REQ-002")
TEXTS = {"REQ-001": "Implement `src/a.py` helpers.", "REQ-002": "Implement `src/b.py` on top of a."}


def _two_file(decomp_depth: int = 0) -> TaskDAG:
    t = TaskNode("t", "Build", owned_files={"src/a.py", "src/b.py"}, req_ids=REQS, estimated_loc=200,
                 decomp_depth=decomp_depth)
    u = TaskNode("u", "Use", owned_files={"src/u.py"}, depends_on=["t"], req_ids=("REQ-001",))
    return TaskDAG("h", {"t": t, "u": u})


def _fail(tid: str, error: str = "tests failed") -> SimpleNamespace:
    return SimpleNamespace(task_id=tid, discovery=None, error=error)


# --- split ----------------------------------------------------------------------


def test_split_builds_chain_by_req_file_mentions() -> None:
    out = PlanAmender(REQS, req_texts=TEXTS).amend(_two_file(), [], done=set(), splits=[("t", "tests failed")])
    assert out.accepted and [p.kind for p in out.patches] == ["split"]
    nodes = out.dag.nodes
    assert set(nodes) == {"t.1", "t.2", "u"} and out.dag.plan_rev == 2
    t1, t2 = nodes["t.1"], nodes["t.2"]
    assert (t1.owned_files, t1.req_ids, t1.depends_on) == ({"src/a.py"}, ("REQ-001",), [])
    assert (t2.owned_files, t2.req_ids, t2.depends_on) == ({"src/b.py"}, ("REQ-002",), ["t.1"])
    assert t2.read_only_files == {"src/a.py"} and t1.decomp_depth == t2.decomp_depth == 1
    assert nodes["u"].depends_on == ["t.2"]
    assert [n.task_id for n in ready_tasks(out.dag, set())] == ["t.1"]


def test_req_without_file_mention_goes_to_last_subtask_and_empty_groups_fold() -> None:
    am = PlanAmender(REQS, req_texts={"REQ-001": "Implement `src/a.py`.", "REQ-002": "No paths here."})
    patch = am.split_patch(_two_file(), "t", "x")
    assert [(s.owned_files, s.req_ids) for s in patch.split[1]] == [({"src/a.py"}, ("REQ-001",)), ({"src/b.py"}, ("REQ-002",))]
    am = PlanAmender(REQS, req_texts={"REQ-001": "Implement `src/b.py`.", "REQ-002": "Also `src/b.py`."})
    assert not am.can_split(_two_file(), "t")  # both REQs land on b; a folds into it -> one group


def test_cannot_split_single_req_single_file_or_unknown_task() -> None:
    one_req = TaskDAG("h", {"t": TaskNode("t", "t", owned_files={"src/a.py", "src/b.py"}, req_ids=("REQ-001",))})
    assert not PlanAmender(REQS, req_texts=TEXTS).can_split(one_req, "t")
    one_file = TaskDAG("h", {"t": TaskNode("t", "t", owned_files={"src/a.py"}, req_ids=REQS)})
    assert not PlanAmender(REQS, req_texts=TEXTS).can_split(one_file, "t")
    assert not PlanAmender(REQS, req_texts=TEXTS).can_split(one_file, "nope")


def test_decomp_depth_bound() -> None:
    am = PlanAmender(REQS, req_texts=TEXTS)
    assert am.can_split(_two_file(decomp_depth=1), "t")
    out = am.amend(_two_file(decomp_depth=2), [], set(), splits=[("t", "x")])
    assert not out.accepted and any("decomp_depth" in e for e in out.errors)
    assert not PlanAmender(REQS, AmendBounds(max_decomp_depth=0), req_texts=TEXTS).can_split(_two_file(), "t")


def test_split_counts_toward_attempts() -> None:
    am = PlanAmender(REQS, AmendBounds(max_attempts=0), req_texts=TEXTS)
    out = am.amend(_two_file(), [], set(), splits=[("t", "x")])
    assert not out.accepted and out.errors == ["bound attempts[t]=1 exceeds 0"]


def test_amend_from_results_splits_plain_failure_and_reports_complexity() -> None:
    events: List[tuple] = []
    new, notes = amend_from_results(PlanAmender(REQS, req_texts=TEXTS), _two_file(), [_fail("t")], set(),
                                    lambda n, p: events.append((n, p)))
    assert new is not None and set(new.nodes) == {"t.1", "t.2", "u"} and notes == []
    amend = next(p for n, p in events if n == "plan_amend")
    assert amend["kinds"] == ["split"] and amend["complexity"] == complexity(new)


@pytest.mark.parametrize("error", ["GateLockViolationError: immutable gate path", "gate lock touched", "BudgetExceededError"])
def test_gate_and_budget_failures_are_never_split(error: str) -> None:
    events: List[tuple] = []
    out = amend_from_results(PlanAmender(REQS, req_texts=TEXTS), _two_file(), [_fail("t", error)], set(),
                             lambda n, p: events.append((n, p)))
    assert out == (None, []) and events == []


def test_unsplittable_failure_halts_without_events() -> None:
    one_file = TaskDAG("h", {"t": TaskNode("t", "t", owned_files={"src/a.py"}, req_ids=REQS)})
    events: List[tuple] = []
    assert amend_from_results(PlanAmender(REQS), one_file, [_fail("t")], set(), lambda n, p: events.append((n, p))) == (None, [])
    assert events == []


# --- feasibility and complexity -------------------------------------------------


def _line(n: int) -> TaskDAG:
    return TaskDAG("h", {f"t{i}": TaskNode(f"t{i}", f"t{i}", owned_files={f"src/t{i}.py"},
                                           depends_on=[f"t{i - 1}"] if i else [], req_ids=("REQ-001",))
                         for i in range(n)})


def test_critical_path_counts_unfinished_tasks_only() -> None:
    assert critical_path_tasks(_line(3), set()) == 3
    assert critical_path_tasks(_line(3), {"t0"}) == 2
    assert critical_path_tasks(TaskDAG("h", {}), set()) == 0


def test_complexity_score() -> None:
    assert complexity(_line(3)) == round(3 + 2 + 3 * 120 / 250, 2)


def test_time_feasibility_uses_measured_durations() -> None:
    feas = TimeFeasibility(SimpleNamespace(remaining_seconds=lambda: 100))
    assert feas(_line(1), set()) is not None  # default 120s x 1.5 > 100s
    feas.note([20, 0, -1])
    assert feas.durations == [20.0] and feas(_line(3), set()) is None  # 1.5 x 3 x 20 = 90 <= 100
    feas.note([60])
    why = feas(_line(2), set())
    assert why is not None and why.startswith("infeasible: 2 task(s)") and "> 100s left" in why


def test_time_feasibility_skips_without_time_budget() -> None:
    assert TimeFeasibility(SimpleNamespace(remaining_seconds=lambda: math.inf))(_line(50), set()) is None
    assert TimeFeasibility(None)(_line(50), set()) is None


def test_infeasible_amendment_is_refused_even_after_collapse() -> None:
    def never(_dag: TaskDAG, _done: Set[str]) -> str:
        return "infeasible: test"

    flat = TaskDAG("h", {"a": TaskNode("a", "a", owned_files={"src/a.py"}, req_ids=("REQ-001",)),
                         "b": TaskNode("b", "b", owned_files={"src/b.py"}, req_ids=("REQ-002",))})
    out = PlanAmender(REQS, feasibility=never).amend(flat, [DependencyDiscovered("b", ("src/a.py",), "e")], set())
    assert not out.accepted and "infeasible: test" in out.errors and out.dag.plan_rev == 1


# --- worker LOC cap -------------------------------------------------------------

_TESTS = (
    "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
    "def test_req_001_a():\n    from src.mod_a import val_a\n    assert val_a() == 1\n"
)


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> tuple:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "test").mkdir()
    (repo / "src" / "__init__.py").write_text("")
    (repo / "test" / "test_acceptance.py").write_text(_TESTS)
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    rel = "test/test_acceptance.py"
    lock = TestLockManifest(hashes={rel: hashlib.sha256(_TESTS.encode()).hexdigest()}, red_failed_count=1, red_command="",
                            req_coverage={"REQ-001": (f"{rel}::test_req_001_a",)})
    return repo, lock


def _padded(body: str, lines: int) -> str:
    return body + "".join(f"# pad {i}\n" for i in range(lines - body.count("\n")))


def _run_worker(tmp_path: Path, owned: Set[str], files: dict) -> Any:
    repo, lock = _repo(tmp_path)

    def llm(_task: Any, _wt: Path, _spec: Any) -> Any:
        return {"files": [{"path": p, "content": c} for p, c in files.items()]}

    task = TaskNode("t", "t", owned_files=owned, req_ids=("REQ-001",))
    runner = WorktreeSwarmRunner(repo, llm_client=llm, profile=PythonProfile(), test_timeout=60)
    (res,) = asyncio.run(runner.execute_wave([task], SimpleNamespace(problem_statement="x"), lock))
    return res


def test_worker_fails_multi_file_task_over_loc_cap(tmp_path: Path) -> None:
    a = _padded("def val_a():\n    return 1\n", 140)
    res = _run_worker(tmp_path, {"src/mod_a.py", "src/mod_b.py"}, {"src/mod_a.py": a, "src/mod_b.py": _padded("", 140)})
    assert not res.tests_passed and res.error.startswith("loc_cap: wrote 280 lines")


def test_worker_only_warns_for_single_file_over_loc_cap(tmp_path: Path) -> None:
    res = _run_worker(tmp_path, {"src/mod_a.py"}, {"src/mod_a.py": _padded("def val_a():\n    return 1\n", 300)})
    assert not (res.error or "").startswith("loc_cap") and res.tests_passed


# --- pipeline -------------------------------------------------------------------


def _install_failing(monkeypatch: pytest.MonkeyPatch, dag: TaskDAG, fail_once: Set[str]) -> List[List[str]]:
    """Stub phases 4-5; a task in ``fail_once`` fails plainly the first time it runs."""
    waves: List[List[str]] = []
    pending = set(fail_once)

    @dataclass
    class _Res:
        task_id: str
        tests_passed: bool
        error: Any = None
        discovery: Any = None
        duration_seconds: float = 1.0
        worktree_path: Path = Path(".")
        branch_name: str = ""
        modified_files: List[str] = field(default_factory=list)

    class _Runner:
        def __init__(self, *a: Any, **k: Any) -> None:
            pass

        async def execute_wave(self, wave: Any, spec: Any, lock: Any) -> List[_Res]:
            waves.append([n.task_id for n in wave])
            out = []
            for n in wave:
                failed = n.task_id in pending
                pending.discard(n.task_id)
                out.append(_Res(n.task_id, not failed, "tests failed" if failed else None))
            return out

    class _Merger:
        def merge_wave(self, *a: Any, **k: Any) -> Any:
            return SimpleNamespace(success=True, conflicts=[])

    class _Packager:
        def package(self, repo_path: Any, milestone: str, phase: str, test_results: Any, sign: bool = True) -> Any:
            return SimpleNamespace(branch="factory/x", commit_sha="abc1234", errors=[])

    for name, attr, cls in (("worktree_swarm", "WorktreeSwarmRunner", _Runner), ("worktree_merge", "WorktreeMerger", _Merger),
                            ("release_packager", "ReleasePackager", _Packager)):
        mod = types.ModuleType(f"darkos.control.{name}")
        setattr(mod, attr, cls)
        monkeypatch.setitem(sys.modules, f"darkos.control.{name}", mod)
    monkeypatch.setattr(PlannerNode, "plan", lambda self, spec, llm_client=None: dag)
    return waves


def test_pipeline_splits_failed_multi_file_task_and_ships(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dag = TaskDAG("h", {"t": TaskNode("t", "Calc", owned_files={"src/calc.py", "src/z.py"}, req_ids=REQS)})
    waves = _install_failing(monkeypatch, dag, {"t"})
    events: List[str] = []
    pipe = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False, on_event=lambda n, _p: events.append(n))
    state = pipe.run(git_repo, milestone="M99", phase="Phase 1", instruction="")
    assert state["status"] == "shipped", state
    assert waves == [["t"], ["t.1"], ["t.2"]]
    assert state["task_dag"]["plan_rev"] == 2 and "plan_amend" in events
