"""Hermetic test tiers (uplift PLAN 0.2): native binaries are opt-in and visible.

The default tier hides the native binaries and isolates DarkOS state, so a test
that silently depends on the machine fails everywhere instead of only on a clean
copy. A ``native`` test skips with a reason when its binary is missing, and fails
instead when the tool is listed in ``DARKOS_REQUIRE_NATIVE`` (local CI).
"""

from __future__ import annotations

import ast
import os
import stat
from pathlib import Path
from typing import Iterator, List

import pytest

from darkos.lang.bridge import RustDarkLangBridge
from darkos.ontology.ontofire_bridge import OntoFireBridge
from darkos.ontology.ontology import OntologySpider
from darkos.state_paths import darkos_paths

pytest_plugins = ["pytester"]

TEST_DIR = Path(__file__).resolve().parent
NATIVE_COMMANDS = ("darklang", "ontofire", "ontologic")
SUBPROCESS_CALLS = {"run", "Popen", "call", "check_call", "check_output"}


def _fake_binary(path: Path) -> Path:
    path.write_text("#!/bin/sh\nexit 0\n")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)
    return path


def test_default_tier_hides_native_binaries(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DARKLANG_BIN", str(_fake_binary(tmp_path / "darklang")))
    monkeypatch.setenv("ONTOFIRE_BIN", str(_fake_binary(tmp_path / "ontofire")))
    monkeypatch.setenv("ONTOLOGIC_BIN", str(_fake_binary(tmp_path / "ontologic")))
    assert RustDarkLangBridge.find_binary() is None
    assert OntoFireBridge.get_ontofire_binary() is None
    assert OntologySpider.get_ontologic_binary() is None


def test_default_tier_isolates_darkos_roots() -> None:
    paths = darkos_paths()
    for root in (paths.ecosystem_root, paths.cache, paths.state):
        assert "darkos-hermetic" in str(root)


@pytest.mark.native("darklang")
def test_native_tier_sees_the_real_lookup(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = _fake_binary(tmp_path / "darklang")
    monkeypatch.setenv("DARKLANG_BIN", str(fake))
    assert RustDarkLangBridge.find_binary() == fake


_INNER_TEST = """
import pytest

@pytest.mark.native("darklang")
def test_needs_darklang():
    pass
"""


def _inner(pytester: pytest.Pytester) -> None:
    pytester.makeconftest((TEST_DIR / "conftest.py").read_text(encoding="utf-8"))
    pytester.makepyfile(test_inner=_INNER_TEST)


def test_missing_native_binary_skips_with_reason(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> None:
    # The outer default tier hides darklang, so the inner lookup finds nothing.
    monkeypatch.delenv("DARKOS_REQUIRE_NATIVE", raising=False)
    _inner(pytester)
    result = pytester.runpytest_inprocess("-rs")
    result.assert_outcomes(skipped=1)
    result.stdout.fnmatch_lines(["*darklang binary not found*"])


def test_missing_native_binary_fails_when_required(pytester: pytest.Pytester, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DARKOS_REQUIRE_NATIVE", "darklang")
    _inner(pytester)
    result = pytester.runpytest_inprocess()
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*native tier required*"])


def _test_files() -> Iterator[Path]:
    yield from sorted(TEST_DIR.glob("test_*.py"))


def _has_native_marker(decorators: List[ast.expr]) -> bool:
    return any("native" in ast.unparse(d) for d in decorators)


def _native_subprocess_calls(func: ast.AST) -> List[int]:
    lines = []
    for node in ast.walk(func):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)):
            continue
        if node.func.attr not in SUBPROCESS_CALLS or not node.args:
            continue
        first = node.args[0]
        if isinstance(first, (ast.List, ast.Tuple)) and first.elts:
            head = first.elts[0]
            if isinstance(head, ast.Constant) and isinstance(head.value, str) and head.value in NATIVE_COMMANDS:
                lines.append(node.lineno)
    return lines


def test_tests_that_shell_out_to_native_binaries_are_marked() -> None:
    """AST guard: a test calling ``darklang``/``ontofire``/``ontologic`` directly carries ``native``."""
    offenders = []
    for path in _test_files():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        module_marked = any(
            isinstance(n, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in n.targets)
            and "native" in ast.unparse(n.value)
            for n in tree.body
        )
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                calls = _native_subprocess_calls(node)
                if calls and not (module_marked or _has_native_marker(node.decorator_list)):
                    offenders.append(f"{path.name}:{node.name} (lines {calls})")
    assert not offenders, "mark these @pytest.mark.native(...): " + ", ".join(offenders)


def test_ast_guard_detects_an_unmarked_native_call() -> None:
    tree = ast.parse("import subprocess\ndef test_x():\n    subprocess.run(['darklang', 'check'])\n")
    func = tree.body[1]
    assert _native_subprocess_calls(func) == [3]
    assert not _has_native_marker(func.decorator_list)  # type: ignore[attr-defined]


def test_no_compiled_bytecode_is_tracked() -> None:
    """A+ M71 remainder: no stale ``.pyc`` can shadow the sources in a clean checkout."""
    root = TEST_DIR.parent
    if not (root / ".git").exists():
        pytest.skip("not a git checkout")
    import subprocess

    out = subprocess.run(["git", "ls-files", "*.pyc", "**/__pycache__/**"], cwd=root, capture_output=True, text=True, check=True)
    assert out.stdout.strip() == ""


def test_env_is_restored_outside_tests() -> None:
    # Sanity: the hermetic roots are per-test, so this test sees its own.
    assert os.environ["DARKOS_HOME"].endswith("home")
