"""DarkOS Control Layer: Targeted Source Context Collector & Prompt Builder."""

from pathlib import Path
import re
from typing import Any, Dict, Iterable, List, Optional, Pattern, Sequence, Set, Tuple, Union

from .llm import strip_secrets

_SECRET_TOKENS = ("secret", "token", "password", "cred", ".env")
_SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx")
_SKIP_DIRS = frozenset({"__pycache__", "venv", ".venv", "build", "dist", "egg-info"})
_TRUNC_MARKER = "\n\n# ... [truncated to fit token budget]"

_INSTR_PATTERNS: Tuple[Pattern[str], ...] = (
    re.compile(r"(?<![A-Za-z0-9_./\\-])(/?(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py)(?![A-Za-z0-9_])"),
)
_TRACEBACK_PATTERNS: Tuple[Pattern[str], ...] = (
    re.compile(r'File "([^"]+)", line \d+'),
    re.compile(r"(?<![\w/.\\-])(/?(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py):\d+"),
    re.compile(r"(?:FAILED|ERROR)\s+(/?(?:[A-Za-z0-9_.-]+/)*[A-Za-z0-9_.-]+\.py)::"),
)


def _resolve_contained(
    root: Path, candidate: Union[Path, str], *, require_py: bool = True, skip_secrets: bool = True
) -> Optional[Path]:
    raw = str(candidate).strip().strip("`'\"")
    if not raw:
        return None
    p = Path(raw)
    p = p if p.is_absolute() else (root / p)
    try:
        resolved = p.resolve()
        rel_resolved = resolved.relative_to(root)
        if not resolved.is_file() or (require_py and resolved.suffix != ".py"):
            return None
    except (OSError, ValueError):
        return None
    try:
        raw_rel = p.relative_to(root).parts
    except ValueError:
        raw_rel = (p.name,)
    parts = tuple(part.lower() for part in (*rel_resolved.parts, *raw_rel))
    names = (p.name.lower(), resolved.name.lower())
    if ".git" in parts or any(n.endswith(_SENSITIVE_SUFFIXES) or n == ".env" or n.startswith(".env.") for n in names):
        return None
    if skip_secrets and any(tok in part for part in parts for tok in _SECRET_TOKENS):
        return None
    return resolved


def _read_scrubbed(path: Path) -> Optional[str]:
    try:
        return str(strip_secrets(path.read_text(encoding="utf-8", errors="replace")))
    except (OSError, UnicodeError, ValueError):
        return None


def _has_skipped_part(root: Path, path: Path) -> bool:
    try:
        parts = path.relative_to(root).parts
    except ValueError:
        return True
    return any(p.startswith(".") or p in _SKIP_DIRS or p.endswith(".egg-info") for p in parts)


def _clip_lines(text: str, avail: int) -> str:
    if avail <= 0:
        return ""
    lines = text[:avail].splitlines()
    return "\n".join(lines[:-1]) if len(lines) > 1 else text[:avail]


def _extract_matching_paths(target_dir: Union[Path, str], text: str, patterns: Iterable[Pattern[str]]) -> List[Path]:
    if not text:
        return []
    root, found, seen = Path(target_dir).resolve(), [], set()
    for pat in patterns:
        for match in pat.findall(text):
            resolved = _resolve_contained(root, match)
            if resolved is not None and resolved not in seen and not _has_skipped_part(root, resolved):
                seen.add(resolved)
                found.append(resolved)
    return found


def extract_instruction_paths(target_dir: Union[Path, str], instruction: str) -> List[Path]:
    """Extract existing, workspace-contained .py paths referenced in an instruction string."""
    return _extract_matching_paths(target_dir, instruction, _INSTR_PATTERNS)


def extract_traceback_paths(target_dir: Union[Path, str], traceback_text: str) -> List[Path]:
    """Extract existing, workspace-contained .py paths from Python and pytest tracebacks."""
    return _extract_matching_paths(target_dir, traceback_text, _TRACEBACK_PATTERNS)


def collect_source_context(
    target_dir: Union[Path, str],
    max_files: int = 15,
    traceback_text: str = "",
    token_budget_chars: int = 32000,
    instruction: str = "",
) -> Dict[str, str]:
    """Collect prioritized, secret-scrubbed workspace .py files within file and char budgets."""
    root, candidates, seen = Path(target_dir).resolve(), [], set()
    for p in (*extract_instruction_paths(root, instruction), *extract_traceback_paths(root, traceback_text)):
        if p not in seen:
            seen.add(p)
            candidates.append(p)
    for sdir in (root / "src", root / "test", root / "tests", root):
        if not sdir.is_dir():
            continue
        for pyfile in sorted(sdir.glob("*.py") if sdir == root else sdir.rglob("*.py")):
            if not _has_skipped_part(root, pyfile) and (r := _resolve_contained(root, pyfile)) is not None:
                if r not in seen and not _has_skipped_part(root, r):
                    seen.add(r)
                    candidates.append(r)

    context, used = {}, 0
    for pyfile in candidates:
        if len(context) >= max_files or used >= token_budget_chars:
            break
        try:
            rel = pyfile.relative_to(root).as_posix()
        except ValueError:
            continue
        if rel in context or (code := _read_scrubbed(pyfile)) is None:
            continue
        if used + len(code) > token_budget_chars:
            if (allowance := max(0, token_budget_chars - used)) > 200:
                context[rel] = _clip_lines(code, allowance - len(_TRUNC_MARKER)) + _TRUNC_MARKER
            break
        context[rel] = code
        used += len(code)
    return context


