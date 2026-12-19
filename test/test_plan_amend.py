"""B3.2: DependencyDiscovered, PlanPatch amendment, bounds, the breach ladder and pipeline requeue."""

import asyncio
from dataclasses import dataclass, field
import hashlib
from pathlib import Path
import subprocess
import sys
import types
from types import SimpleNamespace
from typing import Any, Dict, List, Optional

import pytest

from darkos.control.llm_mock import MockLLMClient
from darkos.control.pipeline_helpers import _serialize_dag, _serialize_worker_result
from darkos.control.plan_amend import (
    AmendBounds, DependencyDiscovered, PlanAmender, amend_from_results, dag_sha256, input_hash, ready_tasks,
)
from darkos.control.planner_dag import PlannerNode, TaskDAG, TaskNode
from darkos.control.red_thread import STAGES, RedThreadLedger
from darkos.control.ship_pipeline import ShipPipeline
from darkos.control.test_synth import TestLockManifest
from darkos.control.worktree_swarm import WorkerResult, WorktreeSwarmRunner, _declared_discovery
from darkos.langs.python_profile import PythonProfile
from darkos.langs.rust_profile import RustProfile
from test_ship_pipeline import git_repo  # noqa: F401

REQS = ("REQ-001", "REQ-002", "REQ-003")


def _node(tid: str, path: str, deps: Optional[List[str]] = None, req: str = "REQ-001") -> TaskNode:
    return TaskNode(tid, tid, owned_files={path}, depends_on=list(deps or []), req_ids=(req,))


def _flat() -> TaskDAG:
    """Planner missed b's need for a: both land in wave 0."""
    return TaskDAG("h", {"a": _node("a", "src/a.py"), "b": _node("b", "src/b.py", req="REQ-002")})


def _chain() -> TaskDAG:
    return TaskDAG("h", {"a": _node("a", "src/a.py"), "b": _node("b", "src/b.py", ["a"], req="REQ-002")})


def _disc(task: str, *paths: str, req: Optional[str] = None) -> DependencyDiscovered:
    return DependencyDiscovered(task, tuple(paths), "ModuleNotFoundError", req)


# --- classification and patches -------------------------------------------------


def test_edge_to_existing_owner_bumps_rev_and_invalidates_consumer() -> None:
    dag = _flat()
    out = PlanAmender(REQS).amend(dag, [_disc("b", "src/a.py")], done=set())
    assert out.accepted and [p.kind for p in out.patches] == ["edge"]
    new = out.dag
    assert (new.plan_rev, new.parent_rev) == (2, 1) and "b needs src/a.py owned by a" in new.reason
    assert new.nodes["b"].depends_on == ["a"] and "src/a.py" in new.nodes["b"].read_only_files
    assert out.invalidated == ("b",) and input_hash(new.nodes["a"]) == input_hash(dag.nodes["a"])
    assert [n.task_id for n in ready_tasks(new, set())] == ["a"]
    assert dag_sha256(new) != dag_sha256(dag)


def test_package_candidate_falls_through_to_owned_path() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "src/a/__init__.py", "src/a.py")], done=set())
    assert out.accepted and out.dag.nodes["b"].depends_on == ["a"]


def test_new_task_for_unowned_traced_need() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "src/util.py", req="REQ-003")], done=set())
    assert out.accepted and out.patches[0].kind == "new_task"
    new_task = out.dag.nodes["dep_src_util_py"]
    assert new_task.owned_files == {"src/util.py"} and new_task.req_ids == ("REQ-003",)
    assert out.dag.nodes["b"].depends_on == ["dep_src_util_py"]


def test_new_task_inherits_consumer_req_when_none_suggested() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "src/util.py")], done=set())
    assert out.accepted and out.dag.nodes["dep_src_util_py"].req_ids == ("REQ-002",)


def test_untraceable_need_is_refused_with_unmet_reqs() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "src/util.py", req="REQ-999")], done={"a"})
    assert not out.accepted and out.dag.plan_rev == 1
    assert any("not traceable" in e for e in out.errors) and out.unmet_req_ids == ("REQ-002",)


def test_protected_test_path_is_not_plannable() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "test/test_x.py", req="REQ-001")], done=set())
    assert not out.accepted and any("no plannable path" in e for e in out.errors)


