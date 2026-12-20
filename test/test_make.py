"""Hermetic tests for `darkos make` / `darkos build` (no network, no agents, no containers)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Dict, List

import pytest

from darkos.cli import main
from darkos.control.spec_gate import SpecGate
from darkos.make import flow
from darkos.make.draft import check_structure, draft_intent, mock_draft
from darkos.make.project import MARKER, derive_slug, resolve_project
from darkos.make.report import ReportData, render_report

PROSE = ("Build a word counter. `src/wordcount.py` must return the number of words in a string. "
         "It must return 0 for an empty string.")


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
    for v in ("DARKOS_MAX_TOKENS", "DARKOS_MAX_SECONDS", "DARKOS_MAX_LLM_CALLS", "DARKOS_LLM_PROVIDER"):
        monkeypatch.delenv(v, raising=False)
    return root


def _git(p: Path, *a: str) -> str:
    return subprocess.run(["git", *a], cwd=p, capture_output=True, text=True, check=True).stdout.strip()


def _stub_pipeline(monkeypatch: pytest.MonkeyPatch, state: Dict[str, Any], events: List[str] | None = None) -> List[Any]:
    calls: List[Any] = []

    def fake(project: Path, args: Any, client: Any, on_event: Any, **_kw: Any) -> Dict[str, Any]:
        calls.append(project)
        for node in events or ["spec_gate", "planner_dag"]:
            on_event(node, {"n": 1})
        return dict(state)

    monkeypatch.setattr(flow, "run_pipeline", fake)
    return calls


# --- slug / project -------------------------------------------------------------------------------

def test_slug_derivation_ascii_dashes_and_length() -> None:
    s = derive_slug("Please build the Café Ünïcode word-counter tool that handles very long descriptions of things")
    assert s.isascii() and s == s.lower() and len(s) <= 40 and " " not in s
    assert s.startswith("build-cafe")
    assert derive_slug("!!!") == "project"


def test_slug_collision_suffix(_env: Path) -> None:
    first = resolve_project(PROSE)
    second = resolve_project(PROSE)
    third = resolve_project(PROSE)
    assert first.ok and first.path.name == first.slug
    assert second.path.name == first.slug + "-2" and third.path.name == first.slug + "-3"


def test_project_creation_git_state_and_prompt(tmp_path: Path) -> None:
    pr = resolve_project(PROSE, into=tmp_path / "p1")
    assert pr.created and (pr.path / MARKER).is_file()
    assert (pr.path / "planning" / "PROMPT.md").read_text().strip() == PROSE
    assert _git(pr.path, "branch", "--show-current") == "main"
    assert _git(pr.path, "log", "--oneline").count("\n") == 0 and _git(pr.path, "log", "--oneline")
    ignore = (pr.path / ".gitignore").read_text()
    assert ".darkos/" in ignore and "__pycache__" in ignore and ".venv" in ignore
    assert _git(pr.path, "config", "--get", "user.name")  # repo-local or global identity exists
    assert _git(pr.path, "status", "--porcelain") == ""


def test_resume_rules(tmp_path: Path) -> None:
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    (foreign / "x.txt").write_text("hi")
    assert not resolve_project(PROSE, into=foreign).ok
    assert not resolve_project(PROSE, into=foreign, resume=True).ok  # not a make project
    mine = tmp_path / "mine"
    assert resolve_project(PROSE, into=mine).ok
    refused = resolve_project(PROSE, into=mine)
    assert not refused.ok and "--resume" in refused.error
    again = resolve_project(PROSE, into=mine, resume=True)
    assert again.ok and again.resumed


# --- drafting -------------------------------------------------------------------------------------

def test_mock_draft_passes_real_spec_gate(tmp_path: Path) -> None:
    pr = resolve_project(PROSE, into=tmp_path / "m")
    res = draft_intent(pr.path, PROSE, None, slug=pr.slug, mock=True)
    assert res.ok and res.score <= 0.25, res
    spec = SpecGate().ingest_and_score(pr.path)
    assert spec.ambiguity_score <= 0.25 and "src/wordcount.py" in spec.target_paths
    assert spec.acceptance_criteria and spec.non_goals
    assert check_structure((pr.path / "planning" / "INTENT.md").read_text()) == []


def test_mock_draft_flags_assumed_layout() -> None:
    text = mock_draft("A tool that adds numbers. It must return the sum.", "adder")
    assert "ASSUMPTION:" in text and "TBD" not in text


class _Stub:
    def __init__(self, replies: List[Any]) -> None:
        self.replies, self.calls = replies, []

    def complete(self, system_prompt: str, user_prompt: str, **kw: Any) -> Dict[str, Any]:
        self.calls.append(user_prompt)
        return {"intent_md": self.replies[min(len(self.calls) - 1, len(self.replies) - 1)]}


BAD = "# Intent: x\n\n## 1. Problem Statement\nTBD ???\n"


def test_repair_round_fixes_ambiguous_draft(tmp_path: Path) -> None:
    pr = resolve_project(PROSE, into=tmp_path / "r")
    stub = _Stub([BAD, mock_draft(PROSE, "wc")])
    res = draft_intent(pr.path, PROSE, stub, slug="wc")
    assert res.ok and res.rounds == 1 and len(stub.calls) == 2
    assert "findings" in stub.calls[1]


def test_repair_gives_up_after_two_rounds(tmp_path: Path) -> None:
    pr = resolve_project(PROSE, into=tmp_path / "g")
    stub = _Stub([BAD])
    res = draft_intent(pr.path, PROSE, stub, slug="wc")
    assert not res.ok and len(stub.calls) == 3 and res.findings and "darkos build" in res.error


def test_check_structure_accepts_root_level_cargo_toml() -> None:
    """Rust manifests live at repo root; owning path must not require a slash."""
    text = "\n".join([
        "# Intent: wordfreq",
        "",
        "## 1. Problem Statement",
        "Count words.",
        "",
        "## 2. Context and Assumptions",
        "- ASSUMPTION: stdin when no args.",
        "",
        "## 3. Constraints",
        "- stdlib only",
        "",
        "## 4. Architecture and File Layout",
        "- `src/main.rs`",
        "",
        "## 5. Quantitative Acceptance Criteria",
        '- [ ] REQ-1: package name is wordfreq and edition is 2021 `Cargo.toml`',
        '- [ ] REQ-2: empty dependencies table `Cargo.toml`',
        '- [ ] REQ-3: exits 0 on success `src/main.rs`',
        '- [ ] REQ-4: integration tests cover empty input `tests/cli_tests.rs`',
        "",
        "## 6. Non-Goals",
        "- no crates.io deps",
        "",
        "## 7. Open Questions",
        "- None",
        "",
    ])
    assert check_structure(text) == []


# --- CLI flow -------------------------------------------------------------------------------------

def test_plan_only_stops_after_review(_env: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_pipeline(monkeypatch, {"status": "shipped"})
    assert main(["make", PROSE, "--mock", "--plan-only", "--name", "wc"]) == 0
    out = capsys.readouterr().out
    assert "INTENT REVIEW" in out and "REQ-1" in out and "Budget" in out and not calls
    assert (_env / "wc" / "planning" / "INTENT.md").is_file()
    assert not (_env / "wc" / "planning" / "intent_anchor.json").exists()


def test_non_tty_without_yes_exits_2(_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    calls = _stub_pipeline(monkeypatch, {"status": "shipped"})
    assert main(["make", PROSE, "--mock", "--name", "wc"]) == 2
    assert "--yes" in capsys.readouterr().out and not calls


def test_usage_errors(capsys: pytest.CaptureFixture[str], tmp_path: Path) -> None:
    assert main(["make"]) == 2
    f = tmp_path / "s.md"
    f.write_text(PROSE)
    assert main(["make", PROSE, "--from", str(f)]) == 2


def test_spec_from_file(_env: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    f = tmp_path / "spec.md"
    f.write_text(PROSE)
    _stub_pipeline(monkeypatch, {"status": "shipped", "branch": "factory/M1-Phase-1", "commit_sha": "abc"})
    assert main(["make", "--from", str(f), "--mock", "--yes", "--name", "fromfile"]) == 0
    assert (_env / "fromfile" / "planning" / "PROMPT.md").read_text().strip() == PROSE


def test_budget_refusal_for_unbounded_real_run(monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    rc = main(["make", PROSE, "--check", "--llm-cli", "claude", "--allow-mock-smt", "--max-tokens", "0", "--max-seconds", "0", "--max-llm-calls", "0"])
    assert rc == 1 and "budget" in capsys.readouterr().out
    rc = main(["make", PROSE, "--check", "--llm-cli", "claude", "--max-tokens", "0", "--max-seconds", "0",
               "--max-llm-calls", "0", "--allow-mock-smt", "--yes-unbounded"])
    assert rc == 0


def test_default_budget_applied_and_check_does_not_create_project(_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["make", PROSE, "--check", "--llm-cli", "claude", "--allow-mock-smt"]) == 0
    assert not _env.exists()
    assert main(["make", PROSE, "--check"]) == 1  # no agent selected
    assert "no coding agent" in capsys.readouterr().out


def test_check_needs_no_spec(_env: Path, capsys: pytest.CaptureFixture[str]) -> None:
    # README quick start step 3: `darkos make --check --llm-cli claude` is a preflight with no spec
    assert main(["make", "--check", "--llm-cli", "claude", "--allow-mock-smt"]) == 0
    assert "Preflight" in capsys.readouterr().out and not _env.exists()
    assert main(["make", "--llm-cli", "claude"]) == 2  # a real run still needs a spec
    assert "empty spec" in capsys.readouterr().out


@pytest.mark.parametrize("status,code,needle", [
    ("shipped", 0, "darkos approve --latest --repo"),
    ("halted", 1, "adjust planning/INTENT.md"),
    ("spec_ambiguous", 1, "Edit planning/INTENT.md"),
    ("gate_lock_violation", 1, "locked test or protected gate"),
])
def test_report_and_exit_codes_per_status(_env: Path, monkeypatch: pytest.MonkeyPatch, status: str, code: int, needle: str) -> None:
    state = {"status": status, "errors": ["boom"], "branch": "factory/M1-Phase-1", "commit_sha": "abc1234", "ambiguity_score": 0.1}
    _stub_pipeline(monkeypatch, state)
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc"]) == code
    reports = list((_env / "wc" / ".darkos" / "runs").glob("*/REPORT.md"))
    assert len(reports) == 1
    body = reports[0].read_text()
    assert f"Status: {status}" in body and needle in body and "darkos build" in body and "darkos watch" in body
    assert ("factory/M1-Phase-1" in body) == (status == "shipped")
    assert (_env / "wc" / "planning" / "intent_anchor.json").is_file()
    assert "Seal intent anchor" in _git(_env / "wc", "log", "--format=%s")


def test_budget_exhausted_report_text() -> None:
    body = render_report(ReportData(Path("/p"), "halted", {"errors": ["Budget exceeded: max_tokens (limit 5, used 9)"]}))
    assert "budget" in body.lower() and "--max-tokens" in body


def test_pipeline_crash_is_failed_exit_1(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    def boom(*a: Any, **k: Any) -> Dict[str, Any]:
        raise RuntimeError("kaboom")
    monkeypatch.setattr(flow, "run_pipeline", boom)
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc"]) == 1
    assert "kaboom" in next((_env / "wc" / ".darkos" / "runs").glob("*/REPORT.md")).read_text()


def test_steering_halt_exits_130(_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    halt = flow.halt_type()

    def stop(*a: Any, **k: Any) -> Dict[str, Any]:
        raise halt("halted by operator")
    monkeypatch.setattr(flow, "run_pipeline", stop)
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc"]) == 130
    out = capsys.readouterr().out
    assert "darkos build" in out
    assert "Status: aborted" in out


def test_console_renderer_one_line_per_event(_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    _stub_pipeline(monkeypatch, {"status": "shipped"}, events=["spec_gate", "planner_dag", "test_synth"])
    main(["make", PROSE, "--mock", "--yes", "--name", "wc", "--run-log"])
    out = capsys.readouterr().out
    assert sum(1 for ln in out.splitlines() if ln.startswith("[00:0") and "spec_gate" in ln) == 1
    assert (next((_env / "wc" / ".darkos" / "runs").iterdir()) / "console.log").is_file()


def test_llm_draft_failure_exits_1_without_build(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _stub_pipeline(monkeypatch, {"status": "shipped"})
    monkeypatch.setattr(flow, "build_boot_llm_client", lambda a: _Stub([BAD]))
    assert main(["make", PROSE, "--llm-cli", "claude", "--allow-mock-smt", "--yes", "--name", "wc"]) == 1
    assert not calls
    assert not (_env / "wc" / "planning" / "intent_anchor.json").exists()


def test_resume_skips_drafting(_env: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _stub_pipeline(monkeypatch, {"status": "halted", "errors": ["x"]})
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc"]) == 1
    intent = _env / "wc" / "planning" / "INTENT.md"
    intent.write_text(intent.read_text() + "\n<!-- edited -->\n")
    _git(_env / "wc", "add", "-A")
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc"]) == 2  # exists without --resume
    assert main(["make", PROSE, "--mock", "--yes", "--name", "wc", "--resume"]) == 1
    assert "<!-- edited -->" in intent.read_text()


# --- darkos build ---------------------------------------------------------------------------------

def _prepared(tmp_path: Path) -> Path:
    pr = resolve_project(PROSE, into=tmp_path / "built")
    assert draft_intent(pr.path, PROSE, None, slug="wc", mock=True).ok
    return pr.path


def test_build_on_prepared_fixture(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    proj = _prepared(tmp_path)
    calls = _stub_pipeline(monkeypatch, {"status": "shipped", "branch": "factory/M1-Phase-1", "commit_sha": "abc"})
    assert main(["build", str(proj), "--mock", "--yes"]) == 0
    assert calls == [proj] and (proj / "planning" / "intent_anchor.json").is_file()
    from darkos.make.build import anchor_state
    assert anchor_state(proj) == "ok"
    (proj / "planning" / "INTENT.md").write_text((proj / "planning" / "INTENT.md").read_text() + "\n- extra\n")
    assert anchor_state(proj) == "stale"


def test_build_plan_only_and_check_and_missing_intent(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    proj = _prepared(tmp_path)
    calls = _stub_pipeline(monkeypatch, {"status": "shipped"})
    assert main(["build", str(proj), "--mock", "--plan-only"]) == 0 and not calls
    assert main(["build", str(proj), "--mock", "--check"]) == 0
    assert main(["build", str(proj), "--mock"]) == 2  # non-TTY, no --yes
    empty = tmp_path / "empty"
    empty.mkdir()
    assert main(["build", str(empty), "--mock", "--yes"]) == 2


# --- end to end with the real pipeline and the mock LLM ----------------------------------------

def test_e2e_mock_runs_real_pipeline_and_halts_honestly(_env: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]) -> None:
    """The mock LLM never writes code, so the real ShipPipeline cannot ship: it must halt, not fake success."""
    monkeypatch.setenv("DARKOS_ALLOW_HOST_EXEC", "1")
    rc = main(["make", PROSE, "--mock", "--yes", "--name", "e2e", "--executor", "subprocess"])
    out = capsys.readouterr().out
    assert "spec_gate" in out and "planner_dag" in out
    assert rc == 1 and "Status: shipped" not in out
    report = next((_env / "e2e" / ".darkos" / "runs").glob("*/REPORT.md")).read_text()
    assert "Status:" in report and "darkos build" in report
