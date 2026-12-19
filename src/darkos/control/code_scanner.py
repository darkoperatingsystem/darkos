"""Security scanner for synthesized patches (G5).

Default scanner is a small in-tree AST + secret-pattern scanner (no new deps).
``DARKOS_SCANNER=bandit`` selects bandit; if it is unavailable, strict mode
(``DARKOS_STRICT=1`` or ``strict=True``) fails closed, otherwise falls back.
"""

from __future__ import annotations

import ast
import json
import os
import re
import subprocess
import sys
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

BUILTIN_NAME = "darkos-ast"
BUILTIN_VERSION = "1.0"

_SECRET_NAME = re.compile(r"(pass(word|wd)?|secret|token|api[_-]?key|private[_-]?key|credential)", re.I)
_PLACEHOLDER = re.compile(r"(example|changeme|placeholder|dummy|xxx|<.*>|\$\{|test|fake|your[_-])", re.I)
_SECRET_PATTERNS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    re.compile(r"\bsk-[A-Za-z0-9_-]{16,}"),
    re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}"),
]
_SHELL_CALLS = {"os.system", "os.popen", "commands.getoutput"}
_UNSAFE_CALLS = {"eval", "exec", "pickle.loads", "pickle.load", "marshal.loads"}


@dataclass
class ScanResult:
    ok: bool
    scanner: str
    version: str
    findings: List[str] = field(default_factory=list)
    error: Optional[str] = None


def is_strict(strict: Optional[bool] = None) -> bool:
    if strict is not None:
        return strict
    return os.environ.get("DARKOS_STRICT", "").lower() in ("1", "true", "yes")


def bandit_version() -> Optional[str]:
    try:
        from importlib.metadata import version

        return version("bandit")
    except ImportError:
        return None


def _selected() -> str:
    return os.environ.get("DARKOS_SCANNER", BUILTIN_NAME).lower()


def scanner_info() -> Dict[str, str]:
    if _selected() == "bandit":
        v = bandit_version()
        if v:
            return {"name": "bandit", "version": v}
    return {"name": BUILTIN_NAME, "version": BUILTIN_VERSION}


def _dotted(node: ast.AST) -> str:
    parts: List[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _scan_python(path: str, text: str) -> List[str]:
    out: List[str] = []
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return out  # syntax errors are caught by the test run, not a security finding
    for n in ast.walk(tree):
        if isinstance(n, ast.Call):
            name = _dotted(n.func)
            if name in _UNSAFE_CALLS:
                out.append(f"{path}:{n.lineno}: unsafe call {name}()")
            if name in _SHELL_CALLS or any(
                kw.arg == "shell" and not (isinstance(kw.value, ast.Constant) and kw.value.value is False)
                for kw in n.keywords
            ):
                out.append(f"{path}:{n.lineno}: shell execution ({name or 'call'}, shell=True)")
        elif isinstance(n, (ast.Assign, ast.AnnAssign)):
            value = n.value
            if not (isinstance(value, ast.Constant) and isinstance(value.value, str)):
                continue
            targets = n.targets if isinstance(n, ast.Assign) else [n.target]
            for t in targets:
                tname = t.id if isinstance(t, ast.Name) else t.attr if isinstance(t, ast.Attribute) else ""
                s = value.value
                if tname and _SECRET_NAME.search(tname) and len(s) >= 8 and not _PLACEHOLDER.search(s):
                    out.append(f"{path}:{n.lineno}: hardcoded secret assigned to '{tname}'")
    return out


def _scan_secrets(path: str, text: str) -> List[str]:
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if any(p.search(line) for p in _SECRET_PATTERNS):
            out.append(f"{path}:{i}: secret-like credential pattern")
    return out


def _scan_builtin(files: Sequence[Tuple[str, str]]) -> List[str]:
    findings: List[str] = []
    for path, text in files:
        if path.endswith(".py"):
            findings += _scan_python(path, text)
        findings += _scan_secrets(path, text)
    return list(dict.fromkeys(findings))


def _scan_bandit(files: Sequence[Tuple[str, str]]) -> List[str]:
    findings: List[str] = []
    with tempfile.TemporaryDirectory() as d:
        for i, (path, text) in enumerate(files):
            if not path.endswith(".py"):
                continue
            f = Path(d) / f"{i}_{Path(path).name}"
            f.write_text(text, encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "bandit", "-q", "-f", "json", str(f)],
                capture_output=True, text=True, timeout=120,
            )
            for r in json.loads(proc.stdout or "{}").get("results", []):
                if r.get("issue_severity") in ("MEDIUM", "HIGH"):
                    findings.append(f"{path}:{r.get('line_number')}: {r.get('test_id')} {r.get('issue_text')}")
    return findings + [x for x in _scan_secrets_all(files)]


def _scan_secrets_all(files: Sequence[Tuple[str, str]]) -> List[str]:
    return [f for p, t in files for f in _scan_secrets(p, t)]


def scan_patches(files: Sequence[Tuple[str, str]], strict: Optional[bool] = None) -> ScanResult:
    """Scan (relative_path, content) pairs. Fails closed in strict mode if the scanner is missing."""
    strict = is_strict(strict)
    if _selected() == "bandit" and not bandit_version():
        if strict:
            return ScanResult(False, "bandit", "missing", error="required security scanner 'bandit' is not installed (strict mode)")
    info = scanner_info()
    try:
        findings = _scan_bandit(files) if info["name"] == "bandit" else _scan_builtin(files)
    except Exception as err:  # scanner crash must not pass silently
        return ScanResult(False, info["name"], info["version"], error=f"scanner failed: {err}")
    return ScanResult(not findings, info["name"], info["version"], findings)