def test_existing_dependency_is_not_a_discovery() -> None:
    out = PlanAmender(REQS).amend(_chain(), [_disc("b", "src/a.py")], done=set())
    assert not out.accepted and any("already depends" in e for e in out.errors)


def test_cyclic_discovery_collapses_the_cycle() -> None:
    dag = TaskDAG("h", {
        "a": _node("a", "src/a.py"), "m": _node("m", "src/m.py", ["a"], req="REQ-002"),
        "b": _node("b", "src/b.py", ["m"], req="REQ-003"), "z": _node("z", "src/z.py", ["b"]),
    })
    out = PlanAmender(REQS).amend(dag, [_disc("a", "src/b.py")], done=set())
    assert out.accepted and [p.kind for p in out.patches] == ["collapse"] and "cycle" in out.errors[0]
    assert set(out.dag.nodes) == {"merged_a_b_m", "z"}
    merged = out.dag.nodes["merged_a_b_m"]
    assert merged.owned_files == {"src/a.py", "src/m.py", "src/b.py"} and merged.depends_on == []
    assert out.dag.nodes["z"].depends_on == ["merged_a_b_m"]
    assert set(merged.req_ids) == {"REQ-001", "REQ-002", "REQ-003"}


def test_collapse_refused_when_cycle_touches_merged_work() -> None:
    dag = TaskDAG("h", {"a": _node("a", "src/a.py"), "b": _node("b", "src/b.py", ["a"], req="REQ-002"),
                        "c": _node("c", "src/c.py", ["b"], req="REQ-003")})
    out = PlanAmender(REQS).amend(dag, [_disc("b", "src/c.py")], done={"a"})
    assert out.accepted  # cycle b<->c: neither merged, collapse is allowed
    out = PlanAmender(REQS).amend(_chain(), [_disc("a", "src/b.py")], done={"b"})
    assert not out.accepted and any("merged task" in e for e in out.errors)


def test_amendment_may_not_touch_merged_task() -> None:
    dag = TaskDAG("h", {"a": _node("a", "src/a.py"), "b": _node("b", "src/b.py", req="REQ-002"),
                        "c": _node("c", "src/c.py", req="REQ-003")})
    out = PlanAmender(REQS).amend(dag, [_disc("b", "src/c.py")], done={"b"})
    assert not out.accepted and any("merged" in e for e in out.errors)


# --- bounds ---------------------------------------------------------------------


def test_bound_tasks() -> None:
    out = PlanAmender(REQS, AmendBounds(max_tasks=2)).amend(_flat(), [_disc("b", "src/util.py")], done=set())
    assert not out.accepted and any("bound tasks=3" in e for e in out.errors)


def test_bound_tasks_per_req() -> None:
    out = PlanAmender(REQS, AmendBounds(max_tasks_per_req=1)).amend(_flat(), [_disc("b", "src/util.py")], done=set())
    assert not out.accepted and any("tasks_per_req" in e for e in out.errors)


def test_bound_churn() -> None:
    out = PlanAmender(REQS, AmendBounds(max_churn=1)).amend(_flat(), [_disc("b", "src/util.py")], done=set())
    assert not out.accepted and any("churn" in e for e in out.errors)


def test_bound_replans_stall_and_attempts() -> None:
    am = PlanAmender(REQS, AmendBounds(max_replans=10, max_stall=2, max_attempts=10))
    dag = _flat()
    assert am.amend(dag, [_disc("b", "src/a.py")], set()).accepted
    assert am.amend(dag, [_disc("b", "src/a.py")], set()).accepted
    out = am.amend(dag, [_disc("b", "src/a.py")], set())
    assert not out.accepted and out.errors == ["bound stall=3 exceeds 2"]
    am = PlanAmender(REQS, AmendBounds(max_attempts=1, max_stall=9))
    am.amend(dag, [_disc("b", "src/a.py")], set())
    am.note_progress(1)
    assert am.stall == 0
    assert am.amend(dag, [_disc("b", "src/a.py")], set()).errors == ["bound attempts[b]=2 exceeds 1"]
    am = PlanAmender(REQS, AmendBounds(max_replans=0))
    assert am.amend(dag, [_disc("b", "src/a.py")], set()).errors == ["bound replans=1 exceeds 0"]


