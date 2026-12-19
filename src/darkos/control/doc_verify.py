"""``darkos docs verify``: documentation claims must match derived facts (A+ M70).

Three checks, each failing closed:

1. The generated facts block in README.md matches ``render_block(collect_facts())``.
2. Count claims in the live docs (tenets, standards, capabilities) equal the facts.
   A line may opt out with the marker ``darkos-docs: historical``; historical
   reports are not in the live set at all.
3. Every relative Markdown link in the checked docs resolves to a file.
4. ``docs/TENETS.md`` is the rendering of ``FACTORY_INSTRUCTIONS.md`` (uplift SC-29).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, List, Tuple

from .doc_facts import FACTS_DOC, DocFacts, FactsError, collect_facts, current_block, render_block
from .tenets_doc import check_tenets_doc

LIVE_DOCS: Tuple[str, ...] = (
    "README.md",
    "AGENTS.md",
    "CLAUDE.md",
    "FACTORY_INSTRUCTIONS.md",
    "docs/ARCHITECTURE.md",
    "docs/CAPABILITIES.md",
    "docs/HOW_TO_USE.md",
    "docs/PRODUCT_BROCHURE.md",
    "docs/TENETS.md",
    "planning/PROJECT.md",
    "standards/README.md",
)
LINK_GLOBS: Tuple[str, ...] = ("*.md", "docs/*.md", "standards/*.md", "planning/*.md")
HISTORICAL_MARKER = "darkos-docs: historical"

_NUM = r"(?<![\d.])(\d+)"
# (pattern, fact name, getter); a pattern may capture several numbers, matched by getters in order.
_ClaimRule = Tuple["re.Pattern[str]", str, Tuple[Callable[[DocFacts], int], ...]]
_RULES: Tuple[_ClaimRule, ...] = (
    (re.compile(_NUM + r"\s+(?:constitutional\s+|foundational\s+(?:factory\s+)?|factory\s+)?tenets\b", re.I),
     "tenets", (lambda f: f.tenets,)),
    (re.compile(_NUM + r"\s+(?:formalized\s+)?(?:operational\s+|factory\s+|engineering\s+)?standards\b", re.I),
     "standards", (lambda f: f.standards,)),
    (re.compile(r"\bStandards\s+0?1\s*[–-]\s*(\d+)"), "standards range", (lambda f: f.standards_max,)),
    (re.compile(_NUM + r"`?\s+of\s+`?(\d+)`?\s+capabilities", re.I),
     "capabilities (operational of total)",
     (lambda f: f.capabilities_operational, lambda f: f.capabilities_total)),
    (re.compile(r"Operational Today\s*\(`?(\d+)`?\s*/\s*`?(\d+)`?", re.I),
     "capabilities (operational / total)",
     (lambda f: f.capabilities_operational, lambda f: f.capabilities_total)),
    (re.compile(_NUM + r"\s+operational\s+capabilities", re.I),
     "operational capabilities", (lambda f: f.capabilities_operational,)),
    (re.compile(_NUM + r"\s+(?:DarkOS\s+)?capabilities\s+\((\d+)\s+operational", re.I),
     "capabilities (total, operational)",
     (lambda f: f.capabilities_total, lambda f: f.capabilities_operational)),
)
_LINK_RE = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.S | re.M)
_INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


@dataclass
class DocsReport:
    facts: DocFacts | None = None
    problems: List[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.facts is not None and not self.problems


def _blank_fences(text: str) -> str:
    """Replace fenced code with blank lines so line numbers stay correct."""
    return _FENCE_RE.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def check_block(root: Path, facts: DocFacts) -> List[str]:
    path = root / FACTS_DOC
    if not path.is_file():
        return [f"{FACTS_DOC}: missing"]
    block = current_block(path.read_text(encoding="utf-8"))
    if block is None:
        return [f"{FACTS_DOC}: generated facts block missing"]
    if block != render_block(facts):
        return [f"{FACTS_DOC}: facts block is stale; run `darkos docs generate`"]
    return []


def check_claims(root: Path, facts: DocFacts, docs: Iterable[str] = LIVE_DOCS) -> List[str]:
    problems: List[str] = []
    for rel in docs:
        path = root / rel
        if not path.is_file():
            problems.append(f"{rel}: live doc missing")
            continue
        text = _blank_fences(path.read_text(encoding="utf-8"))
        for lineno, line in enumerate(text.splitlines(), start=1):
            if HISTORICAL_MARKER in line:
                continue
            for pattern, label, getters in _RULES:
                for match in pattern.finditer(line):
                    for group, getter in zip(match.groups(), getters, strict=True):
                        expected = getter(facts)
                        if int(group) != expected:
                            problems.append(
                                f"{rel}:{lineno}: claims {group} {label}, actual {expected}"
                            )
    return problems


def check_links(root: Path, globs: Iterable[str] = LINK_GLOBS) -> List[str]:
    problems: List[str] = []
    seen = set()
    for pattern in globs:
        for path in sorted(root.glob(pattern)):
            if path in seen or not path.is_file():
                continue
            seen.add(path)
            text = _blank_fences(path.read_text(encoding="utf-8", errors="replace"))
            for lineno, line in enumerate(text.splitlines(), start=1):
                for match in _LINK_RE.finditer(_INLINE_CODE_RE.sub("", line)):
                    target = match.group(1).split("#", 1)[0]
                    if not target or re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", target):
                        continue  # anchor-only or URL (http:, mailto:, ...)
                    resolved = (root / target.lstrip("/")) if target.startswith("/") else path.parent / target
                    if not resolved.exists():
                        rel = path.relative_to(root)
                        problems.append(f"{rel}:{lineno}: broken link -> {match.group(1)}")
    return problems


def verify_docs(root: Path) -> DocsReport:
    report = DocsReport()
    try:
        report.facts = collect_facts(root)
    except FactsError as exc:
        report.problems.append(str(exc))
        return report
    report.problems += check_block(root, report.facts)
    report.problems += check_claims(root, report.facts)
    report.problems += check_links(root)
    report.problems += check_tenets_doc(root)
    return report
