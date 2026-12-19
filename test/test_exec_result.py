from darkos.control.executor import SubprocessExecutor
from darkos.control.executor_types import ExecResult


def test_fields_and_dict_compat():
    r = ExecResult(returncode=2, stdout="o", stderr="e", timed_out=False, command="x")
    assert (r.returncode, r.stdout, r.stderr, r.timed_out) == (2, "o", "e", False)
    assert r["exit_code"] == 2 and r.get("passed") is False and "stdout" in r
    assert dict(r) == r.as_dict() and r == r.as_dict()
    assert set(iter(r)) == set(r.keys())


def test_timeout_not_passed_and_extra():
    r = ExecResult(returncode=0, timed_out=True)
    assert r["passed"] is False
    r["custom"] = 1
    assert r.as_dict()["custom"] == 1
    assert ExecResult.from_dict(r.as_dict()) == r


def test_subprocess_executor_returns_exec_result(tmp_path):
    r = SubprocessExecutor.run_command(["echo", "hi"], tmp_path)
    assert isinstance(r, ExecResult)
    assert r.returncode == 0 and r["stdout"].strip() == "hi" and r["executor"] == "subprocess"
    assert SubprocessExecutor.run_command(["nonexistent-prog-xyz"], tmp_path).returncode == 127
