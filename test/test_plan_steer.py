"""B3.4: operator constraints become REQ-traced plan revisions; `darkos watch --plan` shows the graph."""

import argparse
from dataclasses import dataclass, field, replace
from pathlib import Path
import sys
import types
from types import SimpleNamespace
from typing import Any, Dict, List, Set, Tuple

import pytest

from darkos.commands.steer_cmd import SteerCommand, WatchCommand
from darkos.control.context_collector import build_worker_prompt
from darkos.control.llm_mock import MockLLMClient
from darkos.control.plan_amend import PlanAmender, input_hash
from darkos.control.plan_steer import MAX_CONSTRAINTS_PER_TASK, PlanSteering, plan_snapshot
from darkos.control.planner_dag import PlannerNode, TaskDAG, TaskNode
from darkos.control.ship_pipeline import ShipPipeline
from darkos.steer import RunDir
from darkos.steer.plan_view import render_plan
from test_ship_pipeline import git_repo  # noqa: F401

REQS = ("REQ-001", "REQ-002")


def _dag() -> TaskDAG:
    return TaskDAG("h", {
        "a": TaskNode("a", "A", owned_files={"src/a.py"}, req_ids=("REQ-001",)),
        "b": TaskNode("b", "B", owned_files={"src/b.py"}, depends_on=["a"], req_ids=("REQ-002",)),
        "c": TaskNode("c", "C", owned_files={"src/c.py"}, depends_on=["a"], req_ids=("REQ-001",)),
    })


def _rec(req: str, msg: str, sid: str = "s-1") -> Dict[str, Any]:
    return {"id": sid, "req": req, "message": msg, "action": "constrain"}


class _Events:
    def __init__(self) -> None:
        self.items: List[Tuple[str, Dict[str, Any]]] = []

    def __call__(self, node: str, payload: Dict[str, Any]) -> None:
        self.items.append((node, payload))

    def kinds(self) -> List[str]:
        return [k for k, _ in self.items]

    def last(self, kind: str) -> Dict[str, Any]:
        return [p for k, p in self.items if k == kind][-1]


# --- PlanSteering ---------------------------------------------------------------


def test_constraint_becomes_next_rev_on_pending_req_tasks() -> None:
    recs = [_rec("req-001", "use  argparse,\nnot click")]
    steer, ev = PlanSteering(lambda: recs, REQS), _Events()
    new = steer.poll(_dag(), set(), ev)
    assert new is not None and (new.plan_rev, new.parent_rev) == (2, 1)
    assert new.nodes["a"].constraints == new.nodes["c"].constraints == ("use argparse, not click",)
    assert new.nodes["b"].constraints == ()
    p = ev.last("plan_amend")
    assert p["kinds"] == ["constrain"] and p["steer_ids"] == ["s-1"] and p["req_ids"] == ["REQ-001"]
    assert p["constrained_tasks"] == ["a", "c"] and p["status"] == "reconciled" and p["plan_sha256"] != p["parent_sha256"]
    assert "steer s-1: REQ-001 constraint" in new.reason


def test_merged_tasks_are_skipped_not_unmerged() -> None:
    ev = _Events()
    new = PlanSteering(lambda: [_rec("REQ-001", "log at debug")], REQS).poll(_dag(), {"a"}, ev)
    assert new is not None and new.nodes["a"].constraints == () and new.nodes["c"].constraints == ("log at debug",)
    assert ev.last("plan_amend")["skipped_merged"] == ["a"]


@pytest.mark.parametrize("req,msg,done,why", [
    ("REQ-009", "x", set(), "not a requirement"),
    ("REQ-001", "x", {"a", "c"}, "already merged"),
    ("REQ-001", "   ", set(), "empty constraint"),
])
def test_rejected_constraint_leaves_plan_alone(req: str, msg: str, done: Set[str], why: str) -> None:
    ev = _Events()
    assert PlanSteering(lambda: [_rec(req, msg)], REQS).poll(_dag(), done, ev) is None
    assert ev.kinds() == ["steer_rejected"] and why in ev.last("steer_rejected")["reason"]


def test_req_without_any_task_is_rejected() -> None:
    ev = _Events()
    assert PlanSteering(lambda: [_rec("REQ-003", "x")], REQS + ("REQ-003",)).poll(_dag(), set(), ev) is None
    assert "no task carries REQ-003" in ev.last("steer_rejected")["reason"]


