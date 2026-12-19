"""RustProfile: Cargo-based language profile for the Dark Software Factory (B2.4)."""

from __future__ import annotations

import re
import shlex
from pathlib import Path, PurePosixPath
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

from .base import LanguageProfile, RedResult, req_token, symbol_covers_req

# ---------------------------------------------------------------------------
# Shared helpers (REQ extraction mirrors PythonProfile)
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


_CARGO_TOML = """\
[package]
name = "{name}"
version = "0.1.0"
edition = "2021"

[dependencies]

[dev-dependencies]
"""

_LIB_RS = """\
//! Auto-scaffolded library crate. Replace `todo!()` stubs with real implementations.

pub fn placeholder() {
    todo!("not yet implemented")
}
"""

_MAIN_RS = """\
//! Auto-scaffolded binary entrypoint.

fn main() {
    todo!("not yet implemented")
}
"""


class RustProfile(LanguageProfile):
    """Language profile for Cargo/Rust projects."""

    id = "rust"
    available = True
    fence_lang = "rust"
    source_exts: Tuple[str, ...] = (".rs",)
    target_path_re: "re.Pattern[str]" = re.compile(r"`(src/[A-Za-z0-9_./-]+\.rs)`")

    gitignore = (
        ".darkos/\n"
        "/target/\n"
        "**/*.rs.bk\n"
        "Cargo.lock\n"
        ".idea/\n"
        ".vscode/\n"
    )
    test_dirs: FrozenSet[str] = frozenset({"tests"})
    # Only basename patterns — do NOT use "*.rs" or every source file is treated as
    # a protected test path and workers cannot write src/main.rs / src/lib.rs.
    test_globs: Tuple[str, ...] = ("*_test.rs", "test_*.rs")
    copy_ignore_patterns: Tuple[str, ...] = ("target",)

    sandbox_image = "darkos/cvm-rust:latest"
    sandbox_env: Dict[str, str] = {  # noqa: RUF012
        "CARGO_HOME": "/usr/local/cargo",
        "RUSTUP_HOME": "/usr/local/rustup",
        "PATH": "/usr/local/cargo/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
    }
    allowed_programs: FrozenSet[str] = frozenset({"cargo", "rustc", "rustfmt", "clippy-driver"})

    lint_cmd = "cargo clippy --all-targets -- -D warnings"
    fmt_cmd = "cargo fmt --check"
    layout_rules: Dict[str, Any] = {"edition": "2021"}  # noqa: RUF012
    worker_prompt_fragment = "lang = rust"
    timeouts: Dict[str, float] = {"test": 180.0, "check": 120.0}  # noqa: RUF012

    # --- detection / scaffolding -----------------------------------------

    def detect(self, project: Any, intent_text: str) -> float:
        root = Path(project) if project else None
        if root and root.is_dir():
            if (root / "Cargo.toml").is_file():
                return 0.95
            if any(root.rglob("*.rs")):
                return 0.85
        if re.search(r"`src/[A-Za-z0-9_./-]+\.rs`", intent_text):
            return 0.8
        if re.search(r"\b(rust|cargo)\b", intent_text, re.IGNORECASE):
            return 0.4
        return 0.05

    @staticmethod
    def _package_name(root: Path, intent_text: str) -> str:
        """Prefer an explicit Cargo package / binary name from INTENT.md over the directory slug."""
        text = intent_text or ""
        for pat in (
            r'(?m)name\s*=\s*"([A-Za-z][A-Za-z0-9_-]*)"',
            r"\bbinary crate named\s+`?([A-Za-z][A-Za-z0-9_-]*)`?",
            r"\bcrate named\s+`?([A-Za-z][A-Za-z0-9_-]*)`?",
        ):
            m = re.search(pat, text, re.IGNORECASE)
            if m:
                return m.group(1).replace("-", "_")
        return re.sub(r"[^a-z0-9_]+", "_", root.name.lower()).strip("_") or "app"

    def scaffold(self, project: Any, intent_text: str) -> List[str]:
        """Write Cargo.toml + src/{lib,main}.rs when absent; return relative paths written."""
        root = Path(project)
        written: List[str] = []
        name = self._package_name(root, intent_text or "")
        cargo = root / "Cargo.toml"
        if not cargo.is_file():
            cargo.write_text(_CARGO_TOML.format(name=name), encoding="utf-8")
            written.append("Cargo.toml")
        src = root / "src"
        src.mkdir(parents=True, exist_ok=True)
        lib = src / "lib.rs"
        if not lib.is_file() and re.search(r"`src/lib\.rs`", intent_text or ""):
            lib.write_text(_LIB_RS, encoding="utf-8")
            written.append("src/lib.rs")
        main = src / "main.rs"
        # Always ensure a binary or lib entry exists so `cargo test` can compile.
        if not main.is_file() and not lib.is_file():
            if re.search(r"`src/main\.rs`|cli|binary|command.line", intent_text or "", re.I):
                main.write_text(_MAIN_RS, encoding="utf-8")
                written.append("src/main.rs")
            else:
                lib.write_text(_LIB_RS, encoding="utf-8")
                written.append("src/lib.rs")
        tests = root / "tests"
        tests.mkdir(parents=True, exist_ok=True)
        return written

    def default_source_path(self, milestone: str, phase: str) -> str:
        return f"src/{milestone}_{phase}.rs"

    # --- skeleton --------------------------------------------------------

    def skeleton_prompt(self, targets: List[str], intent: str) -> Tuple[str, str]:
        system = (
            "You write minimal compilable Rust skeletons. Return JSON "
            '{"files": [{"path": "src/lib.rs", "content": "..."}]}. Reply with JSON only.'
        )
        user = (
            "From the intent below, produce a minimal compilable skeleton for ONLY these files: "
            f"{targets}.\n"
            "Rules: exact function/struct/enum names as the intent states; every body is `todo!()`; "
            "no logic, no extra helpers; the crate must compile with `cargo check`; "
            "edition 2021; do not invent dependencies.\n\n"
            f"INTENT.md:\n{intent}"
        )
        return system, user

    def validate_source(self, rel: str, content: str) -> Optional[str]:
        if not rel.endswith(".rs"):
            return f"{rel}: not a Rust source file"
        if not content.strip():
            return f"{rel}: empty source"
        # Lightweight structural checks (full compile is the red-baseline pre-gate).
        if "fn " not in content and "struct " not in content and "enum " not in content and "mod " not in content:
            return f"{rel}: expected at least one fn/struct/enum/mod"
        return None

    def safe_skeleton_path(self, rel: str, allowed: set) -> bool:
        p = PurePosixPath(rel)
        if p.is_absolute() or ".." in p.parts or not rel.endswith(".rs"):
            return False
        return rel in allowed or rel in {"src/lib.rs", "src/main.rs", "Cargo.toml"}

    # --- test synthesis --------------------------------------------------

    def extract_criteria(self, spec: Any) -> List[str]:
        return _extract_criteria(spec)

    def extract_req_entries(self, spec: Any) -> List[Tuple[str, str]]:
        return _extract_req_entries(spec)

    def test_prompt(self) -> str:
        return (
            "You are a QA engineer writing Rust CLI integration tests under tests/.\n"
            'Return JSON: {"files": [{"path": "tests/acceptance.rs", "content": "..."}]}\n'
            "HARD RULES:\n"
            "- Real assertions (exit codes, stdout) that FAIL while src/main.rs is still todo!() "
            "and PASS once the binary is implemented — these tests are locked and must be able to go green.\n"
            "- Spawn the binary with env!(\"CARGO_BIN_EXE_<package>\") where <package> is the "
            "exact [package].name from Cargo.toml (hyphens → underscores). Pre-gate is "
            "`cargo test --no-run` (defines CARGO_BIN_EXE_*); do not use cargo check.\n"
            "- Cover the acceptance criteria; std only; no crates.io deps; edition 2021.\n"
            "- Do not invent a binary name that disagrees with Cargo.toml.\n"
            "- Name every #[test] fn req_<n>_<slug> after the requirement it covers "
            "(REQ-003 -> fn req_003_...); per-task verification selects tests by that name."
        )

    def deterministic_tests(self, spec: Any) -> Tuple[str, str]:
        return "tests/acceptance_spec.rs", self._render_deterministic_tests(spec)

    def _render_deterministic_tests(self, spec: Any) -> str:
        title = spec.get("title", "Spec") if isinstance(spec, dict) else getattr(spec, "title", "Spec")
        entries = _extract_req_entries(spec) or [("REQ-001", "Spec baseline acceptance criterion")]
        lines = [
            f"//! Auto-synthesized acceptance tests for {title!r}.",
            "",
            "// These tests intentionally fail until the implementation lands.",
            "",
        ]
        for idx, (rid, crit) in enumerate(entries, start=1):
            fn = f"{req_token(rid)}_{_slugify(crit)}"
            lines.extend([
                "#[test]",
                f"fn {fn}() {{",
                f"    // Criterion {idx}: {crit}",
                f'    panic!("Acceptance criterion {idx} not implemented: {crit}");',
                "}",
                "",
            ])
        return "\n".join(lines)

    def validate_tests(self, rel: str, content: str) -> Optional[str]:
        if not rel.endswith(".rs"):
            return f"{rel}: not a Rust test file"
        if "#[test]" not in content and "fn " not in content:
            return f"{rel}: expected at least one #[test] function"
        return None

    def req_coverage(
        self, repo: Any, rel_paths: Any, spec: Any
    ) -> Dict[str, Tuple[str, ...]]:
        entries = _extract_req_entries(spec) if spec is not None else []
        if not entries:
            return {}
        repo_root = Path(repo).resolve()
        syms: List[str] = []
        fn_re = re.compile(r"(?m)^\s*(?:async\s+)?fn\s+((?:test_|acceptance_|req_)\w+)\s*\(")
        for rel in rel_paths:
            text = (repo_root / rel).read_text(encoding="utf-8")
            fns = [f"{Path(rel).as_posix()}::{m.group(1)}" for m in fn_re.finditer(text)]
            syms.extend(fns or [Path(rel).as_posix()])
        return {
            rid: tuple(s for s in syms if symbol_covers_req(s, rid, i))
            for i, (rid, _) in enumerate(entries, start=1)
        }

    def slice_selectors(self, symbols: Sequence[str]) -> Optional[Tuple[str, ...]]:
        # cargo filters by test-fn name; a file-only symbol has no name to filter on,
        # and an unmatched filter passes vacuously, so fall back to the full suite.
        names: List[str] = []
        for sym in symbols:
            if "::" not in sym:
                return None
            names.append(sym.rsplit("::", 1)[-1])
        return tuple(dict.fromkeys(names)) or None

    # --- test execution --------------------------------------------------

    def missing_dependency_paths(self, output: str) -> Tuple[str, ...]:
        # error[E0432]: unresolved import `crate::wordfreq` / error[E0583]: file not found for module `wordfreq`
        mods = re.findall(r"unresolved import `crate::(\w+)|file not found for module `(\w+)`", output or "")
        out: List[str] = []
        for a, b in mods:
            name = a or b
            out.extend((f"src/{name}.rs", f"src/{name}/mod.rs"))
        return tuple(dict.fromkeys(out))

    def test_cmd(self, selectors: Tuple[str, ...] = ()) -> str:
        # cargo test filters by test-name substring; pass selectors as filter args.
        parts = ["cargo", "test", "--", *selectors] if selectors else ["cargo", "test"]
        return shlex.join(parts)

    def red_baseline_cmd(self, files: List[str]) -> str:
        _ = files  # integration tests live under tests/; cargo discovers them
        return "cargo test"

    def pre_baseline_check_cmd(self) -> Optional[str]:
        # --no-run compiles bins + integration tests (sets CARGO_BIN_EXE_*) without executing.
        # Prefer this over `cargo check --tests`, which does not define CARGO_BIN_EXE_*.
        return "cargo test --no-run"

    def parse_red(self, exit_code: int, stdout: str, stderr: str) -> RedResult:
        """Parse cargo test output. Compile errors and test failures both exit 101."""
        combined = f"{stdout}\n{stderr}"
        if exit_code == 0:
            return RedResult(kind="green", failed_count=0)
        # Compile / check failure: treat as invalid (skeleton must compile with todo!()).
        if re.search(r"error\[E\d+\]|could not compile|error: could not compile", combined):
            return RedResult(kind="invalid", reason=f"compile error (exit_code={exit_code})")
        if re.search(
            r"failed to (?:get|download).*dependenc|unable to update registry|"
            r"error: failed to fetch|network.*unreachable|offline mode",
            combined,
            re.IGNORECASE,
        ):
            return RedResult(
                kind="invalid",
                reason=(
                    f"crate fetch blocked (exit_code={exit_code}); "
                    "sandbox is offline — vendor crates or allow registry access"
                ),
            )
        # Count FAILED lines or "test result: FAILED. ... N failed ..."
        # Cargo emits either order: "2 failed; 0 passed" or "0 passed; 2 failed".
        m = re.search(r"test result:\s*FAILED\b.*?(\d+)\s+failed", combined)
        if m:
            failed = int(m.group(1))
            if failed >= 1:
                return RedResult(kind="red", failed_count=failed)
        # Fallback: count individual "test <name> ... FAILED" lines (not the summary line).
        failed_lines = len(re.findall(r"\.\.\.\s+FAILED\b", combined))
        if failed_lines >= 1:
            return RedResult(kind="red", failed_count=failed_lines)
        return RedResult(kind="invalid", reason=f"exit_code={exit_code}; no FAILED tests in output")

    # --- mock / offline simulation --------------------------------------

    def simulate_red_baseline(
        self, repo_root: Any, rel_paths: Any
    ) -> Optional[Tuple[int, str, str]]:
        """Synthesize a 'cargo test' FAILED result when cargo is not on PATH.

        Parses each test file for ``#[test]`` markers and emits one FAILED line per
        test function.  Called by ``verify_red_baseline`` when the executor returns
        exit_code 127 (tool not found), enabling mock-mode runs to reach a valid
        red manifest without a real Rust toolchain on the host.
        """
        root = Path(repo_root)
        fn_re = re.compile(r"#\[test\][\s\S]*?fn\s+(\w+)\s*\(", re.MULTILINE)
        total_failed = 0
        lines: List[str] = []
        for rel in rel_paths:
            try:
                content = (root / rel).read_text(encoding="utf-8")
            except OSError:
                continue
            for m in fn_re.finditer(content):
                lines.append(f"test {m.group(1)} ... FAILED")
                total_failed += 1
        if total_failed == 0:
            return None
        header = f"running {total_failed} test{'s' if total_failed != 1 else ''}"
        trailer = (
            f"\ntest result: FAILED. 0 passed; {total_failed} failed; "
            "0 ignored; 0 measured; 0 filtered out; finished in 0.00s"
        )
        stdout = "\n".join([header, ""] + lines + [trailer])
        return 1, stdout, ""

    # --- release packaging -----------------------------------------------

    def sbom(self, path: Any) -> Any:
        return {"language": "rust", "path": str(path), "manifest": "Cargo.toml"}
