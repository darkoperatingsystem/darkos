"""Golden tests for darkos.langs: registry, detect, override, placeholder errors,
and proof that PythonProfile returns the exact strings the old code hardcoded."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List

import pytest

from darkos.langs import (
    LanguageProfile,
    RedResult,
    UnknownLanguageError,
    detect,
    get,
    get_default_profile,
    known_ids,
    register,
)
from darkos.langs.python_profile import PythonProfile
from darkos.langs.registry import _read_project_lang


# ---------------------------------------------------------------------------
# Registry basics
# ---------------------------------------------------------------------------

def test_known_ids_contains_builtins():
    ids = known_ids()
    assert "python" in ids
    assert "typescript" in ids
    assert "go" in ids
    assert "rust" in ids


def test_get_python_returns_available_profile():
    p = get("python")
    assert p.id == "python"
    assert p.available is True


def test_get_placeholder_returns_unavailable_profile():
    for lang in ("typescript", "go"):
        p = get(lang)
        assert p.available is False, lang


def test_get_rust_returns_available_profile():
    p = get("rust")
    assert p.id == "rust"
    assert p.available is True


def test_get_unknown_raises_unknown_language_error():
    with pytest.raises(UnknownLanguageError) as exc_info:
        get("cobol")
    msg = str(exc_info.value)
    assert "cobol" in msg
    assert "Known language ids" in msg
    assert "python" in msg


def test_unknown_lang_error_lists_all_known():
    with pytest.raises(UnknownLanguageError) as exc_info:
        get("brainfuck")
    ids_in_msg = known_ids()
    for kid in ids_in_msg:
        assert kid in str(exc_info.value)


def test_get_default_profile_is_python():
    p = get_default_profile()
    assert p.id == "python"


# ---------------------------------------------------------------------------
# Placeholder profiles raise NotImplementedError
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("lang_id", ["typescript", "go"])
def test_placeholder_raises_not_implemented(lang_id: str):
    p = get(lang_id)
    with pytest.raises(NotImplementedError) as exc_info:
        p.test_cmd()
    assert "not implemented yet" in str(exc_info.value)
    assert "docs/LANGUAGES.md" in str(exc_info.value)


@pytest.mark.parametrize("lang_id", ["typescript", "go"])
def test_placeholder_scaffold_raises(lang_id: str):
    p = get(lang_id)
    with pytest.raises(NotImplementedError):
        p.scaffold(Path("."), "")


@pytest.mark.parametrize("lang_id", ["typescript", "go"])
def test_placeholder_skeleton_prompt_raises(lang_id: str):
    p = get(lang_id)
    with pytest.raises(NotImplementedError):
        p.skeleton_prompt([], "")


# ---------------------------------------------------------------------------
# Registry override via factory.config.json and project.json
# ---------------------------------------------------------------------------

def test_read_project_lang_from_factory_config(tmp_path: Path):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "factory.config.json").write_text(
        json.dumps({"language": "python"}), encoding="utf-8"
    )
    assert _read_project_lang(tmp_path) == "python"


def test_read_project_lang_from_marker(tmp_path: Path):
    (tmp_path / ".darkos").mkdir()
    (tmp_path / ".darkos" / "project.json").write_text(
        json.dumps({"slug": "x", "language": "python"}), encoding="utf-8"
    )
    assert _read_project_lang(tmp_path) == "python"


def test_read_project_lang_absent(tmp_path: Path):
    assert _read_project_lang(tmp_path) is None


def test_read_project_lang_none_input():
    assert _read_project_lang(None) is None


def test_detect_uses_project_override(tmp_path: Path):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "factory.config.json").write_text(
        json.dumps({"language": "python"}), encoding="utf-8"
    )
    p = detect(tmp_path, "")
    assert p.id == "python"


def test_detect_unknown_override_raises(tmp_path: Path):
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "factory.config.json").write_text(
        json.dumps({"language": "cobol"}), encoding="utf-8"
    )
    with pytest.raises(UnknownLanguageError):
        detect(tmp_path, "")


def test_detect_defaults_to_python_no_project():
    p = detect(None, "")
    assert p.id == "python"


# ---------------------------------------------------------------------------
# Third-party registration
# ---------------------------------------------------------------------------

def test_register_custom_profile():
    class _TestLang(LanguageProfile):
        id = "_test_lang_xyz"
        available = True
        source_exts = (".xyz",)
        test_dirs = frozenset({"test"})
        test_globs = ("test_*.xyz",)
        sandbox_image = "example/sandbox:latest"
        sandbox_env = {}  # type: ignore[assignment]
        allowed_programs = frozenset()
        gitignore = ""
        copy_ignore_patterns = ()

        def test_cmd(self, selectors=()):
            return "run-tests"

    register(_TestLang())
    p = get("_test_lang_xyz")
    assert p.test_cmd() == "run-tests"
    assert "_test_lang_xyz" in known_ids()


# ---------------------------------------------------------------------------
# PythonProfile golden tests (exact string matching)
# ---------------------------------------------------------------------------

class TestPythonProfileGolden:
    """Prove PythonProfile returns the exact strings the old code hardcoded."""

    def test_pytest_ini_content(self, tmp_path: Path):
        p = PythonProfile()
        # The scaffold method writes pytest.ini - verify its content
        intent_text = "build `src/app.py`"
        written = p.scaffold(tmp_path, intent_text)
        assert written == ["pytest.ini"]
        content = (tmp_path / "pytest.ini").read_text(encoding="utf-8")
        assert content == "[pytest]\npythonpath = src .\ntestpaths = tests test\n"

    def test_scaffold_no_src_py_in_intent(self, tmp_path: Path):
        p = PythonProfile()
        written = p.scaffold(tmp_path, "build a Dockerfile and README")
        assert written == []
        assert not (tmp_path / "pytest.ini").exists()

    def test_scaffold_idempotent_pytest_ini_exists(self, tmp_path: Path):
        p = PythonProfile()
        (tmp_path / "pytest.ini").write_text("[pytest]\n", encoding="utf-8")
        written = p.scaffold(tmp_path, "build `src/app.py`")
        assert written == []

    def test_test_cmd_default(self):
        p = PythonProfile()
        assert p.test_cmd() == "pytest -q --tb=short"

    def test_test_cmd_with_selectors(self):
        p = PythonProfile()
        assert p.test_cmd(("test/test_foo.py",)) == "pytest -q --tb=short test/test_foo.py"

    def test_red_baseline_cmd(self):
        p = PythonProfile()
        cmd = p.red_baseline_cmd(["test/test_acceptance_spec.py"])
        assert cmd == "pytest -q --tb=short test/test_acceptance_spec.py"

    def test_parse_red_green_exit_0(self):
        p = PythonProfile()
        result = p.parse_red(0, "1 passed", "")
        assert result.kind == "green"
        assert result.failed_count == 0

    def test_parse_red_red_exit_1_with_failed(self):
        p = PythonProfile()
        result = p.parse_red(1, "3 failed, 0 passed", "")
        assert result.kind == "red"
        assert result.failed_count == 3

    def test_parse_red_invalid_collection_error(self):
        p = PythonProfile()
        result = p.parse_red(2, "", "ERROR collecting test/x.py")
        assert result.kind == "invalid"

    def test_parse_red_invalid_exit_code_non_1(self):
        p = PythonProfile()
        result = p.parse_red(2, "some output", "")
        assert result.kind == "invalid"

    def test_parse_red_invalid_error_pattern(self):
        p = PythonProfile()
        result = p.parse_red(1, "1 error", "")
        assert result.kind == "invalid"

    def test_target_path_re_matches_src_py(self):
        p = PythonProfile()
        matches = p.target_path_re.findall("build `src/app.py` and `src/pkg/mod.py`")
        assert matches == ["src/app.py", "src/pkg/mod.py"]

    def test_gitignore_content(self):
        p = PythonProfile()
        gi = p.gitignore
        assert "__pycache__/" in gi
        assert ".venv/" in gi
        assert ".pytest_cache/" in gi
        assert "node_modules/" in gi

    def test_sandbox_image(self):
        p = PythonProfile()
        assert p.sandbox_image == "darkos/cvm:latest"

    def test_sandbox_env(self):
        p = PythonProfile()
        env = p.sandbox_env
        assert env.get("PYTHONPATH") == "/workspace"
        assert "PYTHONDONTWRITEBYTECODE" in env

    def test_test_dirs(self):
        p = PythonProfile()
        assert p.test_dirs == frozenset({"tests", "test"})

    def test_test_globs(self):
        p = PythonProfile()
        assert "test_*.py" in p.test_globs
        assert "*_test.py" in p.test_globs
        assert "conftest.py" in p.test_globs

    def test_allowed_programs(self):
        p = PythonProfile()
        assert p.allowed_programs == frozenset({"pytest"})

    def test_copy_ignore_patterns(self):
        p = PythonProfile()
        assert "__pycache__" in p.copy_ignore_patterns
        assert ".pytest_cache" in p.copy_ignore_patterns
        assert ".venv" in p.copy_ignore_patterns

    def test_skeleton_prompt_contains_key_phrases(self):
        p = PythonProfile()
        sys_p, user_p = p.skeleton_prompt(["src/app.py"], "intent text")
        assert "Python skeleton" in sys_p or "importable Python" in sys_p
        assert "src/app.py" in user_p
        assert "raise NotImplementedError" in user_p
        assert "type hints" in user_p

    def test_validate_source_ok(self):
        p = PythonProfile()
        assert p.validate_source("src/app.py", "x = 1\n") is None

    def test_validate_source_syntax_error(self):
        p = PythonProfile()
        err = p.validate_source("src/bad.py", "def (\n")
        assert err is not None
        assert "src/bad.py" in err

    def test_safe_skeleton_path_ok(self):
        p = PythonProfile()
        assert p.safe_skeleton_path("src/app.py", {"src/app.py"}) is True

    def test_safe_skeleton_path_rejects_non_py(self):
        p = PythonProfile()
        assert p.safe_skeleton_path("src/app.rs", {"src/app.rs"}) is False

    def test_safe_skeleton_path_rejects_traversal(self):
        p = PythonProfile()
        assert p.safe_skeleton_path("../evil.py", {"../evil.py"}) is False

    def test_safe_skeleton_path_allows_init(self):
        p = PythonProfile()
        assert p.safe_skeleton_path("src/__init__.py", {"src/app.py"}) is True

    def test_deterministic_tests_path(self):
        @dataclass
        class _Spec:
            title: str = "Test"
            acceptance_criteria: List[str] = None  # type: ignore[assignment]
            def __post_init__(self): self.acceptance_criteria = self.acceptance_criteria or []

        p = PythonProfile()
        rel, content = p.deterministic_tests(_Spec(title="Demo", acceptance_criteria=["REQ-1: works"]))
        assert rel == "test/test_acceptance_spec.py"
        assert "import pytest" in content
        assert "pytest.fail" in content

    def test_default_source_path(self):
        p = PythonProfile()
        assert p.default_source_path("m1", "p1") == "src/m1_p1.py"

    def test_test_prompt_contains_pytest(self):
        p = PythonProfile()
        prompt = p.test_prompt()
        assert "pytest" in prompt.lower()

    def test_validate_tests_ok(self):
        p = PythonProfile()
        assert p.validate_tests("test/test_x.py", "import pytest\ndef test_foo(): pass\n") is None

    def test_validate_tests_syntax_error(self):
        p = PythonProfile()
        err = p.validate_tests("test/bad.py", "def (\n")
        assert err is not None


# ---------------------------------------------------------------------------
# --lang flag: CLI validation
# ---------------------------------------------------------------------------

def test_validate_lang_exits_2_on_unknown(tmp_path: Path):
    from darkos.langs.registry import get, UnknownLanguageError
    with pytest.raises(UnknownLanguageError):
        get("haskell")


def test_validate_lang_ok_for_python():
    p = get("python")
    assert p.id == "python"


@pytest.mark.parametrize("lang", ["go", "typescript"])
def test_placeholder_lang_is_rejected_by_make_and_build(lang, capsys):
    """A registered but unimplemented profile must never fall through to Python."""
    from argparse import Namespace

    from darkos.make.flow import _validate_lang

    with pytest.raises(SystemExit) as exc:
        _validate_lang(Namespace(lang=lang))
    assert exc.value.code == 2
    assert "not implemented" in capsys.readouterr().out


def test_rust_lang_is_accepted_by_validate_lang():
    from argparse import Namespace

    from darkos.make.flow import _validate_lang

    profile, lang_id = _validate_lang(Namespace(lang="rust"))
    assert lang_id == "rust"
    assert profile.available is True


def test_default_verification_command_comes_from_profile():
    import inspect

    from darkos.control import worktree_merge, worktree_swarm

    for module in (worktree_merge, worktree_swarm):
        assert "pytest -q --tb=short" not in inspect.getsource(module)


# ---------------------------------------------------------------------------
# RustProfile (B2.4)
# ---------------------------------------------------------------------------

def test_rust_profile_test_cmd_and_parse_red():
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    assert p.test_cmd() == "cargo test"
    assert p.pre_baseline_check_cmd() == "cargo test --no-run"
    assert "clippy" in p.lint_cmd
    red = p.parse_red(101, "test result: FAILED. 2 failed; 0 passed; 0 ignored; 0 measured\n", "")
    assert red.kind == "red"
    assert red.failed_count == 2
    green = p.parse_red(0, "test result: ok. 2 passed\n", "")
    assert green.kind == "green"
    invalid = p.parse_red(101, "error[E0425]: cannot find value\ncould not compile `app`\n", "")
    assert invalid.kind == "invalid"


def test_rust_scaffold_and_deterministic_tests(tmp_path: Path):
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    written = p.scaffold(tmp_path, "Build a CLI with `src/main.rs`")
    assert "Cargo.toml" in written
    assert (tmp_path / "Cargo.toml").is_file()
    assert (tmp_path / "src" / "main.rs").is_file() or (tmp_path / "src" / "lib.rs").is_file()
    rel, content = p.deterministic_tests({"title": "WordFreq", "acceptance_criteria": ["REQ-1: counts words"]})
    assert rel == "tests/acceptance_spec.rs"
    assert "#[test]" in content
    assert "panic!" in content


def test_rust_scaffold_uses_intent_package_name(tmp_path: Path):
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    intent = 'Binary crate named wordfreq.\n- [ ] REQ-1: name = "wordfreq" `Cargo.toml`\n`src/main.rs`'
    p.scaffold(tmp_path, intent)
    cargo = (tmp_path / "Cargo.toml").read_text(encoding="utf-8")
    assert 'name = "wordfreq"' in cargo


def test_rust_source_not_protected_as_test_path():
    """Workers must be able to write src/*.rs; only tests/ (and *_test.rs) are protected."""
    from darkos.control.synthesizer import is_protected_test_path
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    assert not is_protected_test_path("src/main.rs", profile=p)
    assert not is_protected_test_path("src/lib.rs", profile=p)
    assert not is_protected_test_path("Cargo.toml", profile=p)
    assert is_protected_test_path("tests/acceptance.rs", profile=p)
    assert is_protected_test_path("src/foo_test.rs", profile=p)


def test_rust_simulate_red_baseline_counts_panic_tests(tmp_path: Path):
    """simulate_red_baseline returns FAILED output for each #[test] fn when cargo absent."""
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    test_rs = tmp_path / "tests" / "acceptance_spec.rs"
    test_rs.parent.mkdir(parents=True)
    test_rs.write_text(
        '#[test]\nfn acceptance_01_counts_words() {\n    panic!("not implemented");\n}\n'
        '#[test]\nfn acceptance_02_case_insensitive() {\n    panic!("not implemented");\n}\n',
        encoding="utf-8",
    )
    result = p.simulate_red_baseline(tmp_path, [test_rs.relative_to(tmp_path)])
    assert result is not None, "should simulate when #[test] fns present"
    ec, stdout, stderr = result
    assert ec == 1
    assert "FAILED" in stdout
    assert "acceptance_01_counts_words" in stdout
    assert "acceptance_02_case_insensitive" in stdout
    # parse_red should recognise it as 'red'
    red = p.parse_red(ec, stdout, stderr)
    assert red.kind == "red"
    assert red.failed_count == 2


def test_rust_simulate_red_baseline_no_tests_returns_none(tmp_path: Path):
    """simulate_red_baseline returns None when no #[test] fns are present."""
    from darkos.langs.rust_profile import RustProfile

    p = RustProfile()
    empty_rs = tmp_path / "tests" / "empty.rs"
    empty_rs.parent.mkdir(parents=True)
    empty_rs.write_text("// no tests\n", encoding="utf-8")
    assert p.simulate_red_baseline(tmp_path, [empty_rs.relative_to(tmp_path)]) is None


def test_base_profile_simulate_red_baseline_returns_none():
    """Default LanguageProfile.simulate_red_baseline returns None (no simulation)."""
    from darkos.langs.base import LanguageProfile

    class _Dummy(LanguageProfile):
        id = "_dummy"

    assert _Dummy().simulate_red_baseline("/tmp", []) is None


def test_resolve_selected_profile_prefers_project_marker(tmp_path: Path):
    from darkos.langs.registry import resolve_selected_profile

    marker = tmp_path / ".darkos"
    marker.mkdir()
    (marker / "project.json").write_text('{"language": "rust"}', encoding="utf-8")
    (tmp_path / "planning").mkdir()
    prof = resolve_selected_profile(lang=None, project=tmp_path, intent_text="")
    assert prof.id == "rust"


def test_simulate_red_gated_off_by_default(tmp_path: Path):
    """exit 127 without allow_simulated_red must not invent a red baseline."""
    from darkos.control.test_synth import SpecTestSynthesizer
    from darkos.langs.rust_profile import RustProfile

    tests = tmp_path / "tests"
    tests.mkdir()
    (tests / "acceptance.rs").write_text("#[test]\nfn t() { panic!(\"x\"); }\n", encoding="utf-8")
    (tmp_path / "Cargo.toml").write_text("[package]\nname=\"x\"\nversion=\"0.1.0\"\nedition=\"2021\"\n", encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "lib.rs").write_text("pub fn x() {}\n", encoding="utf-8")

    class _Exec:
        def run_command(self, cmd, cwd=None, **kw):
            return {"exit_code": 127, "stdout": "", "stderr": "cargo: command not found"}

    synth = SpecTestSynthesizer(profile=RustProfile(), allow_simulated_red=False)
    try:
        synth.verify_red_baseline(tmp_path, [tests / "acceptance.rs"], executor=_Exec())
        raise AssertionError("expected RuntimeError")
    except RuntimeError as exc:
        assert "invalid" in str(exc).lower() or "127" in str(exc) or "not found" in str(exc).lower() or "failed" in str(exc).lower()