def _pack_blocks(blocks: List[Tuple[str, str, str]], max_chars: int) -> str:
    if max_chars <= 0 or not blocks:
        return ""
    out, rem = [], max_chars
    for idx, (hdr, body, ftr) in enumerate(blocks):
        if rem <= 0:
            break
        full_len = len(hdr) + len(body) + len(ftr)
        total_left = sum(len(h) + len(b) + len(f) for h, b, f in blocks[idx:])
        budget = rem if total_left <= rem else min(full_len, rem // (len(blocks) - idx))
        if full_len <= budget:
            chunk = f"{hdr}{body}{ftr}"
        else:
            avail = budget - len(hdr) - len(ftr) - len("\n# ... [truncated]")
            if avail <= 0:
                continue
            chunk = f"{hdr}{_clip_lines(body, avail)}\n# ... [truncated]{ftr}"
        out.append(chunk)
        rem -= len(chunk)
    return "".join(out)[:max_chars]


def _collect_blocks(
    root: Path, paths: Sequence[str], header_tpl: str, seen: Set[Path], skip: Optional[Set[Path]] = None,
    profile: Any = None,
) -> List[Tuple[str, str, str]]:
    if profile is None:
        from ..langs.registry import get_default_profile as _gdp
        profile = _gdp()
    blocks: List[Tuple[str, str, str]] = []
    for rel in paths:
        resolved = _resolve_contained(root, rel, require_py=False)
        if resolved is None or resolved in seen or (skip and resolved in skip) or (code := _read_scrubbed(resolved)) is None:
            continue
        seen.add(resolved)
        lang = profile.fence_lang if resolved.suffix in profile.source_exts else ""
        blocks.append((header_tpl.format(rel=resolved.relative_to(root).as_posix(), lang=lang), code, "\n```\n"))
    return blocks


def build_worker_prompt(
    wt_path: Union[Path, str], task: Any, spec: Any, lock: Any = None, max_chars: int = 24000,
    profile: Any = None,
) -> str:
    """Build a Mode-A worker prompt with task metadata and bounded file contents."""
    root = Path(wt_path).resolve()
    tid = getattr(task, "task_id", "unknown")
    owned = sorted(str(p) for p in (getattr(task, "owned_files", None) or ()))
    read_only = sorted(str(p) for p in (getattr(task, "read_only_files", None) or ()))
    locked = sorted(str(p) for p in (getattr(lock, "hashes", None) or {}).keys()) if lock is not None else []
    sget = lambda k, d: d if spec is None else (spec.get(k, d) if isinstance(spec, dict) else getattr(spec, k, d))
    criteria = [
        str(strip_secrets(c if isinstance(c, str) else (c.get("description") or c.get("text") or c.get("id") or "") if isinstance(c, dict) else (getattr(c, "description", None) or getattr(c, "text", None) or str(c)))).strip()
        for c in (sget("acceptance_criteria", []) or [])
    ]
    hdr_lines = [f"Task {tid}: {strip_secrets(str(getattr(task, 'title', tid)))}", f"Owned files: {owned}", f"Spec: {strip_secrets(str(sget('problem_statement', '') or ''))}"]
    if any(criteria):
        hdr_lines.extend(["Acceptance criteria:", *(f"- {c}" for c in criteria if c)])
    constraints = [str(strip_secrets(str(c))).replace("\n", " ") for c in (getattr(task, "constraints", None) or ())]
    if constraints:
        hdr_lines.extend([
            "Operator constraints (binding for this task; they may narrow the work but may NOT widen scope, "
            "touch files outside Owned files, or change locked tests):",
            *(f"- {c}" for c in constraints),
        ])
    header = "\n".join(hdr_lines) + "\n"
    if len(header) >= max_chars:
        return header[: max(0, max_chars)]
    locked_set = {r for p in locked if (r := _resolve_contained(root, p, require_py=False)) is not None}
    seen: Set[Path] = set()
    blocks = (
        _collect_blocks(root, owned, "\n--- OWNED FILE: `{rel}` ---\n```{lang}\n", seen, skip=locked_set, profile=profile)
        + _collect_blocks(root, read_only, "\n--- READ-ONLY FILE: `{rel}` ---\n```{lang}\n", seen, skip=locked_set, profile=profile)
        + _collect_blocks(root, locked, "\n--- LOCKED TEST - DO NOT MODIFY: `{rel}` ---\n```{lang}\n", seen, profile=profile)
    )
    return (header + _pack_blocks(blocks, max_chars - len(header)))[:max_chars]


def collect_target_snippets(repo_root: Union[Path, str], target_paths: Sequence[str], max_chars: int = 12000) -> str:
    """Collect bounded, secret-scrubbed snippets of existing workspace files for SpecTestSynthesizer."""
    if not target_paths or max_chars <= 0:
        return ""
    return _pack_blocks(_collect_blocks(Path(repo_root).resolve(), target_paths, "File: `{rel}`\n```{lang}\n", set()), max_chars)
