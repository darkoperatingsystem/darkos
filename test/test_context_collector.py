"""Unit tests for darkos.control.context_collector and CodeSynthesizer context targeting."""

from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace
from typing import Dict, List, Set
from unittest.mock import MagicMock

import pytest

from darkos.control.context_collector import (
    _resolve_contained,
    build_worker_prompt,
    collect_source_context,
    collect_target_snippets,
    extract_instruction_paths,
    extract_traceback_paths,
)
from darkos.control.llm import GenericLLMClient
from darkos.control.synthesizer import CodeSynthesizer


@dataclass
class _DummyTask:
    task_id: str
    title: str
    owned_files: Set[str] = field(default_factory=set)
    read_only_files: Set[str] = field(default_factory=set)


@dataclass
class _DummySpec:
    problem_statement: str
    acceptance_criteria: List[str] = field(default_factory=list)


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_extract_instruction_paths_variants_order_and_dedup(tmp_path: Path) -> None:
    a = _write(tmp_path / "src" / "darkos" / "isolation" / "runtime.py", "x = 1\n")
    b = _write(tmp_path / "src" / "foo" / "bar.py", "y = 2\n")
    c = _write(tmp_path / "test" / "test_x.py", "def test_ok(): pass\n")
    _write(tmp_path / "README.md", "# docs\n")

    instruction = (
        'Update src/darkos/isolation/runtime.py, then check `src/foo/bar.py` '
        'and "test/test_x.py" plus duplicate `src/foo/bar.py` and missing src/nope.py and README.md.'
    )
    paths = extract_instruction_paths(tmp_path, instruction)
    assert paths == [a.resolve(), b.resolve(), c.resolve()]


