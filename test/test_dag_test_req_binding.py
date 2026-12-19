"""Tests for Phase 69.1 Wave W1 Task T1d: TaskNode.req_ids, spec_hash sensitivity, and TestLockManifest.req_coverage."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

from darkos.control.intent_anchor import seal_anchor
from darkos.control.planner_dag import PlannerNode, TaskNode
from darkos.control.spec_gate import SpecDocument
from darkos.control.test_synth import SpecTestSynthesizer, TestLockManifest


@dataclass
class _LegacySpec:
    milestone: str
    phase: str
    problem_statement: str
    acceptance_criteria: List[str]
    target_paths: List[str] = field(default_factory=list)


class _StubLLM:
    provider = "stub"

    def __init__(self, response: Any) -> None:
        self._response = response

    def complete(self, system_prompt: str, user_prompt: str, json_output: bool = True) -> Any:
        return self._response


def _make_spec(**overrides: Any) -> SpecDocument:
    base = dict(
        milestone="M6",
        phase="Phase 69",
        domain="control-plane",
        intent_name="red_thread_binding",
        problem_statement="Bind REQ clauses through PlannerNode DAG and TestLockManifest.",
        acceptance_criteria=[
            "src/writer.py emits canonical JSON records",
            "src/parser.py validates input schema strictly",
            "All CLI checks exit with status 0",
        ],
        target_paths=["src/parser.py", "src/writer.py"],
        non_goals=["Do not touch src/darkos/evolve/gate_lock.py"],
        darkir_manifest="intent red_thread { assert true; }",
    )
    base.update(overrides)
    return SpecDocument(**base)


def test_task_node_and_test_lock_manifest_backward_compatibility() -> None:
    pos_node = TaskNode("t1", "Positional", [0], {"src/a.py"}, set(), [])
    kw_node = TaskNode(task_id="t2", title="Keyword", owned_files={"src/b.py"})
    assert pos_node.req_ids == ()
    assert kw_node.req_ids == ()

    lock_a = TestLockManifest(hashes={"test/test_a.py": "a" * 64}, red_failed_count=1, red_command="pytest -q test/test_a.py")
    lock_b = TestLockManifest(hashes={"test/test_b.py": "b" * 64}, red_failed_count=2, red_command="pytest -q test/test_b.py")
    assert lock_a.req_coverage == {}
    assert lock_b.req_coverage == {}
    assert lock_a.req_coverage is not lock_b.req_coverage


def test_planner_populates_req_ids_with_path_matching_and_general_distribution() -> None:
    spec = _make_spec()
    dag = PlannerNode().plan(spec, llm_client=None)
    assert dag.validate_disjoint_waves() == []

    by_file = {next(iter(node.owned_files)): node for node in dag.nodes.values()}
    # REQ-001 mentions src/writer.py; REQ-002 mentions src/parser.py; REQ-003 is general
    assert "REQ-002" in by_file["src/parser.py"].req_ids
    assert "REQ-001" not in by_file["src/parser.py"].req_ids
    assert "REQ-001" in by_file["src/writer.py"].req_ids
    assert "REQ-002" not in by_file["src/writer.py"].req_ids

    all_bound = {rid for node in dag.nodes.values() for rid in node.req_ids}
    assert all_bound == {"REQ-001", "REQ-002", "REQ-003"}


def test_planner_populates_req_ids_without_path_mentions_and_empty_criteria() -> None:
    spec = _make_spec(
        acceptance_criteria=["Planner builds DAG", "Registry resolves roles", "CLI runs cleanly"],
        target_paths=["src/planner.py", "src/registry.py"],
    )
    dag = PlannerNode().plan(spec, llm_client=None)
    all_bound = {rid for node in dag.nodes.values() for rid in node.req_ids}
    assert all_bound == {"REQ-001", "REQ-002", "REQ-003"}
    for node in dag.nodes.values():
        assert len(node.req_ids) >= 1

    empty_spec = _make_spec(acceptance_criteria=[], target_paths=["src/only.py"])
    empty_dag = PlannerNode().plan(empty_spec, llm_client=None)
    assert all(node.req_ids == () for node in empty_dag.nodes.values())


def test_planner_llm_mode_binds_req_ids_from_refs_explicit_and_paths() -> None:
    spec = _make_spec()
    llm = _StubLLM(
        {
            "tasks": [
                {
                    "task_id": "parser",
                    "title": "Parser",
                    "acceptance_criteria_refs": [1],
                    "owned_files": ["src/parser.py"],
                    "read_only_files": [],
                    "depends_on": [],
                    "estimated_loc": 100,
                },
                {
                    "task_id": "writer",
                    "title": "Writer",
                    "acceptance_criteria_refs": [],
                    "owned_files": ["src/writer.py"],
                    "read_only_files": ["src/parser.py"],
                    "depends_on": ["parser"],
                    "estimated_loc": 100,
                },
                {
                    "task_id": "cli",
                    "title": "CLI",
                    "acceptance_criteria_refs": [],
                    "owned_files": ["src/cli_bridge.py"],
                    "read_only_files": [],
                    "depends_on": ["writer"],
                    "estimated_loc": 80,
                    "req_ids": ["REQ-003"],
                },
            ]
        }
    )
    dag = PlannerNode().plan(spec, llm_client=llm)
    assert dag.nodes["parser"].req_ids == ("REQ-002",)
    assert dag.nodes["writer"].req_ids == ("REQ-001",)
    assert dag.nodes["cli"].req_ids == ("REQ-003",)


def test_compute_spec_hash_determinism_and_sensitivity_to_non_goals_and_darkir() -> None:
    base = _make_spec()
    h_base_1 = PlannerNode.compute_spec_hash(base)
    h_base_2 = PlannerNode.compute_spec_hash(_make_spec())
    assert len(h_base_1) == 64
    assert h_base_1 == h_base_2

    h_ng_added = PlannerNode.compute_spec_hash(_make_spec(non_goals=[*base.non_goals, "No external HTTP"]))
    h_ng_empty = PlannerNode.compute_spec_hash(_make_spec(non_goals=[]))
    assert h_ng_added != h_base_1
    assert h_ng_empty != h_base_1
    assert h_ng_added != h_ng_empty

    h_darkir_changed = PlannerNode.compute_spec_hash(_make_spec(darkir_manifest="intent red_thread { assert x > 0; }"))
    h_darkir_none = PlannerNode.compute_spec_hash(_make_spec(darkir_manifest=None))
    assert h_darkir_changed != h_base_1
    assert h_darkir_none != h_base_1
    assert h_darkir_changed != h_darkir_none

    legacy = _LegacySpec(
        milestone=base.milestone,
        phase=base.phase,
        problem_statement=base.problem_statement,
        acceptance_criteria=list(base.acceptance_criteria),
        target_paths=list(base.target_paths),
    )
    empty_extras = _make_spec(non_goals=[], darkir_manifest=None)
    assert PlannerNode.compute_spec_hash(legacy) == PlannerNode.compute_spec_hash(empty_extras)


def test_test_lock_manifest_req_coverage_deterministic_and_explicit_spec(tmp_path: Path) -> None:
    spec = _make_spec(
        acceptance_criteria=["Create widget returns 201", "List widgets returns JSON array"],
    )
    synth = SpecTestSynthesizer()
    test_paths = synth.synthesize_tests(tmp_path, spec, dag=None, llm_client=None)
    manifest = synth.verify_red_baseline(tmp_path, test_paths)

    assert set(manifest.req_coverage.keys()) == {"REQ-001", "REQ-002"}
    assert manifest.req_coverage["REQ-001"] == (
        "test/test_acceptance_spec.py::test_req_001_create_widget_returns_201",
    )
    assert manifest.req_coverage["REQ-002"] == (
        "test/test_acceptance_spec.py::test_req_002_list_widgets_returns_json_array",
    )

    # Fresh synthesizer instance with explicit spec= computes identical coverage
    fresh_manifest = SpecTestSynthesizer().verify_red_baseline(tmp_path, test_paths, spec=spec)
    assert fresh_manifest.req_coverage == manifest.req_coverage


def test_test_lock_manifest_req_coverage_llm_and_empty_or_omitted_spec(tmp_path: Path) -> None:
    spec = _make_spec(acceptance_criteria=["Verify REQ-001 hash", "Verify REQ-002 chain"])
    llm = _StubLLM(
        {
            "files": [
                {
                    "path": "test/test_req_mapped.py",
                    "content": (
                        "def test_req_001_hash():\n    assert False, 'red'\n\n"
                        "def test_req_002_chain():\n    assert False, 'red'\n"
                    ),
                }
            ]
        }
    )
    synth = SpecTestSynthesizer()
    llm_paths = synth.synthesize_tests(tmp_path, spec, dag=None, llm_client=llm)
    llm_manifest = synth.verify_red_baseline(tmp_path, llm_paths)
    assert llm_manifest.req_coverage == {
        "REQ-001": ("test/test_req_mapped.py::test_req_001_hash",),
        "REQ-002": ("test/test_req_mapped.py::test_req_002_chain",),
    }

    # Unrelated manual test file without spec defaults to {} (no stale cache leak)
    manual = tmp_path / "test" / "test_manual.py"
    manual.write_text("def test_manual_red():\n    assert False\n", encoding="utf-8")
    manual_manifest = synth.verify_red_baseline(tmp_path, [manual])
    assert manual_manifest.req_coverage == {}

    # Spec with no acceptance criteria defaults req_coverage to {}
    empty_spec = _make_spec(acceptance_criteria=[])
    empty_paths = synth.synthesize_tests(tmp_path, empty_spec, dag=None, llm_client=None)
    empty_manifest = synth.verify_red_baseline(tmp_path, empty_paths)
    assert empty_manifest.req_coverage == {}


def test_explicit_non_sequential_req_prefixes_agree_across_anchor_dag_and_test_lock(tmp_path: Path) -> None:
    spec = _make_spec(
        acceptance_criteria=[
            "REQ-001: src/writer.py emits canonical JSON records",
            "REQ-010: src/parser.py validates input schema strictly",
        ],
        target_paths=["src/parser.py", "src/writer.py"],
    )
    dag = PlannerNode().plan(spec, llm_client=None)
    anchor = seal_anchor(spec, source_intent_sha="a" * 64, spec_hash=dag.spec_hash)

    synth = SpecTestSynthesizer()
    test_paths = synth.synthesize_tests(tmp_path, spec, dag=dag, llm_client=None)
    manifest = synth.verify_red_baseline(tmp_path, test_paths)

    anchor_rids = {r.req_id for r in anchor.requirements}
    dag_rids = {rid for node in dag.nodes.values() for rid in node.req_ids}
    cov_rids = set(manifest.req_coverage.keys())
    assert anchor_rids == {"REQ-001", "REQ-010"}
    assert dag_rids == anchor_rids
    assert cov_rids == anchor_rids

    by_file = {next(iter(node.owned_files)): node for node in dag.nodes.values()}
    assert by_file["src/writer.py"].req_ids == ("REQ-001",)
    assert by_file["src/parser.py"].req_ids == ("REQ-010",)

    # Case-insensitive & bracketed explicit prefixes normalize uppercase; unprefixed falls back positionally
    mixed_spec = _make_spec(
        acceptance_criteria=[
            "req-010: src/writer.py handles lowercase prefix",
            "[req-020] src/parser.py handles bracketed prefix",
            "Unprefixed clause falls back to positional REQ-003",
        ],
        target_paths=["src/parser.py", "src/writer.py"],
    )
    mixed_dag = PlannerNode().plan(mixed_spec, llm_client=None)
    mixed_rids = {rid for node in mixed_dag.nodes.values() for rid in node.req_ids}
    assert mixed_rids == {"REQ-010", "REQ-020", "REQ-003"}

    mixed_paths = synth.synthesize_tests(tmp_path / "mixed", mixed_spec, dag=mixed_dag, llm_client=None)
    mixed_manifest = synth.verify_red_baseline(tmp_path / "mixed", mixed_paths)
    assert set(mixed_manifest.req_coverage.keys()) == {"REQ-010", "REQ-020", "REQ-003"}


def test_planner_llm_mode_guards_string_and_non_sequence_req_ids() -> None:
    spec = _make_spec(
        acceptance_criteria=[
            "REQ-001: src/writer.py emits canonical JSON records",
            "REQ-010: src/parser.py validates input schema strictly",
        ],
        target_paths=["src/writer.py", "src/parser.py"],
    )
    llm = _StubLLM(
        {
            "tasks": [
                {
                    "task_id": "writer",
                    "title": "Writer",
                    "acceptance_criteria_refs": [],
                    "owned_files": ["src/writer.py"],
                    "read_only_files": [],
                    "depends_on": [],
                    "estimated_loc": 80,
                    "req_ids": "REQ-001",
                },
                {
                    "task_id": "parser",
                    "title": "Parser",
                    "acceptance_criteria_refs": [1],
                    "owned_files": ["src/parser.py"],
                    "read_only_files": [],
                    "depends_on": ["writer"],
                    "estimated_loc": 80,
                    "req_ids": "not-a-req-id",
                },
                {
                    "task_id": "extra",
                    "title": "Extra",
                    "acceptance_criteria_refs": [0],
                    "owned_files": ["src/extra.py"],
                    "read_only_files": [],
                    "depends_on": ["parser"],
                    "estimated_loc": 50,
                    "req_ids": 42,
                },
            ]
        }
    )
    dag = PlannerNode().plan(spec, llm_client=llm)
    assert dag.nodes["writer"].req_ids == ("REQ-001",)
    assert "R" not in dag.nodes["writer"].req_ids
    assert dag.nodes["parser"].req_ids == ("REQ-010",)
    assert dag.nodes["extra"].req_ids == ("REQ-001",)