def test_width_bound_only_rejects_new_breaches() -> None:
    wide = TaskDAG("h", {f"t{i}": _node(f"t{i}", f"src/t{i}.py") for i in range(5)})
    out = PlanAmender(REQS, AmendBounds(max_width=4)).amend(wide, [_disc("t4", "src/t0.py")], done=set())
    assert out.accepted  # width drops 5 -> 4


# --- events and serialization ---------------------------------------------------


def test_amend_from_results_emits_ledger_events() -> None:
    events: List[tuple] = []
    res = SimpleNamespace(task_id="b", discovery=_disc("b", "src/a.py"))
    new, notes = amend_from_results(PlanAmender(REQS), _flat(), [res], set(), lambda n, p: events.append((n, p)))
    assert new is not None and new.plan_rev == 2 and notes == []
    assert [n for n, _ in events] == ["dependency_discovered", "plan_amend", "task_invalidated"]
    amend = events[1][1]
    assert amend["status"] == "reconciled" and amend["kinds"] == ["edge"] and amend["plan_rev"] == 2
    assert events[2][1]["task_id"] == "b" and events[2][1]["req_ids"] == ["REQ-002"]


def test_amend_from_results_ignores_plain_failures_and_reports_refusals() -> None:
    plain = SimpleNamespace(task_id="b", discovery=None)
    assert amend_from_results(PlanAmender(REQS), _flat(), [plain], set(), lambda *_: None) == (None, [])
    bad = SimpleNamespace(task_id="b", discovery=_disc("b", "src/u.py", req="REQ-404"))
    new, errs = amend_from_results(PlanAmender(REQS), _flat(), [bad], set(), lambda *_: None)
    assert new is None and errs[-1] == "plan amendment refused; unmet requirements: REQ-001, REQ-002"


def test_ledger_accepts_amendment_stages(tmp_path: Path) -> None:
    assert {"dependency_discovered", "plan_amend", "task_invalidated"} <= set(STAGES)
    led = RedThreadLedger(tmp_path, "r")
    for stage in ("dependency_discovered", "plan_amend", "task_invalidated"):
        led.append(anchor_id="a", spec_hash="s", stage=stage, status="drifting", req_ids=["REQ-001"])  # type: ignore[arg-type]
    assert led.verify_chain()[0] and [e.stage for e in led.trace("REQ-001")][-1] == "task_invalidated"


def test_serializers_carry_amendment_fields() -> None:
    out = PlanAmender(REQS).amend(_flat(), [_disc("b", "src/a.py")], set())
    ser = _serialize_dag(out.dag)
    assert ser["plan_rev"] == 2 and ser["parent_rev"] == 1 and ser["reason"]
    r = WorkerResult("b", "w", Path("."), "br", [], False, 0, 0.0, discovery=_disc("b", "src/a.py"))
    assert _serialize_worker_result(r)["discovery"] == {"need_paths": ["src/a.py"], "evidence": "ModuleNotFoundError", "suggested_req": None}


# --- worker-side detection ------------------------------------------------------


def test_profiles_parse_missing_imports() -> None:
    py = PythonProfile().missing_dependency_paths(
        "E   ModuleNotFoundError: No module named 'src.mod_a'\nE   ImportError: cannot import name 'f' from 'pkg.util' (x)"
    )
    assert py == ("src/mod_a.py", "src/mod_a/__init__.py", "pkg/util.py", "pkg/util/__init__.py")
    rs = RustProfile().missing_dependency_paths("error[E0432]: unresolved import `crate::count`")
    assert rs == ("src/count.rs", "src/count/mod.rs")
    assert PythonProfile().missing_dependency_paths("AssertionError") == ()


def test_declared_discovery_is_sanitized() -> None:
    d = _declared_discovery({"dependency_discovered": {"need_paths": ["./src/a.py", "../x", "/etc/p"], "suggested_req": "REQ-2"}}, "b")
    assert d == DependencyDiscovered("b", ("src/a.py",), "", "REQ-2")
    assert _declared_discovery({"dependency_discovered": {"need_paths": ["../x"]}}, "b") is None
    assert _declared_discovery({"files": []}, "b") is None


_TESTS = (
    "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
    "def test_req_001_a():\n    from src.mod_a import val_a\n    assert val_a() == 1\n\n"
    "def test_req_002_b():\n    from src.mod_b import val_b\n    assert val_b() == 2\n"
)