def test_each_record_is_folded_once_and_batches_share_a_rev() -> None:
    recs = [_rec("REQ-001", "one", "s-1"), _rec("REQ-002", "two", "s-2")]
    steer = PlanSteering(lambda: recs, REQS)
    new = steer.poll(_dag(), set(), _Events())
    assert new is not None and new.plan_rev == 2 and new.nodes["b"].constraints == ("two",)
    assert steer.poll(new, set(), _Events()) is None


def test_constraints_per_task_bound() -> None:
    a = TaskNode("a", "A", owned_files={"src/a.py"}, req_ids=("REQ-001",),
                 constraints=tuple(f"c{i}" for i in range(MAX_CONSTRAINTS_PER_TASK)))
    ev = _Events()
    assert PlanSteering(lambda: [_rec("REQ-001", "more")], REQS).poll(TaskDAG("h", {"a": a}), set(), ev) is None
    assert "constraints_per_task" in ev.last("steer_rejected")["reason"]


def test_no_source_means_no_steering() -> None:
    assert PlanSteering(None, REQS).poll(_dag(), set(), _Events()) is None


def test_stamp_carries_constraints_to_split_subtasks_but_not_merged() -> None:
    t = TaskNode("t", "T", owned_files={"src/a.py", "src/b.py"}, req_ids=REQS)
    dag = TaskDAG("h", {"t": t, "m": TaskNode("m", "M", owned_files={"src/m.py"}, req_ids=("REQ-002",))})
    steer = PlanSteering(lambda: [_rec("REQ-002", "pure functions")], REQS)
    dag = steer.poll(dag, {"m"}, _Events()) or dag
    texts = {"REQ-001": "Implement `src/a.py`.", "REQ-002": "Implement `src/b.py`."}
    split = PlanAmender(REQS, req_texts=texts).amend(dag, [], {"m"}, splits=[("t", "tests failed")])
    assert split.accepted
    stamped = steer.stamp(split.dag, {"m"})
    assert stamped.nodes["t.2"].constraints == ("pure functions",) and stamped.nodes["t.1"].constraints == ()
    assert stamped.nodes["m"].constraints == () and stamped.plan_rev == split.dag.plan_rev
    assert steer.stamp(stamped, {"m"}) is stamped


def test_input_hash_tracks_constraints_and_is_stable_without_them() -> None:
    t = TaskNode("t", "T", owned_files={"a.py"}, req_ids=("REQ-001",))
    assert input_hash(t) == input_hash(replace(t, title="other"))
    assert input_hash(t) != input_hash(replace(t, constraints=("x",)))


def test_plan_snapshot_lists_waves_and_constraints() -> None:
    dag = PlanSteering(lambda: [_rec("REQ-002", "be strict")], REQS).poll(_dag(), {"a"}, _Events())
    assert dag is not None
    snap = plan_snapshot(dag, {"a"})
    by_id = {n["id"]: n for n in snap["nodes"]}
    assert snap["plan_rev"] == 2 and snap["parent_rev"] == 1 and snap["done"] == ["a"]
    assert by_id["a"]["wave"] == 0 and by_id["b"]["wave"] == 1 and by_id["b"]["constraints"] == ["be strict"]


# --- worker prompt --------------------------------------------------------------


def test_worker_prompt_lists_constraints(tmp_path: Path) -> None:
    t = TaskNode("t", "T", owned_files={"a.py"}, req_ids=("REQ-001",), constraints=("use argparse",))
    prompt = build_worker_prompt(tmp_path, t, {"problem_statement": "p"})
    assert "Operator constraints" in prompt and "- use argparse" in prompt
    bare = build_worker_prompt(tmp_path, TaskNode("t", "T", owned_files={"a.py"}), {"problem_statement": "p"})
    assert "Operator constraints" not in bare


# --- run dir and CLI ------------------------------------------------------------


def _ns(**kw: Any) -> argparse.Namespace:
    base = dict(run=None, project=None, follow=False, since=0, as_json=False, poll=0.01, plan=False,
                pause=False, resume=False, halt=False, message="", author="operator", req=None)
    base.update(kw)
    return argparse.Namespace(**base)


