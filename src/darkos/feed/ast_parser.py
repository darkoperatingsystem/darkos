"""Python AST Parser for sensory code symbol and schema extraction."""

from __future__ import annotations

import ast
import inspect
from pathlib import Path
from typing import List, Optional, Set, Tuple

from .models import SymbolInfo


class PythonASTParser:
    """Parses Python source files using AST to extract symbols, schemas, and datastores."""

    KNOWN_DATASTORE_KEYWORDS = {
        "sqlite3": "sqlite",
        "sqlite": "sqlite",
        "neo4j": "neo4j",
        "redis": "redis",
        "duckdb": "duckdb",
        "psycopg2": "postgres",
        "asyncpg": "postgres",
        "sqlalchemy": "sqlalchemy",
        "qdrant": "vector_qdrant",
        "chromadb": "vector_chroma",
    }

    @classmethod
    def parse_file(cls, file_path: Path, repo_root: Optional[Path] = None) -> Tuple[List[SymbolInfo], List[str], Set[str]]:
        """Parses a Python file and returns (symbols, schemas, datastores)."""
        rel_path = str(file_path.relative_to(repo_root)) if repo_root else str(file_path)
        try:
            content = file_path.read_text(encoding="utf-8", errors="ignore")
            return cls.parse_source(content, rel_path)
        except Exception:
            return [], [], set()

    @classmethod
    def parse_source(cls, source_code: str, file_path: str = "") -> Tuple[List[SymbolInfo], List[str], Set[str]]:
        """Parses Python source code string into symbols, schemas, and detected datastores."""
        symbols: List[SymbolInfo] = []
        schemas: List[str] = []
        datastores: Set[str] = set()

        try:
            tree = ast.parse(source_code)
        except SyntaxError:
            return symbols, schemas, datastores

        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                sym = cls._extract_class_symbol(node, file_path)
                symbols.append(sym)
                if cls._is_schema_class(node):
                    schemas.append(node.name)

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_") or node.name == "__init__":
                    sym = cls._extract_function_symbol(node, file_path)
                    symbols.append(sym)

            elif isinstance(node, ast.Import):
                for alias in node.names:
                    cls._check_datastore_import(alias.name, datastores)

            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    cls._check_datastore_import(node.module, datastores)

        return symbols, schemas, datastores

    @classmethod
    def _extract_class_symbol(cls, node: ast.ClassDef, file_path: str) -> SymbolInfo:
        """Extracts symbol information from a ClassDef AST node."""
        doc = ast.get_docstring(node)
        bases = [b.id for b in node.bases if isinstance(b, ast.Name)]
        sig = f"class {node.name}" + (f"({', '.join(bases)})" if bases else "")
        return SymbolInfo(
            name=node.name,
            symbol_type="class",
            file_path=file_path,
            line_number=node.lineno,
            docstring=doc.strip().splitlines()[0] if doc else None,
            signature=sig,
        )

    @classmethod
    def _extract_function_symbol(
        cls, node: ast.FunctionDef | ast.AsyncFunctionDef, file_path: str
    ) -> SymbolInfo:
        """Extracts symbol information from a FunctionDef AST node."""
        doc = ast.get_docstring(node)
        args_list = [a.arg for a in node.args.args]
        is_async = isinstance(node, ast.AsyncFunctionDef)
        prefix = "async def " if is_async else "def "
        sig = f"{prefix}{node.name}({', '.join(args_list)})"
        return SymbolInfo(
            name=node.name,
            symbol_type="function",
            file_path=file_path,
            line_number=node.lineno,
            docstring=doc.strip().splitlines()[0] if doc else None,
            signature=sig,
        )

    @classmethod
    def _is_schema_class(cls, node: ast.ClassDef) -> bool:
        """Determines if a class is likely a data schema or domain model."""
        base_names = {b.id for b in node.bases if isinstance(b, ast.Name)}
        if any(b in ("BaseModel", "Schema", "Record", "Entity") for b in base_names):
            return True
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Name) and decorator.id == "dataclass":
                return True
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Name):
                if decorator.func.id == "dataclass":
                    return True
        return any(node.name.endswith(suffix) for suffix in ("Model", "Schema", "Entity", "Config", "DTO"))

    @classmethod
    def _check_datastore_import(cls, module_name: str, datastores: Set[str]) -> None:
        """Checks if imported module corresponds to a recognized data store."""
        base_mod = module_name.split(".")[0].lower()
        if base_mod in cls.KNOWN_DATASTORE_KEYWORDS:
            datastores.add(cls.KNOWN_DATASTORE_KEYWORDS[base_mod])
