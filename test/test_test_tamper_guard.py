"""D1: synthesized patches must never modify test files (fail closed)."""

import os
from pathlib import Path

import pytest

from darkos.control.synthesizer import CodeSynthesizer


class _StubLLM:
    def __init__(self, files):
        self.files = files

    def complete(self, system_prompt, user_prompt, json_output=True):
        return {"thought": "t", "files": self.files, "test_command": "pytest -q", "provider": "stub"}


def _run(tmp_path: Path, files):
    return CodeSynthesizer.synthesize_and_apply(
        tmp_path, "fix", {"stdout": "", "stderr": "", "exit_code": 1}, llm_client=_StubLLM(files)
    )


@pytest.mark.parametrize(
    "rel",
    [
        "tests/test_a.py",
        "test/test_a.py",
        "pkg/test_foo.py",
        "pkg/foo_test.py",
        "conftest.py",
        "pkg/conftest.py",
        "src/../tests/test_a.py",
        "./test/sub/helper.py",
        "TESTS/test_a.py",
    ],
)
def test_patch_to_test_file_rejected(tmp_path: Path, rel: str):
    (tmp_path / "tests").mkdir()
    (tmp_path / "test").mkdir()
    (tmp_path / "src").mkdir()
    original = "def test_x():\n    assert 1 == 2\n"
    (tmp_path / "tests" / "test_a.py").write_text(original)
    res = _run(tmp_path, [{"path": rel, "content": "def test_x():\n    assert True\n"}])
    assert res.success is False
    assert "Security violation" in res.error
    assert (tmp_path / "tests" / "test_a.py").read_text() == original


def test_symlink_to_test_file_rejected(tmp_path: Path):
    (tmp_path / "tests").mkdir()
    target = tmp_path / "tests" / "test_a.py"
    target.write_text("assert 1 == 2\n")
    os.symlink(target, tmp_path / "innocent.py")
    res = _run(tmp_path, [{"path": "innocent.py", "content": "assert True\n"}])
    assert res.success is False
    assert "Security violation" in res.error
    assert target.read_text() == "assert 1 == 2\n"


def test_mixed_patch_set_writes_nothing(tmp_path: Path):
    res = _run(
        tmp_path,
        [{"path": "app.py", "content": "x = 1\n"}, {"path": "tests/test_a.py", "content": "assert True\n"}],
    )
    assert res.success is False
    assert not (tmp_path / "app.py").exists()


def test_patch_to_source_file_still_applies(tmp_path: Path):
    res = _run(
        tmp_path,
        [
            {"path": "src/app.py", "content": "x = 1\n"},
            {"path": "latest_results.py", "content": "y = 2\n"},
            {"path": "contest.py", "content": "z = 3\n"},
        ],
    )
    assert res.success is True, res.error
    assert (tmp_path / "src" / "app.py").read_text() == "x = 1\n"
    assert (tmp_path / "contest.py").exists()