def _git(repo: Path, *a: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *a], check=True, capture_output=True, text=True).stdout.strip()


def test_worker_reports_missing_module_as_discovery(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "test").mkdir()
    (repo / "src" / "__init__.py").write_text("")
    (repo / "test" / "test_acceptance.py").write_text(_TESTS)
    _git(tmp_path, "init", "-q", "-b", "main", str(repo))
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "add", ".")
    _git(repo, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    rel = "test/test_acceptance.py"
    lock = TestLockManifest(hashes={rel: hashlib.sha256(_TESTS.encode()).hexdigest()}, red_failed_count=2, red_command="",
                            req_coverage={"REQ-001": (f"{rel}::test_req_001_a",), "REQ-002": (f"{rel}::test_req_002_b",)})

    def llm(task: Any, _wt: Path, _spec: Any) -> Any:
        src = {"a": "def val_a():\n    return 1\n", "b": "from src.mod_a import val_a\n\ndef val_b():\n    return val_a() + 1\n"}
        return {"files": [{"path": f"src/mod_{task.task_id}.py", "content": src[task.task_id]}]}

    dag = TaskDAG("h", {"a": _node("a", "src/mod_a.py"), "b": _node("b", "src/mod_b.py", req="REQ-002")})
    runner = WorktreeSwarmRunner(repo, llm_client=llm, profile=PythonProfile(), test_timeout=60)
    ra, rb = asyncio.run(runner.execute_wave(ready_tasks(dag, set()), SimpleNamespace(problem_statement="x"), lock))
    assert ra.tests_passed and ra.discovery is None
    assert not rb.tests_passed and rb.discovery is not None
    assert rb.discovery.need_paths[0] == "src/mod_a.py" and "mod_a" in rb.discovery.evidence
    assert rb.error.startswith("dependency_discovered: src/mod_a.py")


# --- pipeline requeue -----------------------------------------------------------


def _install(monkeypatch: pytest.MonkeyPatch, dag: TaskDAG, discover: Dict[str, DependencyDiscovered]) -> List[List[str]]:
    """Stub phases 4-5; a task in ``discover`` fails once with that discovery, then passes."""
    waves: List[List[str]] = []
    pending = dict(discover)

    @dataclass
    class _Res:
        task_id: str
        tests_passed: bool
        error: Any = None
        discovery: Any = None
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
                d = pending.pop(n.task_id, None)
                out.append(_Res(n.task_id, d is None, None if d is None else "dependency_discovered", d))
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


def _ship(repo: Path, events: List[str]) -> Dict[str, Any]:
    pipe = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False, on_event=lambda n, _p: events.append(n))
    return pipe.run(repo, milestone="M99", phase="Phase 1", instruction="")


def test_pipeline_requeues_discovering_task_and_ships_at_rev_2(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waves = _install(monkeypatch, _flat(), {"b": _disc("b", "src/a.py")})
    events: List[str] = []
    state = _ship(git_repo, events)
    assert state["status"] == "shipped", state
    assert waves == [["a", "b"], ["b"]]
    assert state["task_dag"]["plan_rev"] == 2 and state["task_dag"]["nodes"]["b"]["depends_on"] == ["a"]
    assert events.count("worktree_swarm") == 2
    assert events[events.index("dependency_discovered"):events.index("dependency_discovered") + 3] == [
        "dependency_discovered", "plan_amend", "task_invalidated",
    ]
    assert any("Plan amended to rev 2" in h for h in state["history"])


def test_pipeline_collapses_cyclic_discovery_and_ships(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    waves = _install(monkeypatch, _chain(), {"a": _disc("a", "src/b.py")})
    state = _ship(git_repo, [])
    assert state["status"] == "shipped", state
    assert waves == [["a"], ["merged_a_b"]]
    assert list(state["task_dag"]["nodes"]) == ["merged_a_b"] and state["task_dag"]["plan_rev"] == 2


def test_pipeline_halts_on_untraceable_discovery(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _install(monkeypatch, _flat(), {"b": _disc("b", "src/zzz.py", req="REQ-999")})
    events: List[str] = []
    state = _ship(git_repo, events)
    assert state["status"] == "halted"
    assert any("unmet requirements:" in e and "REQ-002" in e for e in state["errors"]), state["errors"]
    assert "plan_amend" in events and "release_packager" not in events
