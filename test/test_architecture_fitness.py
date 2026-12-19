"""Architecture fitness functions for src/darkos (docs/ARCHITECTURE_REVIEW.md P3.5).

These tests read source with ``ast`` and never import the package, so they are
fast and cannot be affected by import side effects.
"""

import ast
from pathlib import Path
from typing import Dict, Iterator, List, Set

SRC = Path(__file__).resolve().parents[1] / "src"
PKG = SRC / "darkos"

# Ratchet: the number of silent broad ``except Exception`` handlers may only go down.
# When you remove some, lower this number in the same commit.
MAX_SILENT_BROAD_EXCEPTS = 56

FORBIDDEN_CONTROL_DEPENDENCIES = ("darkos.daemon", "darkos.commands", "darkos.cli")


def _module_name(path: Path) -> str:
    parts = list(path.relative_to(SRC).with_suffix("").parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


def _modules() -> Dict[str, Path]:
    return {_module_name(p): p for p in sorted(PKG.rglob("*.py")) if "__pycache__" not in p.parts}


def _resolve(name: str, known: Set[str]) -> str:
    parts = name.split(".")
    while parts and ".".join(parts) not in known:
        parts.pop()
    return ".".join(parts)


def _module_level_nodes(tree: ast.Module) -> Iterator[ast.AST]:
    """Yield nodes executed at import time (skips function and class bodies)."""
    stack: List[ast.AST] = list(tree.body)
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        yield node
        stack.extend(ast.iter_child_nodes(node))


def _import_edges(module_level_only: bool) -> Dict[str, Set[str]]:
    mods = _modules()
    known = set(mods)
    edges: Dict[str, Set[str]] = {m: set() for m in mods}
    for mod, path in mods.items():
        tree = ast.parse(path.read_text(encoding="utf-8"))
        package = mod if path.name == "__init__.py" else mod.rsplit(".", 1)[0]
        nodes = _module_level_nodes(tree) if module_level_only else ast.walk(tree)
        for node in nodes:
            targets: List[str] = []
            if isinstance(node, ast.Import):
                targets = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                if node.level:
                    base = package.split(".")
                    base = base[: len(base) - (node.level - 1)]
                    root = ".".join(base + ([node.module] if node.module else []))
                else:
                    root = node.module or ""
                targets = [root] + [f"{root}.{alias.name}" for alias in node.names]
            for target in targets:
                if target.startswith("darkos"):
                    resolved = _resolve(target, known)
                    if resolved and resolved != mod:
                        edges[mod].add(resolved)
    return edges


def _cycles(edges: Dict[str, Set[str]]) -> List[List[str]]:
    """Tarjan's strongly connected components; returns components with more than one module."""
    index: Dict[str, int] = {}
    low: Dict[str, int] = {}
    stack: List[str] = []
    on_stack: Set[str] = set()
    result: List[List[str]] = []
    counter = [0]

    def visit(v: str) -> None:
        index[v] = low[v] = counter[0]
        counter[0] += 1
        stack.append(v)
        on_stack.add(v)
        for w in sorted(edges.get(v, ())):
            if w not in index:
                visit(w)
                low[v] = min(low[v], low[w])
            elif w in on_stack:
                low[v] = min(low[v], index[w])
        if low[v] == index[v]:
            component = []
            while True:
                w = stack.pop()
                on_stack.discard(w)
                component.append(w)
                if w == v:
                    break
            if len(component) > 1:
                result.append(sorted(component))

    for v in sorted(edges):
        if v not in index:
            visit(v)
    return result


def _silent_broad_excepts() -> List[str]:
    found = []
    for path in _modules().values():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.ExceptHandler):
                continue
            broad = node.type is None or (
                isinstance(node.type, ast.Name) and node.type.id in ("Exception", "BaseException")
            )
            silent = all(
                isinstance(stmt, (ast.Pass, ast.Continue))
                or (isinstance(stmt, ast.Return) and (stmt.value is None or isinstance(stmt.value, ast.Constant)))
                for stmt in node.body
            )
            if broad and silent:
                found.append(f"{path.relative_to(SRC.parent)}:{node.lineno}")
    return found


def test_no_module_level_import_cycles():
    assert _cycles(_import_edges(module_level_only=True)) == []


def test_control_does_not_depend_on_hosting_or_cli_layers():
    edges = _import_edges(module_level_only=False)
    violations = sorted(
        f"{src} -> {dst}"
        for src, dsts in edges.items()
        if src.startswith(("darkos.control", "darkos.mesh", "darkos.isolation", "darkos.telemetry", "darkos.ontology", "darkos.consensus", "darkos.supplychain", "darkos.evolve"))
        for dst in dsts
        if dst.startswith(FORBIDDEN_CONTROL_DEPENDENCIES)
    )
    assert violations == [], "darkos.control, mesh, isolation, telemetry, ontology, consensus, supplychain and evolve must not import daemon/commands/cli:\n" + "\n".join(violations)


def test_silent_broad_except_ratchet():
    found = _silent_broad_excepts()
    assert len(found) <= MAX_SILENT_BROAD_EXCEPTS, (
        f"{len(found)} silent broad except handlers (max {MAX_SILENT_BROAD_EXCEPTS}). "
        "Narrow the exception type or log before swallowing:\n" + "\n".join(found)
    )


def test_fitness_helpers_detect_a_cycle():
    assert _cycles({"a": {"b"}, "b": {"a"}, "c": set()}) == [["a", "b"]]


def test_no_tracked_bytecode():
    import subprocess

    repo = Path(__file__).resolve().parents[1]
    try:
        proc = subprocess.run(
            ["git", "ls-files"], cwd=repo, capture_output=True, text=True, check=False
        )
    except FileNotFoundError:
        import pytest

        pytest.skip("git not installed")
    if proc.returncode != 0:
        import pytest

        pytest.skip("not a git checkout")
    tracked = [p for p in proc.stdout.splitlines() if p.endswith(".pyc") or "__pycache__" in p]
    assert tracked == [], "bytecode must not be tracked (git rm -r --cached):\n" + "\n".join(tracked)
