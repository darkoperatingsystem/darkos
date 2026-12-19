from darkos.control.planner_dag import PlannerNode, TaskDAG, TaskNode, collapse_dag


def _dag():
    a = TaskNode("a", "pkg", owned_files={"src/p/__init__.py"}, req_ids=("REQ-1",))
    b = TaskNode("b", "core", owned_files={"src/p/core.py"}, depends_on=["a"], req_ids=("REQ-2",), read_only_files={"src/p/__init__.py"})
    c = TaskNode("c", "cli", owned_files={"src/p/cli.py"}, depends_on=["b"], req_ids=("REQ-3",), read_only_files={"src/p/core.py"})
    return TaskDAG("h", {"a": a, "b": b, "c": c})


def test_collapse_to_one_task_owns_everything():
    d = collapse_dag(_dag(), 1)
    assert list(d.nodes) == ["task_all"]
    n = d.nodes["task_all"]
    assert n.owned_files == {"src/p/__init__.py", "src/p/core.py", "src/p/cli.py"}
    assert n.depends_on == [] and n.read_only_files == set()
    assert n.req_ids == ("REQ-1", "REQ-2", "REQ-3")
    assert d.validate_disjoint_waves() == []


def test_collapse_noop_when_small_enough():
    d = _dag()
    assert collapse_dag(d, 3) is d


def test_plan_honours_env_limit(monkeypatch):
    class Spec:
        milestone, phase, problem_statement = "M1", "P1", "x"
        acceptance_criteria = ["REQ-1: `src/p/a.py` returns 1", "REQ-2: `src/p/b.py` returns 2"]
        target_paths = ["src/p/a.py", "src/p/b.py"]
        non_goals: list = []
        darkir_manifest = ""
    monkeypatch.setenv("DARKOS_PLAN_MAX_TASKS", "1")
    d = PlannerNode().plan(Spec())
    assert len(d.nodes) == 1
    monkeypatch.delenv("DARKOS_PLAN_MAX_TASKS")
    assert len(PlannerNode().plan(Spec()).nodes) == 2
