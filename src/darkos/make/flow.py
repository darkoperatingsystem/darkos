"""The make/build flow. Each step is a function returning a small result object (unit-testable)."""

from __future__ import annotations

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional, Tuple

from ..control.boot_session import build_boot_llm_client
from ..control.budget import BudgetExceededError
from .build import ConsoleRenderer, SealResult, anchor_state, run_pipeline, scaffold_python_layout, seal_intent
from .draft import DraftResult, draft_intent
from .preflight import apply_budget_defaults, budget_summary, preflight_ok, render_checks, run_preflight
from .project import ProjectResult, resolve_project
from .report import EXIT_ABORTED, EXIT_BUDGET_EXCEEDED, EXIT_FAILED, EXIT_USAGE, ReportData, classify_status, exit_code, final_state, write_report
from .review import ReviewInfo, build_review, confirm, render_review
from .steer_compat import create_run, halt_type, make_sink, steering_messages, wrap_client

MAX_PROSE_CHARS = 200_000
__all__ = ["read_prose", "resolve_project", "draft_intent", "build_review", "seal_intent", "run_preflight",
           "run_make", "run_build", "StepOutcome"]


@dataclass
class StepOutcome:
    ok: bool
    code: int = 0
    message: str = ""


class Console:
    """print() plus optional mirror to <run>/console.log (--run-log)."""

    def __init__(self, log_path: Optional[Path] = None) -> None:
        self.log_path = log_path

    def __call__(self, line: str = "") -> None:
        print(line, flush=True)
        if self.log_path is not None:
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")


EMPTY_SPEC = "empty spec: pass the prose as an argument or with --from FILE|-"


def read_prose(args: Any) -> Tuple[Optional[str], str]:
    """Prose from the positional arg or --from FILE|-. Returns (prose, error)."""
    src, pos = getattr(args, "from_file", None), getattr(args, "prose", None)
    if src and pos:
        return None, "give the spec either as an argument or with --from, not both"
    if src:
        try:
            text = sys.stdin.read() if src == "-" else Path(src).expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            return None, f"cannot read spec from {src}: {exc}"
    else:
        text = pos or ""
    if not text.strip():
        return None, EMPTY_SPEC
    if len(text) > MAX_PROSE_CHARS:
        return None, f"spec too large ({len(text)} chars, max {MAX_PROSE_CHARS})"
    return text, ""


def _threshold(args: Any) -> float:
    return float(getattr(args, "ambiguity_threshold", 0.25))


def _client_stats(client: Any) -> Tuple[int, int, float, Optional[bool]]:
    b = getattr(client, "budget", None)
    if b:
        measured = getattr(b, "has_measured_tokens", None)
        return int(getattr(b, "tokens_used", 0)), int(getattr(b, "calls", 0)), float(getattr(b, "elapsed", 0.0)), measured
    return 0, 0, 0.0, None


