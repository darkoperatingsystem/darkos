"""AST-Based Codebase Introspection and Complexity Analyzer."""

import ast
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import List, Optional, Set

from .models import (
    ComplexityBudget,
    EntropyRisk,
    FileComplexity,
    IntrospectionGate,
    IntrospectionReport,
)


class ComplexityAnalyzer:
    """Analyzes source files for complexity creep, behemoth anti-patterns, and entropy."""

    DEFAULT_IGNORE_DIRS: Set[str] = {
        ".git", ".cache", "__pycache__", "node_modules", ".venv",
        "venv", "build", "dist", ".pytest_cache", ".mypy_cache",
    }

    def __init__(self, budget: Optional[ComplexityBudget] = None) -> None:
        self.budget = budget or ComplexityBudget()

    def analyze_file(self, file_path: Path) -> Optional[FileComplexity]:
        """Analyze a single file for complexity metrics."""
        if not file_path.is_file() or file_path.suffix not in [".py", ".sh", ".rs", ".js", ".ts", ".dark"]:
            return None

        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return None

        lines = content.splitlines()
        loc = len(lines)
        blank_loc = sum(1 for line in lines if not line.strip())
        comment_loc = sum(1 for line in lines if line.strip().startswith(("#", "//", "/*", "*")))
        code_loc = loc - blank_loc - comment_loc

        # Indentation depth probe
        max_indent = 0
        for line in lines:
            if line.strip():
                leading_spaces = len(line) - len(line.lstrip(" "))
                indent_level = leading_spaces // 4
                if indent_level > max_indent:
                    max_indent = indent_level

        func_count = 0
        class_count = 0
        import_count = 0
        branch_count = 0

        if file_path.suffix == ".py":
            try:
                tree = ast.parse(content, filename=str(file_path))
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        func_count += 1
                    elif isinstance(node, ast.ClassDef):
                        class_count += 1
                    elif isinstance(node, (ast.Import, ast.ImportFrom)):
                        import_count += 1
                    elif isinstance(node, (ast.If, ast.For, ast.While, ast.Try, ast.Match)):
                        branch_count += 1
            except SyntaxError:
                pass
        else:
            # Fallback heuristic line scanning
            func_count = sum(1 for l in lines if any(k in l for k in ["def ", "fn ", "function ", "func "]))
            class_count = sum(1 for l in lines if any(k in l for k in ["class ", "struct ", "impl "]))
            import_count = sum(1 for l in lines if any(k in l for k in ["import ", "use ", "require(", "include "]))
            branch_count = sum(1 for l in lines if any(k in l for k in ["if ", "else", "for ", "while ", "switch "]))

        # Calculate composite complexity score
        # 1 point per 20 LOC + 2 per function + 3 per class + 1.5 per branch + 4 per indent level over 3
        score = (
            (code_loc / 20.0)
            + (func_count * 2.0)
            + (class_count * 3.0)
            + (branch_count * 1.5)
            + (max(0, max_indent - 3) * 4.0)
        )

        loc_budget = self.budget.get_loc_budget_for_file(file_path)
        func_budget = self.budget.get_function_budget_for_file(file_path)

        violations: List[str] = []
        if code_loc > loc_budget:
            violations.append(f"Exceeds LOC budget ({code_loc} > {loc_budget})")
        if func_count > func_budget:
            violations.append(f"Excessive functions ({func_count} > {func_budget})")
        if class_count > self.budget.max_class_count:
            violations.append(f"Excessive classes ({class_count} > {self.budget.max_class_count})")
        if max_indent > self.budget.max_indent_depth:
            violations.append(f"Deep indentation nesting ({max_indent} > {self.budget.max_indent_depth})")
        if import_count > self.budget.max_import_count:
            violations.append(f"High coupling/fan-in ({import_count} imports > {self.budget.max_import_count})")
        if score > self.budget.max_complexity_score:
            violations.append(f"Complexity score high ({round(score, 1)} > {self.budget.max_complexity_score})")

        # Determine risk rating
        if len(violations) >= 3 or score > 75.0 or code_loc > (loc_budget + 100):
            risk = EntropyRisk.CRITICAL
        elif len(violations) == 2 or score > 50.0 or code_loc > loc_budget:
            risk = EntropyRisk.HIGH
        elif len(violations) == 1 or score > 30.0:
            risk = EntropyRisk.MODERATE
        else:
            risk = EntropyRisk.LOW

        # Recommended refactoring
        refactor_adv = None
        if risk in (EntropyRisk.HIGH, EntropyRisk.CRITICAL):
            if func_count > 10 and branch_count > 15:
                refactor_adv = "Apply Command Registry pattern or Strategy pattern to decouple dispatch logic."
            elif class_count > 4:
                refactor_adv = "Extract classes into a dedicated domain package with single-responsibility modules."
            elif max_indent > 4:
                refactor_adv = "Flatten nested branches via early returns and guard clauses."
            else:
                refactor_adv = "Decompose monolithic file into cohesive orthogonal components per Standard 38."

        return FileComplexity(
            path=str(file_path.resolve()),
            name=file_path.name,
            loc=loc,
            code_loc=code_loc,
            comment_loc=comment_loc,
            blank_loc=blank_loc,
            function_count=func_count,
            class_count=class_count,
            import_count=import_count,
            max_indent_depth=max_indent,
            complexity_score=round(score, 1),
            entropy_risk=risk,
            violations=violations,
            recommended_refactoring=refactor_adv,
        )

    def analyze_directory(
        self, target_dir: Path, gate: IntrospectionGate = IntrospectionGate.AUDIT
    ) -> IntrospectionReport:
        """Scan directory and produce comprehensive introspection report evaluated against specified gate."""
        target = target_dir.resolve()
        files: List[FileComplexity] = []

        for root, dirs, filenames in os.walk(target):
            dirs[:] = [d for d in dirs if d not in self.DEFAULT_IGNORE_DIRS and not d.startswith(".")]
            for f in sorted(filenames):
                fp = Path(root) / f
                res = self.analyze_file(fp)
                if res:
                    files.append(res)

        total_files = len(files)
        total_loc = sum(f.loc for f in files)
        total_code_loc = sum(f.code_loc for f in files)
        avg_loc = round(total_code_loc / max(total_files, 1), 1)

        total_violations = sum(len(f.violations) for f in files)
        avg_score = round(sum(f.complexity_score for f in files) / max(total_files, 1), 1)

        critical_count = sum(1 for f in files if f.entropy_risk == EntropyRisk.CRITICAL)
        high_count = sum(1 for f in files if f.entropy_risk == EntropyRisk.HIGH)

        if critical_count > 0:
            overall_risk = EntropyRisk.CRITICAL
        elif high_count > 1 or total_violations > 5:
            overall_risk = EntropyRisk.HIGH
        elif high_count == 1 or total_violations > 0:
            overall_risk = EntropyRisk.MODERATE
        else:
            overall_risk = EntropyRisk.LOW

        advisories: List[str] = []
        for f in files:
            if f.recommended_refactoring:
                advisories.append(f"[`{f.name}`]: {f.recommended_refactoring}")

        # Gate verification logic per Standard 37
        gate_passed = True
        gate_message = ""
        if gate == IntrospectionGate.PLANNING:
            if critical_count > 0 or high_count > 0:
                gate_passed = False
                gate_message = (
                    f"PRE-PLANNING GATE ALERT: Detected {critical_count} critical and {high_count} high entropy files. "
                    "Implementation plan MUST mandate refactoring / modular decomposition before adding features."
                )
            else:
                gate_passed = True
                gate_message = "PRE-PLANNING GATE PASSED: Codebase complexity is within acceptable budget thresholds."
        elif gate == IntrospectionGate.ACTION:
            if critical_count > 0:
                gate_passed = False
                gate_message = (
                    f"PRE-ACTION GATE BLOCKED: {critical_count} files exceed CRITICAL complexity thresholds. "
                    "Action halted. Refactoring / ADR synthesis required per Standard 38/39."
                )
            elif high_count > 2:
                gate_passed = False
                gate_message = (
                    f"PRE-ACTION GATE BLOCKED: {high_count} files in HIGH entropy status. Action halted."
                )
            else:
                gate_passed = True
                gate_message = "PRE-ACTION GATE PASSED: Codebase complexity is within acceptable mutation limits."
        else:
            gate_passed = (overall_risk != EntropyRisk.CRITICAL)
            gate_message = (
                "AUDIT GATE PASSED." if gate_passed else "AUDIT GATE FAILED: Critical entropy detected."
            )

        return IntrospectionReport(
            root_path=str(target),
            timestamp=datetime.now(timezone.utc).isoformat(),
            total_files=total_files,
            total_loc=total_loc,
            total_code_loc=total_code_loc,
            average_file_loc=avg_loc,
            overall_entropy_score=avg_score,
            entropy_risk=overall_risk,
            budget=self.budget,
            files=files,
            violations_count=total_violations,
            refactoring_advisories=advisories,
            gate=gate,
            gate_passed=gate_passed,
            gate_message=gate_message,
        )
