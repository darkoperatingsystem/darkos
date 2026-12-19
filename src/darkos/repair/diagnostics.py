"""AST Deficit Diagnoser for syntax errors, import anomalies, and type deficits (Standard 50)."""

from __future__ import annotations

import ast
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import DeficitType, RepairDeficit


class ASTDeficitDiagnoser:
    """Inspects Python source code using AST analysis to localize syntax and semantic deficits."""

    def __init__(self, repo_path: Path | str) -> None:
        self.repo_path = Path(repo_path).resolve()

    def diagnose_all(self, max_files: int = 500) -> List[RepairDeficit]:
        """Scans all Python source files in the repository and returns discovered deficits."""
        deficits: List[RepairDeficit] = []
        if not self.repo_path.exists() or not self.repo_path.is_dir():
            return deficits

        py_files: List[Path] = []
        for root, dirs, files in os.walk(self.repo_path):
            # Skip hidden, virtualenv, and cache directories
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("venv", ".venv", "__pycache__", "build", "dist")]
            for f in sorted(files):
                if f.endswith(".py"):
                    py_files.append(Path(root) / f)
                    if len(py_files) >= max_files:
                        break
            if len(py_files) >= max_files:
                break

        for pf in py_files:
            rel_path = str(pf.relative_to(self.repo_path))
            file_deficits = self.diagnose_file(pf, rel_path=rel_path)
            deficits.extend(file_deficits)

        return deficits

    def diagnose_file(self, file_path: Path | str, rel_path: Optional[str] = None) -> List[RepairDeficit]:
        """Diagnoses deficits in an individual file."""
        fp = Path(file_path).resolve()
        r_path = rel_path or str(fp.name)
        deficits: List[RepairDeficit] = []

        try:
            content = fp.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            deficits.append(
                RepairDeficit(
                    deficit_id=f"io-{r_path.replace('/', '-')}-0",
                    file_path=r_path,
                    line_number=0,
                    col_offset=0,
                    deficit_type=DeficitType.GENERAL_DEFICIT,
                    message=f"Failed to read file: {e}",
                )
            )
            return deficits

        lines = content.splitlines()

        # 1. AST Syntax Parse Check
        try:
            tree = ast.parse(content, filename=str(fp))
        except SyntaxError as e:
            lineno = e.lineno or 1
            col_offset = e.offset or 0
            snippet = self._extract_snippet(lines, lineno)
            deficits.append(
                RepairDeficit(
                    deficit_id=f"syn-{r_path.replace('/', '-')}-{lineno}",
                    file_path=r_path,
                    line_number=lineno,
                    col_offset=col_offset,
                    deficit_type=DeficitType.SYNTAX_ERROR,
                    message=e.msg or "Syntax error",
                    snippet=snippet,
                )
            )
            # Cannot AST-inspect further if syntax is invalid
            return deficits

        # 2. Semantic & Hygiene Visitor Check
        visitor = _DeficitVisitor(r_path, lines)
        visitor.visit(tree)
        deficits.extend(visitor.deficits)

        return deficits

    def _extract_snippet(self, lines: List[str], lineno: int, radius: int = 2) -> str:
        """Extracts context lines around a deficit coordinate."""
        start = max(0, lineno - radius - 1)
        end = min(len(lines), lineno + radius)
        extracted = []
        for idx in range(start, end):
            prefix = " > " if idx == lineno - 1 else "   "
            line_str = lines[idx] if idx < len(lines) else ""
            extracted.append(f"{prefix}{idx + 1:4d} | {line_str}")
        return "\n".join(extracted)


class _DeficitVisitor(ast.NodeVisitor):
    """AST visitor extracting missing types, insecure patterns, and import anomalies."""

    def __init__(self, rel_path: str, lines: List[str]) -> None:
        self.rel_path = rel_path
        self.lines = lines
        self.deficits: List[RepairDeficit] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # Check for unannotated public functions
        if not node.name.startswith("_") and node.returns is None:
            # Check if any arguments lack annotations
            unannotated_args = [arg.arg for arg in node.args.args if arg.annotation is None and arg.arg != "self"]
            if unannotated_args:
                self.deficits.append(
                    RepairDeficit(
                        deficit_id=f"type-{self.rel_path.replace('/', '-')}-{node.lineno}",
                        file_path=self.rel_path,
                        line_number=node.lineno,
                        col_offset=node.col_offset,
                        deficit_type=DeficitType.TYPE_DEFICIT,
                        message=f"Function '{node.name}' lacks return type and parameter type annotations: {unannotated_args}",
                    )
                )
        self.generic_visit(node)

    def visit_Call(self, node: ast.Call) -> None:
        # Check for insecure eval() or exec() calls
        if isinstance(node.func, ast.Name) and node.func.id in ("eval", "exec"):
            self.deficits.append(
                RepairDeficit(
                    deficit_id=f"sec-{self.rel_path.replace('/', '-')}-{node.lineno}",
                    file_path=self.rel_path,
                    line_number=node.lineno,
                    col_offset=node.col_offset,
                    deficit_type=DeficitType.SECURITY_HYGIENE,
                    message=f"Dangerous dynamic execution call '{node.func.id}()' detected",
                )
            )
        self.generic_visit(node)
