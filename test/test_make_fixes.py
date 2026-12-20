"""Fixes from the first real `darkos make --llm-cvm claude` run: env errors, preflight, report, budget, draft checks."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pytest

from darkos.cli import main
from darkos.make import flow
from darkos.make.draft import draft_intent, mock_draft, prose_token_warnings
from darkos.make.preflight import apply_budget_defaults, budget_summary, run_preflight
from darkos.make.project import resolve_project
from darkos.make.report import ReportData, classify_status, render_report, write_report

PROSE = ("Build a word counter. `src/wordcount.py` must return the number of words in a string. "
         "It must return 0 for an empty string.")
HINT = "DarkLang verifier not found: build it with `cargo build --release` in src/darklang, or set DARKLANG_BIN."


@pytest.fixture(autouse=True)
def _sandbox_image_present(monkeypatch: pytest.MonkeyPatch) -> None:
    """These tests are not about the sandbox image; keep `--check` independent of whether this
    host has docker/podman and a built darkos/cvm image (test_quickstart_first_run covers it)."""
    from darkos.make import preflight
    monkeypatch.setattr(preflight, "_image_check",
                        lambda rt, image: preflight.Check("sandbox-image", True, f"{image} present (stub)"))


@pytest.fixture(autouse=True)
def _env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "projects"
    monkeypatch.setenv("DARKOS_PROJECTS_DIR", str(root))
    for v in ("DARKOS_MAX_TOKENS", "DARKOS_MAX_SECONDS", "DARKOS_MAX_LLM_CALLS", "DARKOS_LLM_PROVIDER",
              "DARKOS_MAKE_MAX_TOKENS", "DARKOS_MAKE_MAX_SECONDS", "DARKOS_MAKE_MAX_LLM_CALLS", "DARKLANG_BIN"):
        monkeypatch.delenv(v, raising=False)
    return root


class _Args:
    def __init__(self, **kw: Any) -> None:
        self.__dict__.update(kw)


# --- 1. env_error classification -----------------------------------------------------------------

def test_classify_missing_verifier_is_env_error() -> None:
    assert classify_status("spec_ambiguous", [HINT]) == "env_error"
    assert classify_status("halted", [HINT]) == "env_error"
    assert classify_status("spec_ambiguous", ["Ambiguity score 0.9 exceeds threshold."]) == "spec_ambiguous"
    assert classify_status("shipped", [HINT]) == "shipped"


def test_classify_environmental_halt_is_preflight_failed() -> None:
    assert classify_status("halted", ["docker daemon not reachable: cannot connect"]) == "preflight_failed"
    assert classify_status("halted", ["worker tests failed"]) == "halted"


def test_env_error_report_has_plain_next_steps() -> None:
    body = render_report(ReportData(Path("/p"), "env_error", {"errors": [HINT]}))
    assert "darkos bootstrap --apply --build-darklang" in body and "--allow-mock-smt" in body
    assert "too ambiguous" not in body


def test_seal_failure_for_missing_verifier_reports_env_error(_env: Path, monkeypatch: pytest.MonkeyPatch,
                                                              capsys: pytest.CaptureFixture[str]) -> None:
    from darkos.make.build import SealResult
    monkeypatch.setattr(flow, "seal_intent", lambda *a, **k: SealResult(False, errors=[HINT]))
    rc = main(["make", PROSE, "--mock", "--yes", "--name", "wc"])
    out = capsys.readouterr().out
    assert rc == 1 and "Status: env_error" in out and "spec_ambiguous" not in out
    body = next((_env / "wc" / ".darkos" / "runs").glob("*/REPORT.md")).read_text()
    assert "--allow-mock-smt" in body


# --- 2. preflight checks the DarkLang binary ------------------------------------------------------

def test_preflight_fails_without_darklang(monkeypatch: pytest.MonkeyPatch) -> None:
    args = _Args(llm_cli="claude", max_tokens=5, max_seconds=5, max_llm_calls=5)
    checks = run_preflight(args)
    c = next(c for c in checks if c.name == "darklang")
    assert not c.ok and "--allow-mock-smt" in c.detail and "darkos bootstrap --apply --build-darklang" in c.detail


def test_preflight_skips_darklang_when_mocked() -> None:
    assert not any(c.name == "darklang" for c in run_preflight(_Args(mock=True)))
    args = _Args(llm_cli="claude", allow_mock_smt=True, max_tokens=5, max_seconds=5, max_llm_calls=5)
    assert not any(c.name == "darklang" for c in run_preflight(args))


@pytest.mark.tool_lookup
def test_preflight_ok_with_darklang_bin(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    fake = tmp_path / "darklang"
    fake.write_text("#!/bin/sh\n")
    fake.chmod(0o755)
    monkeypatch.setenv("DARKLANG_BIN", str(fake))
    c = next(c for c in run_preflight(_Args(llm_cli="claude", max_tokens=5)) if c.name == "darklang")
    assert c.ok


def test_make_fails_fast_before_any_llm_call(_env: Path, monkeypatch: pytest.MonkeyPatch,
                                              capsys: pytest.CaptureFixture[str]) -> None:
    built: List[Any] = []
    monkeypatch.setattr(flow, "build_boot_llm_client", lambda a: built.append(a))
    rc = main(["make", PROSE, "--llm-cli", "claude", "--yes", "--name", "wc"])
    out = capsys.readouterr().out
    assert rc == 1 and not built and "darklang" in out and "--allow-mock-smt" in out
    assert not _env.exists()


def test_build_fails_fast_without_darklang(tmp_path: Path, capsys: pytest.CaptureFixture[str],
                                           monkeypatch: pytest.MonkeyPatch) -> None:
    proj = resolve_project(PROSE, into=tmp_path / "b").path
    assert draft_intent(proj, PROSE, None, slug="wc", mock=True).ok
    built: List[Any] = []
    monkeypatch.setattr(flow, "build_boot_llm_client", lambda a: built.append(a))
    assert main(["build", str(proj), "--llm-cli", "claude", "--yes"]) == 1
    assert not built and "--allow-mock-smt" in capsys.readouterr().out


def test_check_with_allow_mock_smt_ok(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["make", PROSE, "--check", "--llm-cli", "claude", "--allow-mock-smt"]) == 0


# --- 3. run_finished carries the reason ----------------------------------------------------------

def test_run_finished_event_carries_reason(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from darkos.make.build import SealResult
    monkeypatch.setattr(flow, "seal_intent", lambda *a, **k: SealResult(False, errors=[HINT]))
    main(["make", PROSE, "--mock", "--yes", "--name", "wc"])
    run_dir = next((_env / "wc" / ".darkos" / "runs").iterdir())
    rows = [json.loads(x) for x in (run_dir / "events.jsonl").read_text().splitlines()]
    fin = [r for r in rows if r["kind"] == "run_finished"][-1]["payload"]
    assert fin["status"] == "env_error" and fin["errors"] and "verifier not found" in fin["errors"][0] and "phase" in fin
    st = json.loads((run_dir / "status.json").read_text())
    assert st["summary"]["status"] == "env_error" and st["summary"]["errors"]


# --- 4. report derives phase/ambiguity from events ------------------------------------------------

def test_report_derives_phase_and_ambiguity_from_events(tmp_path: Path) -> None:
    run = tmp_path / "run"
    run.mkdir()
    ev = [{"seq": 1, "kind": "draft", "payload": {"ok": True, "score": 0.1}},
          {"seq": 2, "kind": "llm_call_start", "payload": {}},
          {"seq": 3, "kind": "spec_gate", "payload": {"ambiguity_score": 0.07, "findings": 0}},
          {"seq": 4, "kind": "planner_dag", "payload": {"n": 2}},
          {"seq": 5, "kind": "llm_call_end", "payload": {}}]
    (run / "events.jsonl").write_text("\n".join(json.dumps(e) for e in ev) + "\n")
    data = ReportData(tmp_path, "halted", {"errors": ["x"]}, tokens=1234, calls=7, seconds=61.0,
                      budget="max_tokens=600000 (flag), max_seconds=1500 (flag), max_llm_calls=60 (flag)")
    body = write_report(run, data).read_text()
    assert "Phase reached: planner_dag" in body and "Ambiguity: 0.07" in body and "n/a" not in body
    assert "max_tokens=600000 (flag)" in body and "1234 tokens, 7 calls" in body


def test_report_without_events_says_not_reached(tmp_path: Path) -> None:
    body = write_report(tmp_path, ReportData(tmp_path, "halted")).read_text()
    assert "n/a" not in body


# --- 5. budget defaults and sources ----------------------------------------------------------------

def test_budget_sources_default_env_flag(monkeypatch: pytest.MonkeyPatch) -> None:
    a = _Args(max_tokens=None, max_seconds=None, max_llm_calls=None)
    apply_budget_defaults(a)
    s = budget_summary(a)
    assert "max_tokens=2000000 (default)" in s and "max_seconds=3600" in s and "max_llm_calls=200 (default)" in s
    monkeypatch.setenv("DARKOS_MAKE_MAX_TOKENS", "111")
    b = _Args(max_tokens=None, max_seconds=50.0, max_llm_calls=None)
    apply_budget_defaults(b)
    s = budget_summary(b)
    assert "max_tokens=111 (env)" in s and "max_seconds=50" in s and "(flag)" in s


def test_check_prints_effective_budget(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["make", PROSE, "--check", "--llm-cli", "claude", "--allow-mock-smt", "--max-tokens", "600000"]) == 0
    out = capsys.readouterr().out
    assert "max_tokens=600000 (flag)" in out and "max_llm_calls=200 (default)" in out


# --- 7. draft prompt and prose-token post-check ---------------------------------------------------

def test_prompt_requires_sentence_coverage_and_answered_questions() -> None:
    from darkos.make.draft import SYSTEM_PROMPT
    low = SYSTEM_PROMPT.lower()
    assert "every distinct requirement" in low and "at least one req or assumption" in low
    assert "open questions" in low and "answer" in low


def test_prose_token_warnings() -> None:
    prose = "Run `wc-tool --verbose` and exit with code 3 on failure. Write to `out/result.json`. Use --strict."
    intent = "## 5.\n- [ ] REQ-1: `wc-tool --verbose` works `src/a.py`\n"
    warns = prose_token_warnings(prose, intent)
    blob = " ".join(warns)
    assert "out/result.json" in blob and "--strict" in blob and "exit code 3" in blob
    assert "--verbose" not in blob
    assert prose_token_warnings(PROSE, mock_draft(PROSE, "wc")) == []


def test_draft_result_carries_warnings(tmp_path: Path) -> None:
    prose = PROSE + " Also honour `--quiet`."
    pr = resolve_project(prose, into=tmp_path / "w")

    class _C:
        def complete(self, *a: Any, **k: Any) -> Dict[str, Any]:
            return {"intent_md": mock_draft(PROSE, "wc")}
    res = draft_intent(pr.path, prose, _C(), slug="wc")
    assert res.ok and any("--quiet" in w for w in res.warnings)


def test_scaffold_python_layout_writes_pytest_ini_for_src_layout(tmp_path):
    import subprocess
    from darkos.make.build import scaffold_python_layout
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_text("## 4. Layout\n- `src/pkg/core.py`\n", encoding="utf-8")
    assert scaffold_python_layout(tmp_path) == ["pytest.ini"]
    assert "pythonpath = src" in (tmp_path / "pytest.ini").read_text()
    assert scaffold_python_layout(tmp_path) == []  # idempotent: config now exists


def test_scaffold_python_layout_leaves_existing_pytest_config(tmp_path):
    from darkos.make.build import scaffold_python_layout
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_text("`src/pkg/core.py`\n", encoding="utf-8")
    (tmp_path / "pyproject.toml").write_text("[tool.pytest.ini_options]\npythonpath=['src']\n", encoding="utf-8")
    assert scaffold_python_layout(tmp_path) == []
    assert not (tmp_path / "pytest.ini").exists()


def test_draft_skeleton_writes_only_listed_python_targets(tmp_path):
    import subprocess
    from darkos.make.skeleton import draft_skeleton
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=tmp_path, check=True)
    (tmp_path / "planning").mkdir()
    (tmp_path / "planning" / "INTENT.md").write_text("Layout: `src/pkg/core.py`\n", encoding="utf-8")

    class C:
        def complete(self, system_prompt, user_prompt, json_output=True, **kw):
            return {"files": [
                {"path": "src/pkg/core.py", "content": "def f() -> int:\n    raise NotImplementedError\n"},
                {"path": "src/pkg/__init__.py", "content": ""},
                {"path": "../evil.py", "content": "x=1"},
                {"path": "src/other.py", "content": "x=1"},
                {"path": "src/pkg/bad.py", "content": "def ("},
            ]}

    res = draft_skeleton(tmp_path, C())
    assert sorted(res.written) == ["src/pkg/__init__.py", "src/pkg/core.py"]
    assert len(res.errors) == 3
    assert not (tmp_path.parent / "evil.py").exists()
    assert draft_skeleton(tmp_path, C()).skipped  # already exists -> no-op
