"""DarkOS Control Layer: Phase 1 Spec Ingestion, Ambiguity Gate & SMT Bridge."""

from dataclasses import dataclass, field
from pathlib import Path
import re
from typing import Any, List, Optional

from .intent import IntentIngestor
from .intent_compiler import IntentTranspiler

_UNRESOLVED_RE = re.compile(r"\b(?:TBD|TODO|FIXME)\b|\?\?\?", re.IGNORECASE)
_PATH_RE = re.compile(r"`?([A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)+\.(?:py|rs|ts|tsx|js|md|sh|toml|yaml|yml|json))`?")
_PREDICATE_RE = re.compile(
    r"(?:\d+|==|!=|<=|>=|<|>|\b(?:pass|passes|fail|fails|return|returns|create|creates|"
    r"reject|rejects|verify|verifies|raise|raises|block|blocks|emit|emits|exit|must|halt|halts)\b)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class AmbiguityFinding:
    """Single ambiguity or invariant finding detected during spec gating."""

    section: str   # "problem_statement" | "acceptance_criteria" | "constraints"
    reason: str
    severity: str  # "blocker" | "warning"


@dataclass
class SpecDocument:
    """Validated specification artifact produced by Phase 1 SpecGate."""

    milestone: str
    phase: str
    domain: str
    intent_name: str
    problem_statement: str
    acceptance_criteria: List[str]
    target_paths: List[str]
    non_goals: List[str] = field(default_factory=list)
    darkir_manifest: Optional[str] = None
    smt_verified: bool = False
    ambiguity_score: float = 0.0
    findings: List[AmbiguityFinding] = field(default_factory=list)


def _read_intent_text(repo_path: Path) -> str:
    """Load INTENT.md from planning/ or .planning/ if present."""
    for folder in ("planning", ".planning"):
        candidate = repo_path / folder / "INTENT.md"
        if candidate.is_file():
            return candidate.read_text(encoding="utf-8", errors="replace")
    return ""


def _extract_non_goals(intent_text: str) -> List[str]:
    """Extract bulleted non-goals / out-of-scope items from INTENT.md."""
    match = re.search(
        r"##\s*(?:\d+\.\s*)?(?:Non-Goals|Out of Scope)[^\n]*\n(.*?)(?=\n##|\Z)",
        intent_text,
        re.DOTALL | re.IGNORECASE,
    )
    if not match:
        return []
    bullets = re.findall(r"^\s*-\s*(?:\[[ xX]?\]\s*)?(.+)$", match.group(1), re.MULTILINE)
    return [b.strip() for b in bullets if b.strip()]


def _extract_target_paths(intent_text: str, problem: str, criteria: List[str]) -> List[str]:
    """Extract unique relative file paths referenced across spec sections."""
    combined = "\n".join([intent_text, problem, *criteria])
    seen: List[str] = []
    for match in _PATH_RE.findall(combined):
        if match not in seen:
            seen.append(match)
    return seen


def _has_measurable_predicate(criterion: str) -> bool:
    """Return True if an acceptance criterion contains a measurable predicate."""
    stripped = criterion.strip()
    if len(stripped.split()) < 3:
        return False
    return bool(_PREDICATE_RE.search(stripped) or _PATH_RE.search(stripped))


class SpecGate:
    """Phase 1 gate: ingests INTENT.md, scores ambiguity, and verifies DarkIR invariants."""

    def __init__(
        self,
        ambiguity_threshold: float = 0.25,
        allow_mock_smt: bool = False,
        transpiler: Optional[IntentTranspiler] = None,
    ) -> None:
        self.ambiguity_threshold = ambiguity_threshold
        self.allow_mock_smt = allow_mock_smt
        self.transpiler = transpiler or IntentTranspiler()

    def ingest_and_score(
        self,
        repo_path: Path,
        instruction: str = "",
        llm_client: Any = None,
    ) -> SpecDocument:
        """Ingest repo intent, compute deterministic ambiguity score, and return SpecDocument."""
        resolved = Path(repo_path).resolve()
        ctx = IntentIngestor.extract_active_intent(resolved)
        intent_text = _read_intent_text(resolved)

        problem = instruction.strip() or ctx.problem_statement.strip()
        criteria = [c.strip() for c in ctx.acceptance_criteria if c.strip()]
        target_paths = _extract_target_paths(intent_text, problem, criteria)
        non_goals = _extract_non_goals(intent_text)

        findings: List[AmbiguityFinding] = []
        score = 0.0

        if not problem:
            findings.append(AmbiguityFinding("problem_statement", "Problem statement is empty.", "blocker"))
            score += 0.35

        if not criteria:
            findings.append(AmbiguityFinding("acceptance_criteria", "No acceptance criteria defined.", "blocker"))
            score += 0.35
        elif not all(_has_measurable_predicate(c) for c in criteria):
            findings.append(
                AmbiguityFinding("acceptance_criteria", "Criterion lacks a measurable predicate.", "blocker")
            )
            score += 0.35

        if _UNRESOLVED_RE.search("\n".join([problem, *criteria])):
            findings.append(
                AmbiguityFinding("problem_statement", "Unresolved TBD/TODO/??? marker present.", "blocker")
            )
            score += 0.35

        if not target_paths:
            findings.append(AmbiguityFinding("constraints", "No explicit target_paths referenced.", "warning"))
            score += 0.15

        if not non_goals:
            findings.append(AmbiguityFinding("constraints", "No non_goals or out-of-scope bounds defined.", "warning"))
            score += 0.15

        if llm_client is not None:
            extra = self._run_llm_critique(llm_client, problem, criteria)
            for item in extra:
                findings.append(item)
                score += 0.35 if item.severity == "blocker" else 0.15

        seed_text = problem or " ".join(criteria) or ctx.milestone
        return SpecDocument(
            milestone=ctx.milestone,
            phase=ctx.active_phase,
            domain=self.transpiler.infer_domain(seed_text),
            intent_name=self.transpiler.derive_intent_name(seed_text),
            problem_statement=problem,
            acceptance_criteria=criteria,
            target_paths=target_paths,
            non_goals=non_goals,
            ambiguity_score=min(1.0, round(score, 4)),
            findings=findings,
        )

    def _run_llm_critique(
        self,
        llm_client: Any,
        problem: str,
        criteria: List[str],
    ) -> List[AmbiguityFinding]:
        """Invoke optional llm_client for extra ambiguity critique without failing on mock shapes."""
        try:
            if callable(llm_client):
                response = llm_client(problem=problem, acceptance_criteria=criteria)
            elif hasattr(llm_client, "critique"):
                response = llm_client.critique(problem, criteria)
            else:
                return []
            if isinstance(response, list):
                return [f for f in response if isinstance(f, AmbiguityFinding)]
        except Exception:
            return []
        return []

    def verify_invariants(self, spec: SpecDocument) -> SpecDocument:
        """Verify DarkIR invariants via IntentTranspiler, failing closed unless allow_mock_smt=True."""
        if spec.ambiguity_score > self.ambiguity_threshold:
            spec.smt_verified = False
            return spec

        requirement = spec.problem_statement or "; ".join(spec.acceptance_criteria)
        is_valid, darkir_code, report = self.transpiler.compile_and_verify(
            requirement=requirement,
            domain=spec.domain,
            spec=spec,
        )
        spec.darkir_manifest = darkir_code

        if is_valid:
            spec.smt_verified = True
            return spec

        if self.allow_mock_smt and not self.transpiler.bridge.is_available():
            spec.smt_verified = True
            return spec

        spec.smt_verified = False
        reason = str(report.get("error") or report.get("stderr") or "SMT invariant verification failed.")
        spec.findings.append(AmbiguityFinding("constraints", reason, "blocker"))
        return spec
