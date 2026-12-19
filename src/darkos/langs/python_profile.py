"""PythonProfile: all current Python-specific factory behaviour in one place."""

from __future__ import annotations

import ast
import re
import shlex
from pathlib import Path, PurePosixPath
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from .base import LanguageProfile, RedResult, req_token, symbol_covers_req

_MISSING_IMPORT_RE = re.compile(
    r"(?:ModuleNotFoundError: No module named|ImportError: cannot import name '[^']+' from) '([A-Za-z_][\w.]*)'"
)

# ---------------------------------------------------------------------------
# Private helpers (extracted from control/test_synth.py)
# ---------------------------------------------------------------------------

_REQ_PREFIX_RE = re.compile(r"^(?:\[?(REQ-\d+)\]?[:\s-]+)(.+)$", re.IGNORECASE)


def _slugify(text: str, max_len: int = 40) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return (slug[:max_len].strip("_")) or "criterion"


def _extract_req_entries(spec: Any) -> List[Tuple[str, str]]:
    raw = (
        (spec.get("acceptance_criteria") or spec.get("requirements") or [])
        if isinstance(spec, dict)
        else (getattr(spec, "acceptance_criteria", None) or getattr(spec, "requirements", None) or [])
    )
    out: List[Tuple[str, str]] = []
    for idx, item in enumerate(raw, start=1):
        rid = item.get("req_id") if isinstance(item, dict) else getattr(item, "req_id", None)
        txt = str(
            item if isinstance(item, str)
            else (
                (item.get("description") or item.get("text") or item.get("id") or "")
                if isinstance(item, dict)
                else (getattr(item, "description", None) or getattr(item, "text", None) or item)
            )
        ).strip()
        if txt:
            m = None if rid else _REQ_PREFIX_RE.match(txt)
            norm_rid = str(rid).strip().upper() if rid else (m.group(1).upper() if m else f"REQ-{idx:03d}")
            out.append((norm_rid, m.group(2).strip() if m else txt))
    return out


def _extract_criteria(spec: Any) -> List[str]:
    return [text for _, text in _extract_req_entries(spec)]


# ---------------------------------------------------------------------------
# PythonProfile
# ---------------------------------------------------------------------------

