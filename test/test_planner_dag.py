"""Unit tests for Phase 2 PlannerNode and TaskDAG (Standard 31)."""

from dataclasses import dataclass, field
from typing import Any, Dict, List

import pytest

from darkos.control.planner_dag import PlannerNode, TaskDAG, TaskNode


@dataclass
class DummySpec:
    milestone: str
    phase: str
    problem_statement: str
    acceptance_criteria: List[str]
    target_paths: List[str] = field(default_factory=list)


class MockLLMClient:
    def __init__(self, response: Any) -> None:
        self._response = response

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
        json_output: bool = True,
    ) -> Any:
        return self._response


def test_topological_waves_diamond_dag() -> None:
    dag = TaskDAG(
        spec_hash="abc123",
        nodes={
            "t1": TaskNode("t1", "Base", [0], {"src/base.py"}, set(), []),
            "t2": TaskNode("t2", "Left", [1], {"src/left.py"}, {"src/base.py"}, ["t1"]),
            "t3": TaskNode("t3", "Right", [2], {"src/right.py"}, {"src/base.py"}, ["t1"]),
            "t4": TaskNode("t4", "Join", [3], {"src/join.py"}, set(), ["t2", "t3"]),
        },
    )
    assert dag.validate_disjoint_waves() == []
    waves = dag.topological_waves()
    assert [[n.task_id for n in w] for w in waves] == [["t1"], ["t2", "t3"], ["t4"]]


def test_cycle_detection_rejects_cycle_and_self_dep() -> None:
    cyclic = TaskDAG(
        spec_hash="cyc",
        nodes={
            "a": TaskNode("a", "A", [0], {"src/a.py"}, set(), ["b"]),
            "b": TaskNode("b", "B", [1], {"src/b.py"}, set(), ["a"]),
        },
    )
    errors = cyclic.validate_disjoint_waves()
    assert any("Cycle detected" in e for e in errors)
    with pytest.raises(ValueError, match="Cycle detected"):
        cyclic.topological_waves()

    self_dep = TaskDAG(
        spec_hash="self",
        nodes={"a": TaskNode("a", "A", [0], {"src/a.py"}, set(), ["a"])},
    )
    assert any("cannot depend on itself" in e for e in self_dep.validate_disjoint_waves())


def test_same_wave_file_overlap_rejected_but_serialized_allowed() -> None:
    parallel_overlap = TaskDAG(
        spec_hash="ov",
        nodes={
            "a": TaskNode("a", "A", [0], {"src/shared.py"}, set(), []),
            "b": TaskNode("b", "B", [1], {"./src/shared.py"}, set(), []),
        },
    )
    errors = parallel_overlap.validate_disjoint_waves()
    assert len(errors) == 1
    assert "file overlap" in errors[0]

    serialized = TaskDAG(
        spec_hash="ser",
        nodes={
            "a": TaskNode("a", "A", [0], {"src/shared.py"}, set(), []),
            "b": TaskNode("b", "B", [1], {"src/shared.py"}, set(), ["a"]),
        },
    )
    assert serialized.validate_disjoint_waves() == []


def test_protected_test_path_exclusion() -> None:
    for bad_path in ("tests/test_api.py", "test/unit.py", "src/test_helper.py", "conftest.py"):
        dag = TaskDAG(
            spec_hash="prot",
            nodes={"t1": TaskNode("t1", "T", [0], {bad_path}, set(), [])},
        )
        errors = dag.validate_disjoint_waves()
        assert any("protected test path" in e for e in errors), f"Expected rejection for {bad_path}"


def test_estimated_loc_limit_enforced() -> None:
    over = TaskDAG(
        spec_hash="loc",
        nodes={"t1": TaskNode("t1", "Too big", [0], {"src/big.py"}, set(), [], estimated_loc=251)},
    )
    assert any("Standard 31" in e for e in over.validate_disjoint_waves())

    at_limit = TaskDAG(
        spec_hash="loc_ok",
        nodes={"t1": TaskNode("t1", "Exact", [0], {"src/ok.py"}, set(), [], estimated_loc=250)},
    )
    assert at_limit.validate_disjoint_waves() == []


def test_planner_node_deterministic_fallback() -> None:
    spec = DummySpec(
        milestone="m2",
        phase="p2",
        problem_statement="Add planner and registry",
        acceptance_criteria=["Planner builds DAG", "Registry resolves roles", "CLI runs cleanly"],
        target_paths=["src/planner.py", "tests/test_planner.py", "src/registry.py", "src/planner.py"],
    )
    planner = PlannerNode()
    dag = planner.plan(spec, llm_client=None)
    assert dag.validate_disjoint_waves() == []
    owned = [p for n in dag.nodes.values() for p in n.owned_files]
    assert sorted(owned) == ["src/planner.py", "src/registry.py"]

    offline_llm = MockLLMClient({"provider": "deterministic-offline", "files": []})
    dag_offline = planner.plan(spec, llm_client=offline_llm)
    assert dag_offline.spec_hash == dag.spec_hash
    assert dag_offline.validate_disjoint_waves() == []


def test_planner_node_empty_target_paths_fallback() -> None:
    spec = DummySpec(
        milestone="m1",
        phase="p1",
        problem_statement="Minimal spec",
        acceptance_criteria=["Outputs hello"],
        target_paths=[],
    )
    dag = PlannerNode().plan(spec)
    assert len(dag.nodes) == 1
    assert dag.validate_disjoint_waves() == []


def test_planner_node_llm_json_parsing_and_validation() -> None:
    spec = DummySpec(
        milestone="m3",
        phase="p1",
        problem_statement="Build pipeline",
        acceptance_criteria=["Core works", "Adapter wires core"],
        target_paths=["src/core.py", "src/adapter.py"],
    )
    valid_llm = MockLLMClient(
        {
            "tasks": [
                {
                    "task_id": "core",
                    "title": "Core module",
                    "acceptance_criteria_refs": [0],
                    "owned_files": ["src/core.py"],
                    "read_only_files": [],
                    "depends_on": [],
                    "estimated_loc": 140,
                },
                {
                    "task_id": "adapter",
                    "title": "Adapter module",
                    "acceptance_criteria_refs": [1],
                    "owned_files": ["src/adapter.py"],
                    "read_only_files": ["src/core.py"],
                    "depends_on": ["core"],
                    "estimated_loc": 95,
                },
            ]
        }
    )
    dag = PlannerNode().plan(spec, llm_client=valid_llm)
    assert dag.validate_disjoint_waves() == []
    assert [[n.task_id for n in w] for w in dag.topological_waves()] == [["core"], ["adapter"]]

    invalid_llm = MockLLMClient(
        {
            "tasks": [
                {
                    "task_id": "bad",
                    "title": "Too large",
                    "acceptance_criteria_refs": [0],
                    "owned_files": ["src/huge.py"],
                    "depends_on": [],
                    "estimated_loc": 300,
                }
            ]
        }
    )
    with pytest.raises(ValueError, match="Invalid LLM TaskDAG"):
        PlannerNode().plan(spec, llm_client=invalid_llm)
