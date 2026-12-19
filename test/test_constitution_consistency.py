"""Constitution consistency (uplift PLAN 0.1, ADR 0002).

The normative documents must agree on a small set of facts: human authority,
merge authority, the coverage floor, the warnings rule, the tenet count and the
generated tenet summary. The checks key on facts and forbidden phrases, not on
prose, so wording can change without breaking the test.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Iterator, Tuple

import pytest

from darkos.control.tenets_doc import parse_tenets, render_tenets_doc

REPO_ROOT = Path(__file__).resolve().parent.parent

NORMATIVE_DOCS: Tuple[str, ...] = (
    "FACTORY_INSTRUCTIONS.md",
    "docs/TENETS.md",
    "AGENTS.md",
    "CLAUDE.md",
    "planning/PROJECT.md",
    "standards/03_DEV_HYGIENE_AND_GIT_WORKFLOW.md",
    "standards/04_TESTING_AND_VERIFICATION_BAR.md",
    "standards/29_HUMAN_PRIMACY_AND_DUAL_AUDIENCE_ARTIFACTS.md",
    "standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md",
)

# Phrases that contradict Tenet 18 / ADR 0002 (human governance is permanent).
FORBIDDEN_AUTHORITY = re.compile(
    r"elective and optional|human oversight is elective|elective human|"
    r"optional human spot-check|human review is entirely optional|"
    r"Human Review:\*\*\s*Elective|\(Elective / Optional\)|Optional & Elective",
    re.I,
)
# `gh pr merge` used as a merge step (the SC-04 text may name it to forbid it).
GH_MERGE_STEP = re.compile(r"gh pr merge\s+(?:<|\d|--|\$)")
# Absolute warning claims replaced by the ratchet (SC-06, SC-22).
FORBIDDEN_WARNINGS = re.compile(r"zero compiler warnings|Zero Warnings Bar|-Wall -Werror\)?\"?\]", re.I)
COVERAGE_LINE = re.compile(r"(statement|branch|line)[^\n]{0,40}coverage|coverage[^\n]{0,40}(statement|branch|gate)", re.I)
PERCENT = re.compile(r"(\d+)\s*\\?%")


def _fail_under() -> int:
    text = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    match = re.search(r"^fail_under\s*=\s*(\d+)", text, re.M)
    assert match, "fail_under missing from pyproject.toml"
    return int(match.group(1))


def _lines() -> Iterator[Tuple[str, int, str]]:
    for rel in NORMATIVE_DOCS:
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for lineno, line in enumerate(text.splitlines(), start=1):
            yield rel, lineno, line


def test_normative_docs_exist() -> None:
    missing = [rel for rel in NORMATIVE_DOCS if not (REPO_ROOT / rel).is_file()]
    assert not missing


def test_no_doc_calls_human_oversight_optional() -> None:
    hits = [f"{r}:{n}: {line.strip()[:100]}" for r, n, line in _lines() if FORBIDDEN_AUTHORITY.search(line)]
    assert not hits, "human governance is permanent (Tenet 1, Tenet 18, ADR 0002):\n" + "\n".join(hits)


def test_no_doc_prescribes_agent_gh_pr_merge() -> None:
    hits = [f"{r}:{n}" for r, n, line in _lines() if GH_MERGE_STEP.search(line)]
    assert not hits, "merge authority is level-dependent (SC-04, ADR 0002): " + ", ".join(hits)


def test_no_absolute_zero_warning_claims() -> None:
    hits = [f"{r}:{n}" for r, n, line in _lines() if FORBIDDEN_WARNINGS.search(line)]
    assert not hits, "warnings are governed by the ratchet (Tenet 3, §3.2): " + ", ".join(hits)


def test_coverage_figures_are_the_enforced_floor_or_a_labelled_target() -> None:
    floor = _fail_under()
    bad = []
    for rel, lineno, line in _lines():
        if not COVERAGE_LINE.search(line):
            continue
        for match in PERCENT.finditer(line):
            value = int(match.group(1))
            if value in (floor, 100) or "target" in line.lower():
                continue
            bad.append(f"{rel}:{lineno}: {value}%")
    assert not bad, f"coverage floor is fail_under={floor}; other figures must be labelled target: {bad}"


def test_tenet_counts_agree_and_tenets_doc_is_generated() -> None:
    factory = (REPO_ROOT / "FACTORY_INSTRUCTIONS.md").read_text(encoding="utf-8")
    tenets = parse_tenets(factory)
    assert [t.number for t in tenets] == list(range(1, len(tenets) + 1))
    generated = render_tenets_doc(tenets)
    assert (REPO_ROOT / "docs" / "TENETS.md").read_text(encoding="utf-8") == generated


def test_tenet_50_autonomy_earned_per_domain_present() -> None:
    tenets = {t.number: t for t in parse_tenets((REPO_ROOT / "FACTORY_INSTRUCTIONS.md").read_text(encoding="utf-8"))}
    assert 50 in tenets and "Autonomy Earned per Domain" in tenets[50].title
    assert "governance" in tenets[1].body.lower() and "never optional" in tenets[1].body.lower()


@pytest.mark.parametrize("adr", ["0002-human-authority-and-autonomy-by-domain.md"])
def test_authority_decision_has_adr(adr: str) -> None:
    text = (REPO_ROOT / "docs" / "adr" / adr).read_text(encoding="utf-8")
    for needle in ("Tenet 1", "Tenet 18", "Tenet 50", "darkos approve", "Rejected"):
        assert needle in text


def test_parse_tenets_handles_multiline_and_first_sentence() -> None:
    text = "# T\n\n1. **Alpha:** First one. Second e.g. this.\n2. **Beta:** Only sentence\n\n## Next\n3. **Not:** x\n"
    tenets = parse_tenets(text)
    assert [(t.number, t.title) for t in tenets] == [(1, "Alpha"), (2, "Beta")]
    assert tenets[0].first_sentence == "First one."
    assert tenets[1].first_sentence == "Only sentence"