def test_run_dir_constrain_records_req_and_stays_out_of_guidance(tmp_path: Path) -> None:
    run = RunDir.create(tmp_path, "r")
    with pytest.raises(ValueError):
        run.steer("x", "constrain", req="nope")
    with pytest.raises(ValueError):
        run.steer("", "constrain", req="REQ-001")
    rec = run.steer("keep it small", "constrain", req="req-004")
    assert rec["req"] == "REQ-004" and run.pending_constraints() == [rec]
    assert run.pending_guidance() == []
    assert run.events()[-1]["payload"]["req"] == "REQ-004"


def test_cli_steer_req(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    run = RunDir.create(tmp_path, "r")
    cmd = SteerCommand()
    assert cmd.execute(_ns(project=tmp_path, req="REQ-002")) == 2
    assert cmd.execute(_ns(project=tmp_path, req="bad", message="x")) == 2
    assert cmd.execute(_ns(project=tmp_path, req="REQ-002", message="no globals")) == 0
    assert "constrain on REQ-002" in capsys.readouterr().out
    assert run.pending_constraints()[0]["message"] == "no globals"


def test_render_plan_and_watch_plan(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert render_plan([]) == "No plan recorded yet."
    run = RunDir.create(tmp_path, "r")
    run.emit("plan_graph", plan_snapshot(_dag(), set()))
    run.emit("worktree_swarm", {"wave": 0, "merged": True, "merged_tasks": ["a"]})
    rev2 = PlanSteering(lambda: [_rec("REQ-002", "be strict")], REQS).poll(_dag(), {"a"}, _Events())
    assert rev2 is not None
    run.emit("plan_graph", plan_snapshot(rev2, {"a"}))
    run.emit("steer_rejected", {"id": "s-9", "req": "REQ-009", "reason": "REQ-009 is not a requirement of this spec"})
    view = render_plan(run.events())
    assert "rev 1: planner" in view and "rev 2 (from rev 1): steer s-1: REQ-002 constraint" in view
    assert "Plan rev 2: 3 task(s), 1 merged" in view and "[x] a  REQ-001" in view
    assert "[ ] b  REQ-002  src/b.py  after a" in view and "constraint: be strict" in view
    assert "s-9 REQ-009: REQ-009 is not a requirement" in view
    capsys.readouterr()
    assert WatchCommand().execute(_ns(project=tmp_path, plan=True)) == 0
    assert capsys.readouterr().out.strip() == view


# --- pipeline -------------------------------------------------------------------


def _install(monkeypatch: pytest.MonkeyPatch, dag: TaskDAG, fail_once: Set[str]) -> Tuple[List[List[TaskNode]], List[int]]:
    waves: List[List[TaskNode]] = []
    revs: List[int] = []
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
            self.plan_rev = k.get("plan_rev", 1)

        async def execute_wave(self, wave: Any, spec: Any, lock: Any) -> List[_Res]:
            waves.append(list(wave))
            revs.append(self.plan_rev)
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
    return waves, revs


def test_pipeline_folds_constraint_before_first_wave_and_into_split(git_repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    dag = TaskDAG("h", {"t": TaskNode("t", "Calc", owned_files={"src/calc.py", "src/z.py"}, req_ids=REQS)})
    waves, revs = _install(monkeypatch, dag, {"t"})
    ev = _Events()
    pipe = ShipPipeline(allow_mock_smt=True, llm_client=MockLLMClient(), sign=False, on_event=ev,
                        steer_source=lambda: [_rec("REQ-002", "no global state")])
    state = pipe.run(git_repo, milestone="M99", phase="Phase 1", instruction="")
    assert state["status"] == "shipped", state
    assert waves[0][0].task_id == "t" and waves[0][0].constraints == ("no global state",)
    later = [n for w in waves[1:] for n in w]
    assert [n.task_id for n in later] == ["t.1", "t.2"]
    assert all(n.constraints == (("no global state",) if "REQ-002" in n.req_ids else ()) for n in later)
    assert revs == [2, 3, 3] and state["task_dag"]["plan_rev"] == 3
    graphs = [p for k, p in ev.items if k == "plan_graph"]
    assert [g["plan_rev"] for g in graphs] == [1, 2, 3]
    assert [p["kinds"] for k, p in ev.items if k == "plan_amend"] == [["constrain"], ["split"]]
    assert ev.last("worktree_swarm")["merged_tasks"] == ["t.2"]
