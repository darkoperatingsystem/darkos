"""AST-driven autonomous test suite synthesizer (Standard 50)."""

from __future__ import annotations

import ast
from datetime import datetime, timezone
import importlib.util
import os
from pathlib import Path
import stat
import sys
from typing import Any, Dict, List, Optional, Union

from ..ingest.quarantine import QuarantineWorkspace
from .models import TestGenResult


class RemediationTestGen:
    """Walks module ASTs and synthesizes hermetic pytest suites for quarantined assets."""

    def __init__(self, quarantine: Optional[QuarantineWorkspace] = None) -> None:
        self.quarantine = quarantine or QuarantineWorkspace()

    def discover_modules_and_symbols(self, repo_path: Path) -> Dict[str, Dict[str, Any]]:
        """Walks Python files in the repository to extract modules, public functions, and classes."""
        results: Dict[str, Dict[str, Any]] = {}
        if not repo_path.exists():
            return results

        src_root = repo_path / "src" if (repo_path / "src").is_dir() else repo_path

        for root, dirs, files in os.walk(src_root):
            dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("__pycache__", "tests", "test", "build", "dist", "venv")]
            for file in files:
                if not file.endswith(".py") or file.startswith("test_"):
                    continue
                file_path = Path(root) / file
                rel_parts = file_path.relative_to(src_root).with_suffix("").parts
                if not rel_parts:
                    continue
                mod_name = ".".join(rel_parts)
                if mod_name.endswith(".__init__"):
                    mod_name = mod_name[:-9]
                if not mod_name:
                    continue

                try:
                    tree = ast.parse(file_path.read_text(encoding="utf-8", errors="ignore"))
                except Exception:
                    continue

                funcs = [n.name for n in ast.iter_child_nodes(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and not n.name.startswith("_")]
                classes = [n.name for n in ast.iter_child_nodes(tree) if isinstance(n, ast.ClassDef) and not n.name.startswith("_")]

                results[mod_name] = {
                    "path": file_path,
                    "functions": sorted(funcs),
                    "classes": sorted(classes),
                }

        return results

    def _render_test_code(self, repo_path: Path, modules: Dict[str, Dict[str, Any]]) -> str:
        """Renders executable pytest test suite containing import and symbol verification."""
        lines = [
            '"""Auto-generated hermetic smoke test suite (Standard 50 / Remediation Engine)."""',
            "",
            "from __future__ import annotations",
            "",
            "import importlib",
            "from pathlib import Path",
            "import sys",
            "import pytest",
            "",
            "# Ensure repository root and src directory are on sys.path",
            f"REPO_ROOT = Path({repr(str(repo_path.resolve()))})",
            "if str(REPO_ROOT) not in sys.path:",
            "    sys.path.insert(0, str(REPO_ROOT))",
            'SRC_DIR = REPO_ROOT / "src"',
            "if SRC_DIR.is_dir() and str(SRC_DIR) not in sys.path:",
            "    sys.path.insert(0, str(SRC_DIR))",
            "",
            "def test_environment_smoke():",
            '    """Verifies basic environment readiness and repo containment."""',
            "    assert REPO_ROOT.exists()",
            "    assert sys.version_info >= (3, 10)",
            "",
        ]

        for mod_name, data in sorted(modules.items()):
            sanitized = mod_name.replace(".", "_").replace("-", "_")
            lines.append(f"def test_import_{sanitized}():")
            lines.append(f'    """Verifies that module {mod_name} can be imported cleanly."""')
            lines.append(f"    mod = importlib.import_module({repr(mod_name)})")
            lines.append("    assert mod is not None")
            lines.append("")

            symbols = data["functions"] + data["classes"]
            if symbols:
                lines.append(f"def test_symbols_{sanitized}():")
                lines.append(f'    """Verifies exported functions and classes exist in {mod_name}."""')
                lines.append(f"    mod = importlib.import_module({repr(mod_name)})")
                for s in symbols:
                    lines.append(f"    assert hasattr(mod, {repr(s)})")
                lines.append("")

        return "\n".join(lines)

    def generate(self, target: Union[str, Path], dry_run: bool = False, output_dir: str = "tests") -> TestGenResult:
        """Synthesizes hermetic pytest suites based on discovered AST symbols."""
        now_str = datetime.now(timezone.utc).isoformat()
        if isinstance(target, Path) or ("/" in str(target) and Path(str(target)).exists()):
            repo_path = Path(target)
        else:
            entry = self.quarantine.get_entry(str(target))
            repo_path = entry.staged_path if entry and entry.staged_path.exists() else Path(str(target))

        if not repo_path or not repo_path.exists():
            return TestGenResult(repo_name=str(target), repo_path=repo_path or Path(str(target)), dry_run=dry_run, timestamp=now_str)

        repo_name = repo_path.resolve().name or str(target)
        modules = self.discover_modules_and_symbols(repo_path)
        tested_symbols: List[str] = []
        for mod_name, data in modules.items():
            for f in data["functions"]:
                tested_symbols.append(f"{mod_name}.{f}")
            for c in data["classes"]:
                tested_symbols.append(f"{mod_name}.{c}")

        test_dir = repo_path / output_dir
        test_file = test_dir / "test_auto_smoke.py"
        files_created: List[str] = []

        # 1. Synthesize pytest.ini if missing to enable pytest runner discovery
        pytest_ini = repo_path / "pytest.ini"
        if not pytest_ini.exists():
            if not dry_run:
                pytest_ini.write_text("[pytest]\ntestpaths = [\"tests\", \"test\"]\npython_files = \"test_*.py\"\n", encoding="utf-8")
                self._sanitize_perms(pytest_ini)
            files_created.append("pytest.ini")

        # 2. Synthesize test_auto_smoke.py
        code = self._render_test_code(repo_path, modules)

        if not dry_run:
            test_dir.mkdir(parents=True, exist_ok=True)
            test_file.write_text(code, encoding="utf-8")
            self._sanitize_perms(test_file)

        files_created.append(f"{output_dir}/test_auto_smoke.py")

        return TestGenResult(
            repo_name=repo_name,
            repo_path=repo_path,
            test_files_created=files_created,
            symbols_tested=tested_symbols,
            dry_run=dry_run,
            timestamp=now_str,
        )

    def _sanitize_perms(self, path: Path) -> None:
        """Strips executable permissions from generated test files."""
        try:
            curr = path.stat().st_mode
            path.chmod(curr & ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
        except Exception:
            pass
