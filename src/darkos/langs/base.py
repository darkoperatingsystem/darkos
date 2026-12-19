"""LanguageProfile Protocol/ABC and RedResult – language-agnostic seam interface."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple


def req_token(req_id: str) -> str:
    """``REQ-001`` -> ``req_001``: the identifier fragment test names carry for a requirement."""
    return re.sub(r"[^a-z0-9]+", "_", str(req_id).lower()).strip("_")


def symbol_covers_req(symbol: str, req_id: str, ordinal: int) -> bool:
    """True if a test symbol (``path::name`` or bare ``path``) covers ``req_id``.

    Matches ``req_<n>`` on a token boundary in the test name (``req_1`` never matches
    ``req_10_...``), plus the legacy positional ``acceptance_NN_`` names.
    """
    name = symbol.rsplit("::", 1)[-1].rsplit("/", 1)[-1].lower()
    if re.search(rf"(?:^|_)acceptance_{ordinal:02d}_", name):
        return True
    tok = req_token(req_id)
    return bool(tok) and re.search(rf"(?:^|[^a-z0-9]){re.escape(tok)}(?:_|\.|$)", name) is not None


@dataclass
class RedResult:
    """Parsed result of a red-baseline run."""

    kind: str  # "red" | "green" | "invalid"
    failed_count: int = 0
    reason: str = ""


class LanguageProfile:
    """Base class for language-specific factory behaviour.

    Concrete subclasses override every attribute/method they need.
    The default implementations raise NotImplementedError so unavailable
    placeholder profiles fail loudly when accidentally invoked.
    """

    # --- identity / detection -----------------------------------------
    id: str = ""
    available: bool = False
    fence_lang: str = ""
    source_exts: Tuple[str, ...] = ()
    target_path_re: "re.Pattern[str]" = re.compile(r"(?!x)x")  # never matches

    # --- project layout -----------------------------------------------
    gitignore: str = ""
    test_dirs: FrozenSet[str] = frozenset()
    test_globs: Tuple[str, ...] = ()
    copy_ignore_patterns: Tuple[str, ...] = ()

    # --- sandbox ------------------------------------------------------
    sandbox_image: str = ""
    sandbox_env: Dict[str, str] = {}  # noqa: RUF012  (class-level sentinel)
    allowed_programs: FrozenSet[str] = frozenset()

    # --- toolchain ----------------------------------------------------
    lint_cmd: str = ""
    fmt_cmd: str = ""
    layout_rules: Dict[str, Any] = {}  # noqa: RUF012
    worker_prompt_fragment: str = ""
    timeouts: Dict[str, float] = {}  # noqa: RUF012

    # --- detection / scaffolding -------------------------------------

    def detect(self, project: Any, intent_text: str) -> float:
        """Return confidence in [0.0, 1.0] that this profile matches the project."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def scaffold(self, project: Any, intent_text: str) -> List[str]:
        """Write project-layout boilerplate; return list of relative paths written."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def default_source_path(self, milestone: str, phase: str) -> str:
        """Fallback source path when the spec names no concrete files."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    # --- skeleton -----------------------------------------------------

    def skeleton_prompt(self, targets: List[str], intent: str) -> Tuple[str, str]:
        """Return (system_prompt, user_prompt) for the skeleton-drafting LLM call."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def validate_source(self, rel: str, content: str) -> Optional[str]:
        """Return an error message if *content* is not valid source, else None."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def safe_skeleton_path(self, rel: str, allowed: set) -> bool:
        """True if *rel* is an acceptable skeleton output path."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    # --- test synthesis -----------------------------------------------

    def extract_criteria(self, spec: Any) -> List[str]:
        """Return the list of plain-text acceptance criteria from *spec*."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def test_prompt(self) -> str:
        """System prompt for the LLM test-synthesis call."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def deterministic_tests(self, spec: Any) -> Tuple[str, str]:
        """Return (relative_path, file_content) for the offline acceptance test file."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def validate_tests(self, rel: str, content: str) -> Optional[str]:
        """Return an error message if *content* is not a valid test file, else None."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def req_coverage(
        self, repo: Any, rel_paths: Any, spec: Any
    ) -> Dict[str, Tuple[str, ...]]:
        """Map REQ-ids to test function symbols that cover them."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    # --- test execution -----------------------------------------------

    def test_cmd(self, selectors: Tuple[str, ...] = ()) -> str:
        """Return the test command string, optionally scoped to *selectors*."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def missing_dependency_paths(self, output: str) -> Tuple[str, ...]:
        """Repo-relative source paths a failing test run could not import, most likely first.

        Feeds ``DependencyDiscovered``: a worker whose slice fails on an import of a file it does not
        own reports the need instead of retrying. Default: the toolchain's errors are not parsed.
        """
        _ = output
        return ()

    def slice_selectors(self, symbols: Sequence[str]) -> Optional[Tuple[str, ...]]:
        """Map covered test symbols to ``test_cmd`` selectors.

        ``None`` means the slice cannot be scoped for this toolchain; callers then run
        the whole suite rather than risk a vacuous pass on an empty selection.
        """
        return tuple(dict.fromkeys(symbols)) or None

    def red_baseline_cmd(self, files: List[str]) -> str:
        """Return the red-baseline command string for *files* (display/storage form)."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def pre_baseline_check_cmd(self) -> Optional[str]:
        """Optional compile-check command run before the red baseline, or None."""
        return None

    def parse_red(self, exit_code: int, stdout: str, stderr: str) -> RedResult:
        """Parse a baseline run result into a RedResult."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )

    def simulate_red_baseline(
        self, repo_root: Any, rel_paths: Any
    ) -> "Optional[Tuple[int, str, str]]":
        """Fallback for when the toolchain is not installed on the host (e.g. mock/CI).

        Return ``(exit_code, stdout, stderr)`` synthesized from the test file contents,
        or ``None`` if this profile does not support simulation.  When non-None,
        ``SpecTestSynthesizer.verify_red_baseline`` uses this result instead of the
        tool-not-found error so that mock-mode runs reach a valid red manifest.
        """
        return None

    # --- release packaging --------------------------------------------

    def sbom(self, path: Any) -> Any:
        """Return a software bill-of-materials dict for the project at *path*."""
        raise NotImplementedError(
            f"{self.id!r} profile not implemented yet; see docs/LANGUAGES.md"
        )
