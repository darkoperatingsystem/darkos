"""B3.0/B3.1: REQ-tagged test names, per-task test slices, commit trailers and multi-wave plans."""

import asyncio
import hashlib
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Any, List

import pytest

from darkos.control.plan_slices import commit_message, commit_trailers, cumulative_slice
from darkos.control.plan_slices import test_slice_for as slice_for
from darkos.control.planner_dag import TaskDAG, TaskNode, collapse_dag
from darkos.control.pipeline_helpers import _serialize_dag, _serialize_worker_result
from darkos.control.test_synth import TestLockManifest
from darkos.control.worktree_merge import WorktreeMerger
from darkos.control.worktree_swarm import WorkerResult, WorktreeSwarmRunner
from darkos.langs.base import req_token, symbol_covers_req
from darkos.langs.python_profile import PythonProfile
from darkos.langs.rust_profile import RustProfile

SPEC = {"title": "Widgets", "acceptance_criteria": ["REQ-001: create widget", "REQ-002: list widgets"]}


# --- naming and coverage ------------------------------------------------------


def test_req_token_normalizes() -> None:
    assert req_token("REQ-001") == "req_001"
    assert req_token(" req.12 ") == "req_12"


@pytest.mark.parametrize(
    ("symbol", "rid", "ordinal", "expected"),
    [
        ("test/t.py::test_req_001_create", "REQ-001", 1, True),
        ("tests/a.rs::req_001_create", "REQ-001", 1, True),
        ("test/t.py::test_acceptance_01_create", "REQ-009", 1, True),
        ("test/t.py::test_req_10_create", "REQ-1", 1, False),
        ("test/t.py::test_req_1_create", "REQ-1", 1, True),
        ("test/t.py::test_req_0011_x", "REQ-001", 1, False),
        ("test/t.py::test_other", "REQ-001", 2, False),
    ],
)
def test_symbol_covers_req_respects_token_boundaries(symbol: str, rid: str, ordinal: int, expected: bool) -> None:
    assert symbol_covers_req(symbol, rid, ordinal) is expected


def test_python_deterministic_tests_carry_req_names(tmp_path: Path) -> None:
    prof = PythonProfile()
    rel, content = prof.deterministic_tests(SPEC)
    assert "def test_req_001_create_widget(" in content and "def test_req_002_list_widgets(" in content
    (tmp_path / rel).parent.mkdir(parents=True)
    (tmp_path / rel).write_text(content, encoding="utf-8")
    cov = prof.req_coverage(tmp_path, [Path(rel)], SPEC)
    assert cov == {
        "REQ-001": (f"{rel}::test_req_001_create_widget",),
        "REQ-002": (f"{rel}::test_req_002_list_widgets",),
    }


def test_rust_deterministic_tests_carry_req_names(tmp_path: Path) -> None:
    prof = RustProfile()
    rel, content = prof.deterministic_tests(SPEC)
    assert "fn req_001_create_widget()" in content and "fn req_002_list_widgets()" in content
    (tmp_path / rel).parent.mkdir(parents=True)
    (tmp_path / rel).write_text(content, encoding="utf-8")
    cov = prof.req_coverage(tmp_path, [Path(rel)], SPEC)
    assert cov["REQ-001"] == (f"{rel}::req_001_create_widget",)
    assert cov["REQ-002"] == (f"{rel}::req_002_list_widgets",)


def test_prompts_ask_for_req_names() -> None:
    assert "test_req_<n>_<slug>" in PythonProfile().test_prompt()
    assert "req_<n>_<slug>" in RustProfile().test_prompt()


def test_profiles_expose_req_entries() -> None:
    assert PythonProfile().extract_req_entries(SPEC) == [("REQ-001", "create widget"), ("REQ-002", "list widgets")]
    assert RustProfile().extract_req_entries(SPEC) == [("REQ-001", "create widget"), ("REQ-002", "list widgets")]


# --- slices -------------------------------------------------------------------

LOCK = TestLockManifest(
    hashes={}, red_failed_count=2, red_command="",
    req_coverage={"REQ-001": ("test/t.py::test_req_001_a",), "REQ-002": ("test/t.py::test_req_002_b",), "REQ-003": ()},
)


def test_slice_for_task_reqs() -> None:
    task = TaskNode("a", "a", req_ids=("REQ-001",))
    assert slice_for(task, LOCK, PythonProfile()) == ("test/t.py::test_req_001_a",)
    assert PythonProfile().test_cmd(("test/t.py::test_req_001_a",)) == "pytest -q --tb=short test/t.py::test_req_001_a"


@pytest.mark.parametrize("req_ids", [(), ("REQ-003",), ("REQ-404",)])
def test_slice_falls_back_to_whole_suite(req_ids: tuple) -> None:
    assert slice_for(TaskNode("a", "a", req_ids=req_ids), LOCK, PythonProfile()) is None


def test_slice_none_without_lock_or_slicer() -> None:
    task = TaskNode("a", "a", req_ids=("REQ-001",))
    assert slice_for(task, None, PythonProfile()) is None
    assert slice_for(task, LOCK, object()) is None


