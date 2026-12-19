"""Stage 2 lightweight static AST/LOC and test-assertion density profiler."""

from __future__ import annotations

import ast
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Set, Tuple

MAX_SOURCE_FILES = 150
MAX_TEST_FILES = 50
MAX_FILE_BYTES = 65_536
MAX_DOCSTRINGS_CHARS = 4096

_RS_PUB_SYMBOL_RE = re.compile(
    r"\bpub\s+(?:async\s+)?(?:unsafe\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)"
)
_RS_USE_RE = re.compile(r"\buse\s+([A-Za-z_][A-Za-z0-9_]*)::")
_RS_DOC_RE = re.compile(r"^\s*//[!/]\s?(.*)$", re.MULTILINE)
_RS_INTERNAL_CRATES: Set[str] = {"crate", "self", "super"}
_RS_ASSERT_RE = re.compile(r"\bassert(?:_eq|_ne)?!|#\[\s*(?:tokio::)?test\s*\]")
_OTHER_ASSERT_RE = re.compile(r"\b(?:expect\s*\(|assert\s*[.(]|t\.(?:Error|Fatal)|require\.)")
_CAMEL_BOUNDARY_RE = re.compile(r"([a-z0-9])([A-Z])")
_TEST_EXTS = (".py", ".rs", ".ts", ".tsx", ".js", ".jsx", ".go")


@dataclass(frozen=True)
class StaticCodeProfile:
    """Static AST/regex code and test-assertion summary for Stage 2 triage."""

    python_modules: int = 0
    rust_modules: int = 0
    non_trivial_modules: int = 0
    public_symbols: List[str] = field(default_factory=list)
    imports: List[str] = field(default_factory=list)
    docstrings_text: str = ""
    test_files_count: int = 0
    effective_test_files: int = 0
    test_assertions_count: int = 0
    corpus_text: str = ""


def _read_bounded(path: Path) -> Optional[str]:
    try:
        with path.open("rb") as fh:
            return fh.read(MAX_FILE_BYTES).decode("utf-8", errors="replace")
    except (OSError, UnicodeDecodeError):
        return None


def _split_identifier(name: str) -> str:
    spaced = _CAMEL_BOUNDARY_RE.sub(r"\1 \2", name).replace("_", " ")
    return f"{name} {spaced}" if spaced != name else name


def _non_comment_loc(text: str, prefix: str) -> int:
    return sum(1 for ln in text.splitlines() if (s := ln.strip()) and not s.startswith(prefix))


def _profile_python_source(text: str) -> Tuple[bool, List[str], List[str], List[str]]:
    loc = _non_comment_loc(text, "#")
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return loc >= 10, [], [], []

    symbols: List[str] = []
    imports: List[str] = []
    docs: List[str] = [d] if (d := ast.get_docstring(tree)) else []

    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if not node.name.startswith("_"):
                symbols.append(node.name)
                if doc := ast.get_docstring(node):
                    docs.append(doc)
            if isinstance(node, ast.ClassDef):
                for child in node.body:
                    if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) and not child.name.startswith("_"):
                        symbols.append(child.name)
                        if mdoc := ast.get_docstring(child):
                            docs.append(mdoc)

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.extend(top for alias in node.names if (top := alias.name.split(".")[0]))
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            if top := node.module.split(".")[0]:
                imports.append(top)

    return bool(symbols) or loc >= 10, symbols, imports, docs


def _profile_rust_source(text: str) -> Tuple[bool, List[str], List[str], List[str]]:
    loc = _non_comment_loc(text, "//")
    symbols = _RS_PUB_SYMBOL_RE.findall(text)
    imports = [crate for crate in _RS_USE_RE.findall(text) if crate not in _RS_INTERNAL_CRATES]
    docs = [line.strip() for line in _RS_DOC_RE.findall(text) if line.strip()]
    return bool(symbols) or loc >= 10, symbols, imports, docs


def _count_python_assertions(text: str) -> int:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError):
        return 0

    count = 0
    for node in ast.walk(tree):
        if isinstance(node, ast.Assert):
            count += 1
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and (func.id == "raises" or func.id.startswith("assert_")):
                count += 1
            elif isinstance(func, ast.Attribute) and (
                func.attr == "raises"
                or func.attr.startswith("assert_")
                or (isinstance(func.value, ast.Name) and func.value.id == "self" and func.attr.startswith("assert"))
            ):
                count += 1
    return count


def _count_test_assertions(fname: str, text: str) -> int:
    if fname.endswith(".py"):
        return _count_python_assertions(text)
    if fname.endswith(".rs"):
        return len(_RS_ASSERT_RE.findall(text))
    return len(_OTHER_ASSERT_RE.findall(text))


def profile_source_tree(root: Path, skip_dirs: Set[str], test_file_re: re.Pattern[str]) -> StaticCodeProfile:
    """Walk checked-out source and test files statically without code execution."""
    py_mods = rs_mods = non_trivial_mods = 0
    test_files = effective_tests = test_assertions = source_reads = test_reads = doc_chars = 0
    symbols_set: Set[str] = set()
    imports_set: Set[str] = set()
    doc_chunks: List[str] = []

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in skip_dirs)
        in_test_dir = any(p in ("test", "tests") for p in Path(dirpath).relative_to(root).parts)

        for fname in sorted(filenames):
            fpath = Path(dirpath) / fname
            is_test = fname != "__init__.py" and (
                bool(test_file_re.search(fname)) or (in_test_dir and fname.endswith(_TEST_EXTS))
            )
            if is_test:
                test_files += 1
                if test_reads < MAX_TEST_FILES:
                    test_reads += 1
                    if (text := _read_bounded(fpath)) is not None:
                        assertions = _count_test_assertions(fname, text)
                        if assertions > 0:
                            effective_tests += 1
                            test_assertions += assertions
                continue

            if in_test_dir or not fname.endswith((".py", ".rs")) or source_reads >= MAX_SOURCE_FILES:
                continue
            source_reads += 1
            if (text := _read_bounded(fpath)) is None:
                continue

            if fname.endswith(".py"):
                py_mods += 1
                non_trivial, syms, imps, docs = _profile_python_source(text)
            else:
                rs_mods += 1
                non_trivial, syms, imps, docs = _profile_rust_source(text)

            non_trivial_mods += int(non_trivial)
            symbols_set.update(syms)
            imports_set.update(imps)
            for doc in docs:
                if doc_chars >= MAX_DOCSTRINGS_CHARS:
                    break
                if cleaned := " ".join(doc.split()):
                    snippet = cleaned[: MAX_DOCSTRINGS_CHARS - doc_chars]
                    doc_chunks.append(snippet)
                    doc_chars += len(snippet) + 1

    public_symbols = sorted(symbols_set)
    imports = sorted(imports_set)
    docstrings_text = " ".join(doc_chunks)[:MAX_DOCSTRINGS_CHARS]
    corpus_text = " ".join(
        part
        for part in (
            " ".join(_split_identifier(s) for s in public_symbols),
            " ".join(_split_identifier(i) for i in imports),
            docstrings_text,
        )
        if part
    )
    return StaticCodeProfile(
        python_modules=py_mods, rust_modules=rs_mods, non_trivial_modules=non_trivial_mods,
        public_symbols=public_symbols, imports=imports, docstrings_text=docstrings_text,
        test_files_count=test_files, effective_test_files=effective_tests,
        test_assertions_count=test_assertions, corpus_text=corpus_text,
    )
