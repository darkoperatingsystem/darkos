"""Dual-Gate AST and adversarial verification engine (Standard 50 / Standard 05)."""

from __future__ import annotations

import ast
import os
from pathlib import Path
import subprocess
import sys
from typing import Dict, List, Optional

from .verifier_models import GateResult, GateStatus, VerificationGateReport


class RepairVerifier:
    """Evaluates candidate workspaces against structural, security, and behavioral gates."""

    def __init__(self, target_path: Path | str, strict: bool = False) -> None:
        self.target_path = Path(target_path).resolve()
        self.strict = strict

    def verify(self, run_tests: bool = False) -> VerificationGateReport:
        """Executes all verification gates and returns a consolidated verdict."""
        gates: Dict[str, GateResult] = {}

        # Gate 1: AST Syntax Integrity (Inv-Repair-AST-63)
        gates["ast_syntax"] = self._verify_ast_gate()

        # Gate 2: Security & Pattern Hygiene (Standard 05)
        gates["security_hygiene"] = self._verify_security_gate()

        # Gate 3: Type & Structural Consistency
        gates["type_consistency"] = self._verify_type_gate()

        # Gate 4: Optional Test Suite Verification
        gates["test_suite"] = self._verify_test_suite_gate(run_tests=run_tests)

        # Calculate final verdict
        verdict = "PASS"
        for res in gates.values():
            if res.status == GateStatus.FAILED:
                verdict = "FAIL"
                break
            if self.strict and res.status == GateStatus.WARNING:
                verdict = "FAIL"
                break

        return VerificationGateReport(
            target_path=str(self.target_path),
            verdict=verdict,
            gates=gates,
            strict=self.strict,
        )

    def _get_python_files(self) -> List[Path]:
        """Collects relevant Python files ignoring environment and cache directories."""
        if self.target_path.is_file() and self.target_path.suffix == ".py":
            return [self.target_path]

        files: List[Path] = []
        ignore = {".git", ".venv", "venv", "__pycache__", "build", "dist", ".pytest_cache"}
        for root, dirs, f_names in os.walk(self.target_path):
            dirs[:] = [d for d in dirs if d not in ignore and not d.startswith(".")]
            for f in sorted(f_names):
                if f.endswith(".py"):
                    files.append(Path(root) / f)
        return files

    def _verify_ast_gate(self) -> GateResult:
        """Gate 1: Verifies all Python files compile cleanly into AST."""
        py_files = self._get_python_files()
        syntax_errors: List[str] = []

        for pf in py_files:
            try:
                content = pf.read_text(encoding="utf-8", errors="replace")
                ast.parse(content, filename=str(pf))
            except SyntaxError as e:
                rel = str(pf.relative_to(self.target_path)) if self.target_path.is_dir() else pf.name
                syntax_errors.append(f"{rel}:{e.lineno}:{e.offset} - {e.msg}")

        if syntax_errors:
            return GateResult(
                gate_name="ast_syntax",
                status=GateStatus.FAILED,
                message=f"Detected {len(syntax_errors)} syntax compilation failure(s)",
                issues=syntax_errors,
            )

        return GateResult(
            gate_name="ast_syntax",
            status=GateStatus.PASSED,
            message=f"Cleanly parsed {len(py_files)} Python source file(s)",
        )

    def _verify_security_gate(self) -> GateResult:
        """Gate 2: Scans for prohibited dynamic execution functions (Standard 05)."""
        py_files = self._get_python_files()
        violations: List[str] = []

        for pf in py_files:
            rel = str(pf.relative_to(self.target_path)) if self.target_path.is_dir() else pf.name
            try:
                content = pf.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(content, filename=str(pf))
            except Exception:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.Call):
                    # Check eval / exec
                    if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
                        violations.append(f"{rel}:{node.lineno} - Prohibited call '{node.func.id}()'")
                    # Check shell=True in subprocess calls
                    if isinstance(node.func, ast.Attribute) and node.func.attr in ("Popen", "run", "call", "check_call", "check_output"):
                        for kw in node.keywords:
                            if kw.arg == "shell" and isinstance(kw.value, ast.Constant) and kw.value.value is True:
                                violations.append(f"{rel}:{node.lineno} - Insecure subprocess call with shell=True")

        if violations:
            return GateResult(
                gate_name="security_hygiene",
                status=GateStatus.FAILED,
                message=f"Detected {len(violations)} security hygiene violation(s)",
                issues=violations,
            )

        return GateResult(
            gate_name="security_hygiene",
            status=GateStatus.PASSED,
            message="No prohibited dynamic execution or shell injection patterns found",
        )

    def _verify_type_gate(self) -> GateResult:
        """Gate 3: Checks function type annotation hygiene."""
        py_files = self._get_python_files()
        unannotated: List[str] = []

        for pf in py_files:
            rel = str(pf.relative_to(self.target_path)) if self.target_path.is_dir() else pf.name
            try:
                content = pf.read_text(encoding="utf-8", errors="replace")
                tree = ast.parse(content, filename=str(pf))
            except Exception:
                continue

            for node in ast.walk(tree):
                if isinstance(node, ast.FunctionDef) and not node.name.startswith("_"):
                    if node.returns is None:
                        unannotated.append(f"{rel}:{node.lineno} - Function '{node.name}' missing return type")

        if unannotated:
            status = GateStatus.FAILED if self.strict else GateStatus.WARNING
            return GateResult(
                gate_name="type_consistency",
                status=status,
                message=f"Detected {len(unannotated)} unannotated public function(s)",
                issues=unannotated,
            )

        return GateResult(
            gate_name="type_consistency",
            status=GateStatus.PASSED,
            message="Public function type annotations verified",
        )

    def _verify_test_suite_gate(self, run_tests: bool = False) -> GateResult:
        """Gate 4: Optionally executes pytest test runner."""
        if not run_tests:
            return GateResult(
                gate_name="test_suite",
                status=GateStatus.SKIPPED,
                message="Test execution skipped (pass --run-tests to execute)",
            )

        test_dir = self.target_path if self.target_path.is_dir() else self.target_path.parent
        has_tests = any(test_dir.rglob("test_*.py")) or any(test_dir.rglob("*_test.py"))
        if not has_tests:
            return GateResult(
                gate_name="test_suite",
                status=GateStatus.SKIPPED,
                message="No test files found in workspace",
            )

        try:
            res = subprocess.run(
                [sys.executable, "-m", "pytest", "-q"],
                cwd=test_dir,
                capture_output=True,
                text=True,
                timeout=30,
            )
            if res.returncode == 0:
                return GateResult(
                    gate_name="test_suite",
                    status=GateStatus.PASSED,
                    message="All workspace tests passed cleanly",
                )
            return GateResult(
                gate_name="test_suite",
                status=GateStatus.FAILED,
                message=f"Test suite execution failed (exit code {res.returncode})",
                issues=[res.stderr.strip() or res.stdout.strip()],
            )
        except Exception as e:
            return GateResult(
                gate_name="test_suite",
                status=GateStatus.FAILED,
                message=f"Failed to execute pytest runner: {e}",
            )
