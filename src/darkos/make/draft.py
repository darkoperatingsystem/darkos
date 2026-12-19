"""Step 2: turn the prose spec into a structured planning/INTENT.md that passes the spec gate."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, List

from ..control.spec_gate import SpecGate, _PATH_RE
from .steer_compat import halt_type

MAX_REPAIR_ROUNDS = 2
SECTIONS = ("1. Problem Statement", "2. Context", "3. Constraints", "4. Architecture",
            "5. Quantitative Acceptance Criteria", "6. Non-Goals", "7. Open Questions")
_UNRESOLVED = re.compile(r"\b(?:TBD|TODO|FIXME)\b|\?\?\?", re.IGNORECASE)
_REQ_LINE = re.compile(r"^\s*-\s*\[[ xX]?\]\s*(.+)$", re.MULTILINE)
# Owning path: root file (`Cargo.toml`) or nested (`src/main.rs`). Require a file extension.
_BACKTICK_PATH = re.compile(r"`(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.[A-Za-z0-9]+`")

SYSTEM_PROMPT = """You convert a user's prose specification into planning/INTENT.md for a spec-gated build pipeline.
Reply with JSON: {"intent_md": "<the full markdown file>"}. The markdown MUST have exactly these sections, in order:
# Intent: <short title>
## 1. Problem Statement      (what and why, restating only what the prose says)
## 2. Context and Assumptions (anything NOT stated in the prose goes here, each line prefixed `ASSUMPTION:`)
## 3. Constraints            (bullets, only constraints stated in the prose)
## 4. Architecture and File Layout (bullets; every file as a backticked relative path with extension, e.g. `src/app.py`)
## 5. Quantitative Acceptance Criteria (one checkbox bullet per requirement: `- [ ] REQ-1: <measurable predicate> `<owning/relative/path.ext>``)
## 6. Non-Goals              (bullets)
## 7. Open Questions         (bullets; may say None)
HARD RULES: do not invent requirements; every REQ must come from the prose; anything extra is an ASSUMPTION line in section 2.
COVERAGE: every distinct requirement or constraint sentence in the prose must map to at least one REQ or ASSUMPTION; do not drop any.
Keep every literal token from the prose (backticked words, --flags, exit codes, file paths) verbatim in the file.
OPEN QUESTIONS: a question the prose already answers must be answered in the relevant section, not left open; list only genuinely unanswerable questions.
Every REQ has a measurable predicate (returns/exits 0/passes/raises/rejects/emits, or a number/comparison) AND a backticked owning path.
Never write TBD, TODO, FIXME or ???. Do not put test files in the file layout; tests are generated and locked separately."""


@dataclass
class DraftResult:
    ok: bool
    score: float = 1.0
    findings: List[str] = field(default_factory=list)
    rounds: int = 0
    error: str = ""
    warnings: List[str] = field(default_factory=list)


_PROSE_BACKTICK = re.compile(r"`([^`\n]{2,80})`")
_PROSE_FLAG = re.compile(r"(?<![\w`-])(--[A-Za-z][\w-]*)")
_PROSE_EXIT = re.compile(r"\bexit(?:s|ing)?(?:\s+with)?(?:\s+(?:code|status))\s+(\d+)", re.IGNORECASE)


def prose_token_warnings(prose: str, intent: str) -> List[str]:
    """Warn about code/flag/path/exit-code tokens that the prose mentions but INTENT.md never does."""
    warns: List[str] = []
    seen: set = set()
    tokens = [m.group(1).strip() for m in _PROSE_BACKTICK.finditer(prose)] + _PROSE_FLAG.findall(prose)
    for tok in tokens:
        if tok and tok not in seen:
            seen.add(tok)
            if tok not in intent:
                warns.append(f"the spec mentions `{tok}` but the drafted INTENT.md does not; check it was not dropped")
    for m in _PROSE_EXIT.finditer(prose):
        num = m.group(1)
        label = f"exit code {num}"
        if label not in seen:
            seen.add(label)
            if not re.search(rf"exit[^\n]{{0,30}}\b{num}\b", intent, re.IGNORECASE):
                warns.append(f"the spec mentions {label} but the drafted INTENT.md does not; check it was not dropped")
    return warns


def _sentences(prose: str) -> List[str]:
    parts = re.split(r"(?<=[.!?])\s+|\n+", prose.strip())
    out = [re.sub(r"^[-*\d.)\s]+", "", p).strip() for p in parts]
    return [p[:200] for p in out if len(p) > 3][:8]


def mock_draft(prose: str, slug: str, *, default_path: str | None = None) -> str:
    """Deterministic offline drafter: every REQ is a sentence of the prose; extras are flagged ASSUMPTION."""
    found = [m for m in _PATH_RE.findall(prose) if not m.startswith(("test/", "tests/"))]
    mod = re.sub(r"[^a-z0-9_]", "_", slug.lower()).strip("_") or "app"
    paths = list(dict.fromkeys(found)) or [default_path or f"src/{mod}.py"]
    assume = [] if found else [f"- ASSUMPTION: no file layout was given; the implementation lives in `{paths[0]}`."]
    reqs = [f"- [ ] REQ-{i}: `{paths[(i - 1) % len(paths)]}` satisfies \"{s}\" and the acceptance tests pass with exit code 0"
            for i, s in enumerate(_sentences(prose) or [prose.strip()[:200]], start=1)]
    problem = " ".join(prose.split())[:600]
    return "\n".join([
        f"# Intent: {slug}", "", "## 1. Problem Statement", problem, "",
        "## 2. Context and Assumptions", *(assume or ["- The prompt is the only source of requirements."]), "",
        "## 3. Constraints", "- Only behaviour stated in the original prompt is in scope.", "",
        "## 4. Architecture and File Layout", *[f"- `{p}`" for p in paths], "",
        "## 5. Quantitative Acceptance Criteria", *reqs, "",
        "## 6. Non-Goals", "- Features, integrations or tooling beyond those stated in the original prompt.", "",
        "## 7. Open Questions", "- None.", ""])


def check_structure(text: str) -> List[str]:
    """Structural problems the spec gate would not catch on its own."""
    problems: List[str] = []
    for sec in SECTIONS:
        if not re.search(r"^##\s*" + re.escape(sec.split(".", 1)[0]) + r"\.", text, re.MULTILINE):
            problems.append(f"missing section '## {sec}'")
    if _UNRESOLVED.search(text):
        problems.append("contains TBD/TODO/FIXME/??? marker")
    sec5 = re.search(r"##\s*5\.[^\n]*\n(.*?)(?=\n##|\Z)", text, re.DOTALL)
    for crit in _REQ_LINE.findall(sec5.group(1)) if sec5 else []:
        if not _BACKTICK_PATH.search(crit):
            problems.append(f"criterion has no backticked owning path: {crit[:80]}")
    return problems


def _extract_md(reply: Any) -> str:
    if isinstance(reply, str):
        text = reply
    elif isinstance(reply, dict):
        files = reply.get("files")
        first = files[0] if isinstance(files, list) and files and isinstance(files[0], dict) else {}
        text = str(reply.get("intent_md") or reply.get("text") or reply.get("content") or first.get("content") or "")
    else:
        text = ""
    text = text.strip()
    fence = re.match(r"^```(?:markdown|md)?\n(.*?)\n```$", text, re.DOTALL)
    return (fence.group(1) if fence else text).strip() + "\n" if text else ""


def draft_intent(project: Path, prose: str, client: Any, *, slug: str = "project", mock: bool = False,
                 threshold: float = 0.25, max_rounds: int = MAX_REPAIR_ROUNDS,
                 profile: Any = None) -> DraftResult:
    """Draft planning/INTENT.md; validate with SpecGate; up to `max_rounds` LLM repair rounds."""
    target = Path(project) / "planning" / "INTENT.md"
    target.parent.mkdir(parents=True, exist_ok=True)
    gate = SpecGate(ambiguity_threshold=threshold, allow_mock_smt=True)
    text, result = "", DraftResult(False)
    problems: List[str] = []
    if mock:
        default_path = None
        if profile is not None and hasattr(profile, "default_source_path"):
            default_path = profile.default_source_path(slug, "main")
        text = mock_draft(prose, slug, default_path=default_path)
    elif client is None:
        return DraftResult(False, error="no LLM client available to draft INTENT.md (use --llm-cli/--llm-cvm or --mock)")
    for rnd in range(0, (0 if mock else max_rounds) + 1):
        if not mock:
            user = json.dumps({"prose": prose, **({"previous_draft": text, "findings": problems,
                                                   "instruction": "Fix every finding; change nothing else."} if rnd else {})})
            try:
                reply = client.complete(SYSTEM_PROMPT, user, temperature=0.2, json_output=True)
            except halt_type():
                raise
            except Exception as exc:
                return DraftResult(False, rounds=rnd, error=f"LLM draft failed: {type(exc).__name__}: {exc}")
            text = _extract_md(reply)
            if not text:
                problems = ["reply contained no intent_md"]
                result = DraftResult(False, rounds=rnd, findings=problems)
                continue
        target.write_text(text, encoding="utf-8")
        spec = gate.ingest_and_score(Path(project))
        struct = check_structure(text)
        problems = struct + [f.reason for f in spec.findings]
        result = DraftResult(not struct and spec.ambiguity_score <= threshold, spec.ambiguity_score, problems, rnd)
        if result.ok:
            result.warnings = prose_token_warnings(prose, text)
            return result
    if not result.ok and not result.error:
        result.error = ("INTENT.md draft still fails the spec gate after repair rounds; edit planning/INTENT.md "
                        "by hand, then run `darkos build <project>`.")
    return result