def _line_buffer() -> None:
    """Make redirected logs live: line-buffer stdout/stderr."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError, OSError):
            pass


def _progress_printer(out: Console) -> Callable[[int], None]:
    def _p(elapsed: int) -> None:
        out(f"  ... still working ({elapsed}s)")
    return _p


def _finish(run: Any, out: Console, data: ReportData, code: Optional[int] = None, client: Any = None,
            args: Any = None) -> int:
    data.tokens, data.calls, data.seconds, data.measured_tokens = _client_stats(client)
    data.steering = steering_messages(run)
    errors = [str(e) for e in list(data.state.get("errors", [])) + ([data.error] if data.error else [])]
    data.status = classify_status(data.status, errors)
    if args is not None and not data.budget:
        data.budget = budget_summary(args)
    path = write_report(run.path, data)
    run.finish(final_state(data.status), {"status": data.status, "report": str(path), "errors": errors,
                                          "phase": data.phase, **({"error": data.error} if data.error else {})})
    out(f"Status: {data.status}" + (f" | branch {data.state.get('branch')} @ {data.state.get('commit_sha')}" if data.status == "shipped" else ""))
    for e in errors:
        out(f"  ! {e}")
    out(f"Report: {path}")
    return exit_code(data.status) if code is None else code


def _restore_max_tasks(prev: Optional[str]) -> None:
    import os
    if prev is None:
        os.environ.pop("DARKOS_PLAN_MAX_TASKS", None)


def _build_phase(project: Path, args: Any, run: Any, out: Console, client: Any, seal: bool) -> int:
    """Steps 4-7 for an already reviewed project: seal, preflight, pipeline, report."""
    profile, lang_id = _resolve_lang(args, project=project)
    args.lang = lang_id  # persist resolved id for report / downstream
    checks = run_preflight(args, project, need_intent=True, yes_unbounded=bool(getattr(args, "yes_unbounded", False)),
                           profile=profile)
    out("Preflight:\n" + render_checks(checks))
    if not preflight_ok(checks):
        return _finish(run, out, ReportData(project, "preflight_failed", error="preflight failed: " + "; ".join(c.detail for c in checks if not c.ok and c.fatal)), client=client, args=args)
    if seal:
        sealed: SealResult = seal_intent(project, _threshold(args), allow_mock_smt=bool(getattr(args, "mock", False) or getattr(args, "allow_mock_smt", False)),
                                         profile=profile)
        if not sealed.ok:
            return _finish(run, out, ReportData(project, "spec_ambiguous", {"errors": sealed.errors}, phase="seal"), client=client, args=args)
        out(f"Intent anchor sealed: {sealed.anchor_id}")
    if scaffolded := scaffold_python_layout(project, profile=profile):
        out(f"Scaffolded: {', '.join(scaffolded)}")
    if not getattr(args, "mock", False):
        from .skeleton import draft_skeleton
        sk = draft_skeleton(project, client, profile=profile)
        if sk.written:
            out(f"Skeleton: {', '.join(sk.written)}")
        for e in sk.errors:
            out(f"  ! {e}")
    import os as _os
    prev_max = _os.environ.get("DARKOS_PLAN_MAX_TASKS")
    max_tasks = getattr(args, "max_tasks", None)
    if prev_max is None and max_tasks:  # opt-in collapse; an operator-set env value wins; restored after the run
        _os.environ["DARKOS_PLAN_MAX_TASKS"] = str(int(max_tasks))
    renderer = ConsoleRenderer(out)
    sink, last = make_sink(run), {"phase": ""}

    def on_event(node: str, payload: Any) -> None:
        last["phase"] = node
        renderer(node, payload)
        sink(node, payload)

    try:
        state = run_pipeline(project, args, client, on_event, profile=profile,
                             steer_source=getattr(run, "pending_constraints", None))
    except halt_type() as exc:
        _restore_max_tasks(prev_max)
        out(f"Run halted by steering ({exc}). Resume with: darkos build {project}")
        return _finish(run, out, ReportData(project, "aborted", error=str(exc), phase=last["phase"]), EXIT_ABORTED, client, args)
    except BudgetExceededError as exc:
        _restore_max_tasks(prev_max)
        return _finish(run, out, ReportData(project, "budget_exceeded", error=str(exc), phase=last["phase"]), EXIT_BUDGET_EXCEEDED, client, args)
    except Exception as exc:
        _restore_max_tasks(prev_max)
        return _finish(run, out, ReportData(project, "failed", error=f"{type(exc).__name__}: {exc}", phase=last["phase"]), client=client, args=args)
    _restore_max_tasks(prev_max)
    # Post-pipeline budget check: the pipeline may return normally after wall-clock or token
    # budget is exhausted (e.g. a patched/slow stage that doesn't call before_call itself).
    _budget = getattr(client, "budget", None)
    if _budget is not None:
        try:
            _budget.check()
        except BudgetExceededError as _exc:
            return _finish(run, out, ReportData(project, "budget_exceeded", error=str(_exc), phase=last["phase"]), EXIT_BUDGET_EXCEEDED, client, args)
    return _finish(run, out, ReportData(project, str(state.get("status", "halted")), state, phase=last["phase"]), client=client, args=args)


def _review_and_confirm(project: Path, args: Any, run: Any, out: Console, client: Any) -> Optional[int]:
    """Steps 3: print review; return an exit code to stop with, or None to continue."""
    info: ReviewInfo = build_review(project, args, _threshold(args))
    out(render_review(info))
    run.emit("review", {"score": info.score, "requirements": len(info.criteria), "tasks": info.tasks})
    if getattr(args, "plan_only", False):
        return _finish(run, out, ReportData(project, "halted", error="plan-only: stopped after review"), 0, client, args)
    ok = confirm(bool(getattr(args, "yes", False)), "Build this?")
    if ok is None:
        out("Not confirmed: stdin is not a TTY. Re-run with --yes to build, or review the intent first.")
        return _finish(run, out, ReportData(project, "halted", error="not confirmed (non-interactive without --yes)"), EXIT_USAGE, client, args)
    if not ok:
        out("Not confirmed. Edit the intent, then run `darkos build` on the project.")
        return _finish(run, out, ReportData(project, "halted", error="declined at review"), EXIT_USAGE, client, args)
    return None


def _resolve_lang(args: Any, project: Optional[Path] = None) -> Tuple[Any, str]:
    """Return (profile, lang_id) or raise SystemExit(2) for unknown/unavailable --lang."""
    from ..langs.registry import UnknownLanguageError, known_ids, resolve_selected_profile
    explicit = getattr(args, "lang", None) or None
    intent_text = ""
    if project is not None:
        intent = Path(project) / "planning" / "INTENT.md"
        if intent.is_file():
            try:
                intent_text = intent.read_text(encoding="utf-8")
            except OSError:
                intent_text = ""
    try:
        # Empty --lang means detect from project/intent; explicit default in CLI is "python".
        profile = resolve_selected_profile(
            lang=explicit, project=project, intent_text=intent_text, require_available=True,
        )
        return profile, profile.id
    except UnknownLanguageError as exc:
        msg = str(exc)
        if explicit and "not implemented" in msg:
            print(f"error: --lang {explicit!r} profile not implemented yet; see docs/LANGUAGES.md", flush=True)
        elif explicit:
            print(f"error: unknown --lang {explicit!r}. Known ids: {known_ids()}", flush=True)
        else:
            print(f"error: {msg}", flush=True)
        raise SystemExit(2) from None


def _validate_lang(args: Any) -> Optional[Tuple[Any, str]]:
    """Backward-compatible alias used by early make/build entry checks."""
    return _resolve_lang(args, project=None)


def run_make(args: Any) -> int:
    out = Console()
    prose, err = read_prose(args)
    # `make --check` is a preflight that creates nothing, so it needs no spec (docs/MAKE.md).
    if prose is None and not (getattr(args, "check", False) and err == EMPTY_SPEC):
        out(f"error: {err}")
        return EXIT_USAGE
    profile, lang_id = _resolve_lang(args, project=None)  # exit 2 on unknown/unavailable lang
    args.lang = lang_id
    apply_budget_defaults(args)
    _line_buffer()
    checks = run_preflight(args, None, yes_unbounded=bool(getattr(args, "yes_unbounded", False)), profile=profile)
    if getattr(args, "check", False) or not preflight_ok(checks):
        out("Preflight:\n" + render_checks(checks))
        return 0 if preflight_ok(checks) else EXIT_FAILED
    if prose is None:  # only `--check` gets this far without a spec, and it returned above
        out(f"error: {err}")
        return EXIT_USAGE
    pr: ProjectResult = resolve_project(prose, into=getattr(args, "into", None), name=getattr(args, "name", "") or "",
                                        resume=bool(getattr(args, "resume", False)), lang=lang_id)
    if not pr.ok:
        out(f"error: {pr.error}")
        return EXIT_USAGE
    project = pr.path
    out(f"Project: {project}")
    run = create_run(project)
    if getattr(args, "run_log", False):
        out.log_path = run.path / "console.log"
    client: Any = None
    try:
        client = wrap_client(build_boot_llm_client(args), run, _progress_printer(out))
        intent = project / "planning" / "INTENT.md"
        if not (pr.resumed and intent.is_file()):
            d: DraftResult = draft_intent(project, prose, client, slug=pr.slug, mock=bool(getattr(args, "mock", False)),
                                          threshold=_threshold(args), profile=profile)
            run.emit("draft", {"ok": d.ok, "score": d.score, "rounds": d.rounds, "warnings": len(d.warnings)})
            for w in d.warnings:
                out(f"warning: {w}")
            if not d.ok:
                out(f"INTENT.md draft failed the spec gate (ambiguity {d.score:.2f}) after {d.rounds} repair round(s):")
                for f in d.findings:
                    out(f"  - {f}")
                msg = d.error or "draft failed"
                out(f"{msg}\nEdit {intent} and run: darkos build {project}")
                return _finish(run, out, ReportData(project, "spec_ambiguous", {"errors": d.findings}, error=msg, phase="draft"), client=client, args=args)
        stop = _review_and_confirm(project, args, run, out, client)
        if stop is not None:
            return stop
        return _build_phase(project, args, run=run, out=out, client=client, seal=True)
    except halt_type() as exc:
        out(f"Run halted by steering ({exc}). Resume with: darkos make --resume --into {project} ...")
        return _finish(run, out, ReportData(project, "aborted", error=str(exc)), EXIT_ABORTED, client, args)


def run_build(args: Any) -> int:
    out = Console()
    project = Path(getattr(args, "path", None) or Path.cwd()).expanduser().resolve()
    profile, lang_id = _resolve_lang(args, project=project)  # exit 2; honors marker when --lang omitted
    args.lang = lang_id
    apply_budget_defaults(args)
    _line_buffer()
    if getattr(args, "check", False) or (project / "planning" / "INTENT.md").is_file():
        checks = run_preflight(args, project, need_intent=True, yes_unbounded=bool(getattr(args, "yes_unbounded", False)),
                               profile=profile)
        if getattr(args, "check", False) or not preflight_ok(checks):
            out("Preflight:\n" + render_checks(checks))
            return 0 if preflight_ok(checks) else EXIT_FAILED
    if not (project / "planning" / "INTENT.md").is_file():
        out(f"error: no planning/INTENT.md in {project}; use `darkos make` to draft one.")
        return EXIT_USAGE
    run = create_run(project)
    if getattr(args, "run_log", False):
        out.log_path = run.path / "console.log"
    client: Any = None
    try:
        client = wrap_client(build_boot_llm_client(args), run, _progress_printer(out))
        stop = _review_and_confirm(project, args, run, out, client)
        if stop is not None:
            return stop
        return _build_phase(project, args, run=run, out=out, client=client, seal=anchor_state(project) != "ok")
    except halt_type() as exc:
        out(f"Run halted by steering ({exc}). Resume with: darkos build {project}")
        return _finish(run, out, ReportData(project, "aborted", error=str(exc)), EXIT_ABORTED, client, args)