class PythonProfile(LanguageProfile):
    """Language profile that captures all current Python-specific factory behaviour."""

    id = "python"
    available = True
    fence_lang = "python"
    source_exts: Tuple[str, ...] = (".py",)
    target_path_re: "re.Pattern[str]" = re.compile(r"`(src/[A-Za-z0-9_./-]+\.py)`")

    gitignore = ".darkos/\n__pycache__/\n*.pyc\n.venv/\n.pytest_cache/\nnode_modules/\n"
    test_dirs: FrozenSet[str] = frozenset({"tests", "test"})
    test_globs: Tuple[str, ...] = ("test_*.py", "*_test.py", "conftest.py")
    copy_ignore_patterns: Tuple[str, ...] = (
        "__pycache__", ".pytest_cache", "*.pyc", ".venv", "venv",
    )

    sandbox_image = "darkos/cvm:latest"
    sandbox_env: Dict[str, str] = {  # noqa: RUF012
        "PYTHONPATH": "/workspace",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    allowed_programs: FrozenSet[str] = frozenset({"pytest"})

    lint_cmd = "flake8 src"
    fmt_cmd = "black src"
    layout_rules: Dict[str, Any] = {}  # noqa: RUF012
    worker_prompt_fragment = "lang = python"
    timeouts: Dict[str, float] = {"test": 60.0}  # noqa: RUF012

    # --- detection / scaffolding -----------------------------------------

    def detect(self, project: Any, intent_text: str) -> float:
        root = Path(project) if project else None
        if root and root.is_dir():
            if any(root.rglob("*.py")):
                return 0.9
        if re.search(r"`src/[A-Za-z0-9_./-]+\.py`", intent_text):
            return 0.8
        return 0.1

    def scaffold(self, project: Any, intent_text: str) -> List[str]:
        """Write pytest.ini when the intent targets src/*.py and no pytest config exists.

        Returns list of relative paths written (caller is responsible for git commit).
        """
        root = Path(project)
        if not re.search(r"`src/[A-Za-z0-9_./-]+\.py`", intent_text):
            return []
        for name in ("pytest.ini", "tox.ini", "setup.cfg", "pyproject.toml"):
            f = root / name
            if f.is_file() and (name == "pytest.ini" or "pytest" in f.read_text(encoding="utf-8", errors="replace")):
                return []
        (root / "pytest.ini").write_text(
            "[pytest]\npythonpath = src .\ntestpaths = tests test\n", encoding="utf-8"
        )
        return ["pytest.ini"]

    def default_source_path(self, milestone: str, phase: str) -> str:
        return f"src/{milestone}_{phase}.py"

    # --- skeleton --------------------------------------------------------

    def skeleton_prompt(self, targets: List[str], intent: str) -> Tuple[str, str]:
        system = (
            "You write minimal importable Python skeletons. Return JSON "
            '{"files": [{"path": "src/pkg/mod.py", "content": "..."}]}. Reply with JSON only.'
        )
        user = (
            "From the intent below, produce a minimal importable skeleton for ONLY these files "
            f"(plus an empty __init__.py for each package directory): {targets}.\n"
            "Rules: exact function/class names and signatures with type hints as the intent states; "
            "every body is `raise NotImplementedError`; module-level constants only if the intent names them; "
            "no logic, no extra helpers, no imports beyond typing; each file must import cleanly.\n\n"
            f"INTENT.md:\n{intent}"
        )
        return system, user

    def validate_source(self, rel: str, content: str) -> Optional[str]:
        try:
            ast.parse(content, filename=rel)
            return None
        except SyntaxError as exc:
            return f"{rel}: syntax error {exc.msg}"

    def safe_skeleton_path(self, rel: str, allowed: set) -> bool:
        p = PurePosixPath(rel)
        if p.is_absolute() or ".." in p.parts or not rel.endswith(".py"):
            return False
        return rel in allowed or (
            p.name == "__init__.py"
            and str(p.parent) in {str(PurePosixPath(a).parent) for a in allowed}
        )

    # --- test synthesis --------------------------------------------------

    def extract_criteria(self, spec: Any) -> List[str]:
        """Return the list of plain-text acceptance criteria from *spec*."""
        return _extract_criteria(spec)

    def extract_req_entries(self, spec: Any) -> List[Tuple[str, str]]:
        """Return ``(REQ-id, text)`` pairs in the order coverage is computed."""
        return _extract_req_entries(spec)

    def test_prompt(self) -> str:
        return (
            "You are a QA engineer writing pytest acceptance tests under test/. "
            "Name every test test_req_<n>_<slug> after the requirement it covers "
            "(REQ-003 -> test_req_003_...); per-task verification selects tests by that name. "
            'Return JSON: {"files": [{"path": "test/test_acceptance.py", "content": "..."}]}'
        )

    def deterministic_tests(self, spec: Any) -> Tuple[str, str]:
        return "test/test_acceptance_spec.py", self._render_deterministic_tests(spec)

    def _render_deterministic_tests(self, spec: Any) -> str:
        title = spec.get("title", "Spec") if isinstance(spec, dict) else getattr(spec, "title", "Spec")
        entries = _extract_req_entries(spec) or [("REQ-001", "Spec baseline acceptance criterion")]
        lines = [f'"""Auto-synthesized acceptance tests for {title!r}."""', "", "import pytest", ""]
        for idx, (rid, crit) in enumerate(entries, start=1):
            fn_name = f"test_{req_token(rid)}_{_slugify(crit)}"
            lines.extend([
                f"def {fn_name}() -> None:",
                f"    # Criterion {idx}: {crit}",
                f"    pytest.fail({f'Acceptance criterion {idx} not implemented: {crit}'!r})",
                "",
            ])
        return "\n".join(lines)

    def validate_tests(self, rel: str, content: str) -> Optional[str]:
        try:
            ast.parse(content, filename=rel)
            return None
        except SyntaxError as exc:
            return f"{rel}: syntax error {exc.msg}"

    def req_coverage(
        self, repo: Any, rel_paths: Any, spec: Any
    ) -> Dict[str, Tuple[str, ...]]:
        entries = _extract_req_entries(spec) if spec is not None else []
        if not entries:
            return {}
        repo_root = Path(repo).resolve()
        syms: List[str] = []
        for rel in rel_paths:
            tree = ast.parse((repo_root / rel).read_text(encoding="utf-8"), filename=str(rel))
            fns = [
                f"{rel.as_posix()}::{n.name}"
                for n in tree.body
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name.startswith("test_")
            ]
            syms.extend(fns or [rel.as_posix()])
        return {
            rid: tuple(s for s in syms if symbol_covers_req(s, rid, i))
            for i, (rid, _) in enumerate(entries, start=1)
        }

    # --- test execution --------------------------------------------------

    def missing_dependency_paths(self, output: str) -> Tuple[str, ...]:
        out: List[str] = []
        for mod in _MISSING_IMPORT_RE.findall(output or ""):
            base = mod.replace(".", "/")
            out.extend((f"{base}.py", f"{base}/__init__.py"))
        return tuple(dict.fromkeys(out))

    def test_cmd(self, selectors: Tuple[str, ...] = ()) -> str:
        parts = ["pytest", "-q", "--tb=short", *selectors]
        return shlex.join(parts)

    def red_baseline_cmd(self, files: List[str]) -> str:
        return shlex.join(["pytest", "-q", "--tb=short", *files])

    def parse_red(self, exit_code: int, stdout: str, stderr: str) -> RedResult:
        combined = f"{stdout}\n{stderr}"
        if exit_code == 0:
            return RedResult(kind="green", failed_count=0)
        if exit_code != 1 or re.search(r"\b\d+\s+error", combined) or "ERROR collecting" in combined:
            return RedResult(kind="invalid", reason=f"exit_code={exit_code}; unexpected output")
        m = re.search(r"(\d+)\s+failed", combined)
        failed_count = int(m.group(1)) if m else 0
        if failed_count < 1:
            return RedResult(kind="invalid", reason="no failed tests found in output")
        return RedResult(kind="red", failed_count=failed_count)

    # --- release packaging -----------------------------------------------

    def sbom(self, path: Any) -> Any:
        return {"language": "python", "path": str(path)}