def test_extract_instruction_paths_rejects_symlinks_traversal_and_secrets(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = _write(tmp_path / "outside.py", "SECRET = 1\n")
    safe = _write(repo / "src" / "ok.py", "x = 1\n")
    _write(repo / "src" / "my_secret.py", "a = 1\n")
    _write(repo / "src" / "auth_token.py", "a = 1\n")
    _write(repo / "src" / "db_password.py", "a = 1\n")
    _write(repo / "src" / "user_cred.py", "a = 1\n")
    _write(repo / "src" / ".env.py", "a = 1\n")

    escape_link = repo / "src" / "escape.py"
    escape_link.symlink_to(outside)
    secret_link = repo / "src" / "alias.py"
    secret_link.symlink_to(repo / "src" / "my_secret.py")

    instruction = (
        "Check ../outside.py src/escape.py src/alias.py src/my_secret.py "
        "src/auth_token.py src/db_password.py src/user_cred.py src/.env.py src/ok.py"
    )
    assert extract_instruction_paths(repo, instruction) == [safe.resolve()]


def test_extract_traceback_paths_all_three_formats(tmp_path: Path) -> None:
    f_py = _write(tmp_path / "src" / "alpha.py", "def a(): pass\n")
    f_short = _write(tmp_path / "src" / "beta.py", "def b(): pass\n")
    f_failed = _write(tmp_path / "test" / "test_gamma.py", "def test_g(): pass\n")
    f_error = _write(tmp_path / "tests" / "test_delta.py", "def test_d(): pass\n")

    tb = "\n".join([
        'Traceback (most recent call last):',
        f'  File "{f_py}", line 12, in a',
        'src/beta.py:42: in b',
        '    raise ValueError("boom")',
        'src/beta.py:43: AssertionError',
        'FAILED test/test_gamma.py::test_g - ValueError: boom',
        'ERROR tests/test_delta.py::test_d - RuntimeError',
        'FAILED test/test_gamma.py::test_g',
    ])
    paths = extract_traceback_paths(tmp_path, tb)
    assert paths == [f_py.resolve(), f_short.resolve(), f_failed.resolve(), f_error.resolve()]


def test_extract_traceback_paths_rejects_escape_and_secret_names(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = _write(tmp_path / "outside.py", "x = 1\n")
    _write(repo / "src" / "api_token.py", "x = 1\n")
    escape = repo / "src" / "leak.py"
    escape.symlink_to(outside)
    good = _write(repo / "src" / "good.py", "x = 1\n")

    tb = (
        f'  File "{outside}", line 1\n'
        'src/leak.py:2: in f\n'
        'FAILED src/api_token.py::test_t\n'
        'src/good.py:5: in run\n'
    )
    assert extract_traceback_paths(repo, tb) == [good.resolve()]


def test_collect_source_context_priority_skip_dirs_and_secret_scrub(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "a_first_alpha.py", "A = 1\n")
    _write(tmp_path / "src" / "z_instr.py", 'KEY = "sk-proj-1234567890abcdef1234567890"\n')
    _write(tmp_path / "src" / "m_tb.py", "M = 2\n")
    _write(tmp_path / "test" / "test_one.py", "def test_1(): pass\n")
    _write(tmp_path / "tests" / "test_two.py", "def test_2(): pass\n")
    _write(tmp_path / "root_mod.py", "R = 3\n")
    _write(tmp_path / "other" / "nested.py", "N = 4\n")  # not scanned from root (glob, not rglob)
    # Skipped paths
    _write(tmp_path / "src" / "__pycache__" / "c.py", "C = 1\n")
    _write(tmp_path / "src" / ".hidden" / "h.py", "H = 1\n")
    _write(tmp_path / "src" / "venv" / "v.py", "V = 1\n")
    _write(tmp_path / "src" / "build" / "b.py", "B = 1\n")
    _write(tmp_path / "src" / "dist" / "d.py", "D = 1\n")
    _write(tmp_path / "src" / "pkg.egg-info" / "e.py", "E = 1\n")
    _write(tmp_path / "src" / "secrets_cfg.py", "S = 1\n")

    ctx = collect_source_context(
        tmp_path,
        max_files=10,
        instruction="Please fix `src/z_instr.py`",
        traceback_text="src/m_tb.py:1: in f\nsrc/z_instr.py:1: in g\n",
    )
    keys = list(ctx.keys())
    assert keys[0] == "src/z_instr.py"
    assert keys[1] == "src/m_tb.py"
    assert "src/a_first_alpha.py" in keys
    assert "test/test_one.py" in keys
    assert "tests/test_two.py" in keys
    assert "root_mod.py" in keys
    assert "other/nested.py" not in ctx
    assert not any(
        bad in k for k in keys for bad in ("__pycache__", ".hidden", "venv", "build", "dist", "egg-info", "secrets_cfg")
    )
    assert "sk-proj-1234567890" not in ctx["src/z_instr.py"]
    assert "[REDACTED_SECRET]" in ctx["src/z_instr.py"]


def test_collect_source_context_truncation_and_small_allowance(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "a_small.py", "x = 1\n" * 20)  # 120 chars
    _write(tmp_path / "src" / "b_big.py", "def f():\n    return 42\n" * 40)

    # Remaining allowance <= 200 -> second file skipped completely
    ctx_skip = collect_source_context(tmp_path, max_files=5, token_budget_chars=250)
    assert list(ctx_skip.keys()) == ["src/a_small.py"]

    # Remaining allowance > 200 -> second file truncated cleanly at line boundary
    ctx_trunc = collect_source_context(tmp_path, max_files=5, token_budget_chars=450)
    assert list(ctx_trunc.keys()) == ["src/a_small.py", "src/b_big.py"]
    assert "# ... [truncated to fit token budget]" in ctx_trunc["src/b_big.py"]


def test_build_worker_prompt_sections_labels_containment_and_budget(tmp_path: Path) -> None:
    wt = tmp_path / "wt"
    wt.mkdir()
    outside = _write(tmp_path / "outside.py", "OUTSIDE_DATA = 999\n")
    _write(wt / "src" / "owned.py", 'API = "sk-proj-abcdef1234567890abcdef12"\ndef work(): return 1\n')
    _write(wt / "src" / "ro.py", "CONST = 42\n")
    _write(wt / "test" / "test_locked.py", "def test_contract(): assert True\n")
    _write(wt / ".env", "SECRET=123\n")
    (wt / "src" / "escape.py").symlink_to(outside)

    task = _DummyTask(
        task_id="T-1",
        title="Implement worker",
        owned_files={"src/owned.py", "src/escape.py", ".env", "src/new_file.py"},
        read_only_files={"src/ro.py", "test/test_locked.py"},
    )
    spec = _DummySpec(
        problem_statement="Add bounded prompt support.",
        acceptance_criteria=["Keep output under max_chars", "Label locked tests"],
    )
    lock = SimpleNamespace(hashes={"test/test_locked.py": "deadbeef"})

    prompt = build_worker_prompt(wt, task, spec, lock=lock, max_chars=4000)
    assert "Task T-1: Implement worker" in prompt
    assert "Add bounded prompt support." in prompt
    assert "Keep output under max_chars" in prompt
    assert "OWNED FILE: `src/owned.py`" in prompt
    assert "READ-ONLY FILE: `src/ro.py`" in prompt
    assert "LOCKED TEST - DO NOT MODIFY: `test/test_locked.py`" in prompt
    assert "def test_contract(): assert True" in prompt
    assert "OUTSIDE_DATA" not in prompt
    assert "SECRET=123" not in prompt
    assert "sk-proj-abcdef" not in prompt
    assert "[REDACTED_SECRET]" in prompt
    assert len(prompt) <= 4000

    # Strict max_chars enforcement even when owned file is huge
    _write(wt / "src" / "owned.py", "x = 1\n" * 2000)
    bounded = build_worker_prompt(wt, task, spec, lock=lock, max_chars=900)
    assert len(bounded) <= 900
    assert "LOCKED TEST - DO NOT MODIFY: `test/test_locked.py`" in bounded


def test_collect_target_snippets_containment_scrub_and_budget(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    outside = _write(tmp_path / "outside.py", "LEAK = 1\n")
    _write(repo / "src" / "a.py", 'TOKEN = "ghp_1234567890abcdef1234567890abcdef1234"\n' + "a = 1\n" * 100)
    _write(repo / "src" / "b.py", "b = 2\n")
    _write(repo / ".env", "ENV_SECRET=1\n")
    (repo / "src" / "link.py").symlink_to(outside)

    out = collect_target_snippets(
        repo,
        ["src/a.py", "src/b.py", "src/link.py", ".env", "../outside.py", "src/missing.py"],
        max_chars=300,
    )
    assert len(out) <= 300
    assert "src/a.py" in out
    assert "src/b.py" in out
    assert "LEAK" not in out
    assert "ENV_SECRET" not in out
    assert "ghp_1234567890" not in out


def test_synthesizer_delegates_instruction_to_context_collector(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "a_other.py", "OTHER = 1\n")
    _write(tmp_path / "src" / "z_target.py", "TARGET = 2\n")

    ctx = CodeSynthesizer.collect_source_context(
        tmp_path,
        max_files=1,
        instruction="Modify `src/z_target.py` to fix bug",
    )
    assert list(ctx.keys()) == ["src/z_target.py"]

    mock_client = MagicMock(spec=GenericLLMClient)
    mock_client.complete.return_value = {
        "thought": "offline",
        "files": [],
        "test_command": "pytest -v",
        "provider": "deterministic-offline",
    }
    CodeSynthesizer.synthesize_and_apply(
        target_dir=tmp_path,
        instruction="Fix bug in `src/z_target.py`",
        test_results={"exit_code": 1, "stdout": "", "stderr": ""},
        llm_client=mock_client,
    )
    user_prompt = mock_client.complete.call_args.kwargs["user_prompt"]
    assert user_prompt.index("src/z_target.py") < user_prompt.index("src/a_other.py")


def test_traceback_and_instruction_skip_venv_and_prioritize_app(tmp_path: Path) -> None:
    _write(tmp_path / ".venv" / "lib" / "python3.11" / "site-packages" / "foo.py", "VENV = 1\n")
    _write(tmp_path / "src" / "a_other.py", "OTHER = 1\n")
    app = _write(tmp_path / "src" / "app.py", "APP = 2\n")

    tb = ".venv/lib/python3.11/site-packages/foo.py:12: in wrapper\nsrc/app.py:5: in main\n"
    assert extract_traceback_paths(tmp_path, tb) == [app.resolve()]
    assert extract_instruction_paths(tmp_path, "Inspect .venv/lib/python3.11/site-packages/foo.py and src/app.py") == [
        app.resolve()
    ]

    ctx = collect_source_context(tmp_path, max_files=5, traceback_text=tb)
    keys = list(ctx.keys())
    assert keys[0] == "src/app.py"
    assert not any(".venv" in k for k in keys)


def test_sensitive_dirs_git_and_cert_files_excluded_across_collectors(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "safe.py", "SAFE = 1\n")
    _write(tmp_path / "secrets" / "config.py", "SECRET_CFG = 'leaked'\n")
    _write(tmp_path / "credentials" / "db.py", "DB_PASS = 'leaked'\n")
    _write(tmp_path / ".git" / "config", "[core]\n\trepositoryformatversion = 0\n")
    _write(tmp_path / "certs" / "server.pem", "-----BEGIN CERTIFICATE-----\nLEAK\n")
    _write(tmp_path / "certs" / "tls.key", "PRIVATE_KEY\n")
    _write(tmp_path / "certs" / "bundle.p12", "P12\n")
    _write(tmp_path / "certs" / "bundle.pfx", "PFX\n")
    _write(tmp_path / ".env.local", "LOCAL_SECRET=1\n")

    # Even with skip_secrets=False, .git, cert/key suffixes, and .env* are rejected
    for blocked in (".git/config", "certs/server.pem", "certs/tls.key", "certs/bundle.p12", "certs/bundle.pfx", ".env.local"):
        assert _resolve_contained(tmp_path, blocked, require_py=False, skip_secrets=False) is None
    # With skip_secrets=True, secret/cred directory parts are rejected
    assert _resolve_contained(tmp_path, "secrets/config.py") is None
    assert _resolve_contained(tmp_path, "credentials/db.py") is None

    ctx = collect_source_context(
        tmp_path,
        max_files=10,
        instruction="Check secrets/config.py credentials/db.py .git/config certs/server.pem src/safe.py",
        traceback_text="secrets/config.py:1: in f\ncredentials/db.py:1: in g\n",
    )
    assert list(ctx.keys()) == ["src/safe.py"]

    task = _DummyTask(
        task_id="T-sec",
        title="Harden",
        owned_files={"src/safe.py"},
        read_only_files={"secrets/config.py", "credentials/db.py", ".git/config", "certs/server.pem"},
    )
    prompt = build_worker_prompt(tmp_path, task, _DummySpec(problem_statement="Test exclusions"))
    assert "SAFE = 1" in prompt
    for forbidden in ("SECRET_CFG", "DB_PASS", "repositoryformatversion", "BEGIN CERTIFICATE", "secrets/config.py", ".git/config", "certs/server.pem"):
        assert forbidden not in prompt

    snippets = collect_target_snippets(
        tmp_path,
        ["src/safe.py", "secrets/config.py", "credentials/db.py", ".git/config", "certs/server.pem"],
    )
    assert "SAFE = 1" in snippets
    for forbidden in ("SECRET_CFG", "DB_PASS", "repositoryformatversion", "BEGIN CERTIFICATE", "secrets/config.py", ".git/config", "certs/server.pem"):
        assert forbidden not in snippets


def test_windows_backslash_paths_do_not_falsely_match_root_file(tmp_path: Path) -> None:
    _write(tmp_path / "foo.py", "ROOT_FOO = 1\n")
    _write(tmp_path / "src" / "foo.py", "SRC_FOO = 2\n")

    assert extract_instruction_paths(tmp_path, r"Check src\foo.py for issues") == []
    assert extract_traceback_paths(tmp_path, r"src\foo.py:12: in broken") == []


def test_collect_source_context_strictly_respects_token_budget_with_trunc_marker(tmp_path: Path) -> None:
    _write(tmp_path / "src" / "a_first.py", "a = 1\n" * 20)  # 120 chars
    _write(tmp_path / "src" / "b_long.py", "x" * 1000 + "\n")  # single long line
    _write(tmp_path / "src" / "c_multi.py", "def f():\n    return 1\n" * 50)

    for budget in (350, 450, 500):
        ctx = collect_source_context(tmp_path, max_files=5, token_budget_chars=budget)
        total = sum(len(v) for v in ctx.values())
        assert total <= budget
        assert "# ... [truncated to fit token budget]" in ctx["src/b_long.py"]
