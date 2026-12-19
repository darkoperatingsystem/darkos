"""Inv-Onto-Bind-01 (AST) and src hygiene guards, built on test_architecture_fitness helpers."""

import ast
from typing import Iterable, List, Set

from test_architecture_fitness import PKG, _modules

# Modules that may build paths from ecosystem_root (Inv-Onto-Bind-01), with justification.
ECOSYSTEM_ROOT_ALLOW = {
    "control/substrate_registry.py",  # the registry itself: sole owner of sibling-repo layout
    "ontology/ontofire_bridge.py",  # ontology bridge: resolves its own sibling checkout
    "ontology/ontology.py",  # ontology bridge: resolves OntoLogic dist
    "control/drift_waves.py",  # <root>/<domain>/<repo> layout lookup, not a named sibling
    "control/dispatcher.py",  # <root>/<domain>/<repo> layout lookup, not a named sibling
}
# Literal "/tmp/" and sys.path.insert are banned in src/darkos except where they are payload text.
# remediate/testgen.py only emits sys.path.insert inside string literals, which the AST ignores.
# fleet.py, fleet_verifier.py, substrate_trust.py take ecosystem_root as a value/containment
# check and never build paths from it, so they need no entry.
LITERAL_ALLOW = {
    "control/security_audit.py": "fixture URIs used as audit test inputs",
}


def _mentions_root(node: ast.AST, tainted: Set[str]) -> bool:
    return any(
        (isinstance(n, ast.Attribute) and n.attr == "ecosystem_root")
        or (isinstance(n, ast.Name) and (n.id == "ecosystem_root" or n.id in tainted))
        for n in ast.walk(node)
    )


def _root_path_builds(source: str) -> List[int]:
    """Line numbers where a path is built (``/`` or ``.joinpath``) from ecosystem_root or an alias."""
    tree = ast.parse(source)
    tainted: Set[str] = set()
    for _ in range(3):  # propagate simple aliases (root = ...; base = root)
        for n in ast.walk(tree):
            if isinstance(n, ast.Assign) and _mentions_root(n.value, tainted):
                tainted.update(t.id for t in n.targets if isinstance(t, ast.Name))
    lines = []
    for n in ast.walk(tree):
        if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Div) and _mentions_root(n.left, tainted):
            lines.append(n.lineno)
        elif (
            isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute)
            and n.func.attr == "joinpath"
            and _mentions_root(n.func.value, tainted)
        ):
            lines.append(n.lineno)
    return sorted(lines)


def _banned_literals(source: str) -> List[int]:
    lines = []
    for n in ast.walk(ast.parse(source)):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and "/tmp/" in n.value:
            lines.append(n.lineno)
        elif isinstance(n, ast.Call) and ast.unparse(n.func) == "sys.path.insert":
            lines.append(n.lineno)
    return sorted(lines)


def _scan(rel_dirs: Iterable[str], allow: Iterable[str], check) -> List[str]:
    out = []
    for path in _modules().values():
        rel = path.relative_to(PKG).as_posix()
        if rel in allow or not any(rel.startswith(d) for d in rel_dirs):
            continue
        out += [f"{rel}:{ln}" for ln in check(path.read_text(encoding="utf-8"))]
    return out


def test_root_path_checker_flags_aliased_root():
    assert _root_path_builds('root = darkos_paths().ecosystem_root\np = root / "x"\n') == [2]
    assert _root_path_builds("p = self.ecosystem_root.joinpath('x')") == [1]
    assert _root_path_builds('p = other / "x"') == []
    assert _banned_literals('open("/tmp/x")\nsys.path.insert(0, p)') == [1, 2]


def test_ecosystem_root_paths_only_in_registry():
    found = _scan(("control/", "commands/"), ECOSYSTEM_ROOT_ALLOW, _root_path_builds)
    assert found == [], "Inv-Onto-Bind-01: build sibling paths via SubstrateRegistry:\n" + "\n".join(found)


def test_no_tmp_literals_or_sys_path_insert_in_src():
    found = _scan(("",), LITERAL_ALLOW, _banned_literals)
    assert found == [], "no '/tmp/' literal or sys.path.insert in src/darkos:\n" + "\n".join(found)