def test_rust_slice_uses_fn_names_and_rejects_file_symbols() -> None:
    prof = RustProfile()
    assert prof.slice_selectors(["tests/a.rs::req_001_x", "tests/a.rs::req_002_y", "tests/a.rs::req_001_x"]) == (
        "req_001_x", "req_002_y",
    )
    assert prof.slice_selectors(["tests/a.rs::req_001_x", "tests/a.rs"]) is None
    assert prof.test_cmd(("req_001_x",)) == "cargo test -- req_001_x"


def test_cumulative_slice_unions_and_falls_back() -> None:
    a, b = TaskNode("a", "a", req_ids=("REQ-001",)), TaskNode("b", "b", req_ids=("REQ-002",))
    assert cumulative_slice([a, b], LOCK, PythonProfile()) == ("test/t.py::test_req_001_a", "test/t.py::test_req_002_b")
    assert cumulative_slice([a, TaskNode("c", "c")], LOCK, PythonProfile()) is None
    assert cumulative_slice([], LOCK, PythonProfile()) is None


# --- trailers -----------------------------------------------------------------


def _align(verdict: str = "aligned") -> Any:
    return SimpleNamespace(
        anchor=SimpleNamespace(anchor_id="anc-1", spec_hash="f" * 64), verdict=verdict,
        ledger=SimpleNamespace(tip_sha256=lambda: "a" * 64),
    )


def test_trailers_without_alignment() -> None:
    assert commit_trailers(["REQ-001", "REQ-002"], 1) == "DarkOS-Reqs: REQ-001,REQ-002\nDarkOS-Plan-Rev: 1"
    assert commit_trailers([], 3) == "DarkOS-Reqs: none\nDarkOS-Plan-Rev: 3"


def test_trailers_sanitize_hostile_req_ids() -> None:
    out = commit_trailers(["REQ-1,REQ-2", "x\nEvil: 1"], 1)
    assert out.splitlines() == ["DarkOS-Reqs: REQ-1-REQ-2,x-Evil:-1", "DarkOS-Plan-Rev: 1"]


def test_trailers_with_alignment() -> None:
    lines = commit_trailers(["REQ-001"], 2, _align()).splitlines()
    assert lines == [
        "DarkOS-Anchor-ID: anc-1", f"DarkOS-Spec-Hash: {'f' * 64}", "DarkOS-Reqs: REQ-001",
        "DarkOS-Alignment: aligned", f"DarkOS-Ledger-Tip: {'a' * 16}", "DarkOS-Plan-Rev: 2",
    ]


def test_trailers_fall_back_when_red_thread_rejects_values() -> None:
    assert commit_trailers(["REQ-001"], 1, _align("bad\nverdict")) == "DarkOS-Reqs: REQ-001\nDarkOS-Plan-Rev: 1"
    assert commit_trailers(["REQ-001"], 1, object()) == "DarkOS-Reqs: REQ-001\nDarkOS-Plan-Rev: 1"


def test_commit_message_shape() -> None:
    assert commit_message("darkos: task a", ["REQ-001"], 1) == "darkos: task a\n\nDarkOS-Reqs: REQ-001\nDarkOS-Plan-Rev: 1"


# --- plan_rev and serialization ------------------------------------------------


def test_plan_rev_defaults_survives_collapse_and_serializes() -> None:
    a = TaskNode("a", "a", owned_files={"src/a.py"}, req_ids=("REQ-001",))
    b = TaskNode("b", "b", owned_files={"src/b.py"}, req_ids=("REQ-002",))
    dag = TaskDAG("h", {"a": a, "b": b}, plan_rev=4)
    assert TaskDAG("h").plan_rev == 1
    assert collapse_dag(dag, 1).plan_rev == 4
    ser = _serialize_dag(dag)
    assert ser["plan_rev"] == 4 and ser["nodes"]["a"]["req_ids"] == ["REQ-001"]


def test_worker_result_serializes_reqs_and_slice() -> None:
    r = WorkerResult("a", "w", Path("."), "b", [], True, 0, 0.0, req_ids=("REQ-001",), test_slice=("t::x",))
    out = _serialize_worker_result(r)
    assert out["req_ids"] == ["REQ-001"] and out["test_slice"] == ["t::x"]
    assert _serialize_worker_result(WorkerResult("a", "w", Path("."), "b", [], True, 0, 0.0))["test_slice"] is None


# --- multi-wave plan end to end -------------------------------------------------

_TESTS = (
    "import sys\n"
    "from pathlib import Path\n"
    "sys.path.insert(0, str(Path(__file__).resolve().parents[1]))\n\n"
    "def test_req_001_a():\n"
    "    from src.mod_a import val_a\n"
    "    assert val_a() == 1\n\n"
    "def test_req_002_b():\n"
    "    from src.mod_b import val_b\n"
    "    assert val_b() == 2\n\n"
    "def test_req_003_c():\n"
    "    from src.mod_c import combined\n"
    "    assert combined() == 3\n"
)
_SOURCES = {
    "a": ("src/mod_a.py", "def val_a():\n    return 1\n"),
    "b": ("src/mod_b.py", "from src.mod_a import val_a\n\ndef val_b():\n    return val_a() + 1\n"),
    "c": ("src/mod_c.py", "from src.mod_a import val_a\nfrom src.mod_b import val_b\n\ndef combined():\n    return val_a() + val_b()\n"),
}


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()


def _repo(tmp_path: Path) -> tuple[Path, TestLockManifest, TaskDAG]:
    repo = tmp_path / "repo"
    (repo / "src").mkdir(parents=True)
    (repo / "test").mkdir()
    (repo / "src" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "test" / "test_acceptance.py").write_text(_TESTS, encoding="utf-8")
    _git(repo.parent, "init", "-q", "-b", "main", str(repo))
    _git(repo, "config", "user.name", "t")
    _git(repo, "config", "user.email", "t@t")
    _git(repo, "add", ".")
    _git(repo, "commit", "-qm", "init")
    rel = "test/test_acceptance.py"
    lock = TestLockManifest(
        hashes={rel: hashlib.sha256(_TESTS.encode()).hexdigest()}, red_failed_count=3, red_command="",
        req_coverage={f"REQ-00{i}": (f"{rel}::test_req_00{i}_{t}",) for i, t in ((1, "a"), (2, "b"), (3, "c"))},
    )
    nodes = {
        "a": TaskNode("a", "a", owned_files={"src/mod_a.py"}, req_ids=("REQ-001",)),
        "b": TaskNode("b", "b", owned_files={"src/mod_b.py"}, depends_on=["a"], req_ids=("REQ-002",)),
        "c": TaskNode("c", "c", owned_files={"src/mod_c.py"}, depends_on=["b"], req_ids=("REQ-003",)),
    }
    return repo, lock, TaskDAG("h", nodes)


def _llm(task: Any, _wt: Path, _spec: Any) -> Any:
    path, content = _SOURCES[task.task_id]
    return {"files": [{"path": path, "content": content}]}


def test_three_wave_plan_goes_green_wave_by_wave(tmp_path: Path) -> None:
    repo, lock, dag = _repo(tmp_path)
    prof = PythonProfile()
    runner = WorktreeSwarmRunner(repo, llm_client=_llm, profile=prof, test_timeout=60)
    waves = dag.topological_waves()
    assert len(waves) == 3
    merged: List[TaskNode] = []
    for idx, wave in enumerate(waves):
        results = asyncio.run(runner.execute_wave(wave, SimpleNamespace(problem_statement="x"), lock))
        assert all(r.tests_passed for r in results), [r.error for r in results]
        (res,) = results
        assert res.req_ids == wave[0].req_ids and res.test_slice == lock.req_coverage[wave[0].req_ids[0]]
        merged.extend(wave)
        final = idx == len(waves) - 1
        report = WorktreeMerger.merge_wave(
            repo, "factory/m", results, lock, profile=prof, test_timeout=60,
            test_selectors=None if final else cumulative_slice(merged, lock, prof),
        )
        assert report.success, report.error
    bodies = _git(repo, "log", "--format=%B%x00", "factory/m").split("\x00")
    merges = [b.strip() for b in bodies if b.strip().startswith("Merge darkos/task-")]
    tasks = [b.strip() for b in bodies if b.strip().startswith("darkos: task ")]
    assert len(merges) == 3 and len(tasks) == 3
    for body in merges + tasks:
        assert "DarkOS-Plan-Rev: 1" in body and "DarkOS-Reqs: REQ-00" in body


def test_whole_suite_gate_blocks_first_wave(tmp_path: Path) -> None:
    """Why slices exist: wave 0 can never pass while later waves' tests are still red."""
    repo, lock, dag = _repo(tmp_path)
    runner = WorktreeSwarmRunner(repo, llm_client=_llm, profile=PythonProfile(), test_timeout=60)
    first = dag.topological_waves()[0]
    (blocked,) = asyncio.run(runner.execute_wave(first, SimpleNamespace(problem_statement="x"), None))
    assert not blocked.tests_passed and blocked.test_slice is None
    (ok,) = asyncio.run(runner.execute_wave(first, SimpleNamespace(problem_statement="x"), lock))
    assert ok.tests_passed
    report = WorktreeMerger.merge_wave(repo, "factory/m", [ok], lock, profile=PythonProfile(), test_timeout=60)
    assert not report.success and "Full suite failed" in (report.error or "")


def test_operator_test_cmd_disables_slicing(tmp_path: Path) -> None:
    repo, lock, dag = _repo(tmp_path)
    seen: List[str] = []

    class _Exec:
        def run_command(self, cmd: str, cwd: Path, **_kw: Any) -> SimpleNamespace:
            seen.append(cmd)
            return SimpleNamespace(returncode=0)

    first = dag.topological_waves()[0]
    runner = WorktreeSwarmRunner(repo, executor=_Exec(), llm_client=_llm, test_cmd="make check")
    (res,) = asyncio.run(runner.execute_wave(first, SimpleNamespace(problem_statement="x"), lock))
    assert res.tests_passed and res.test_slice is None and seen == ["make check"]
