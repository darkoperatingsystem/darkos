"""Shared pytest fixtures and the hermetic test tiers (uplift PLAN 0.2).

Tiers:

- default: hermetic. Every test runs with DarkOS state, cache and ecosystem
  roots pointed at an empty per-test directory, and with the native binaries
  (darklang, ontofire, ontologic) hidden, so the result does not depend on the
  machine. A test that needs a binary must say so with ``@pytest.mark.native``.
- ``native("darklang", ...)``: needs the named binaries. Skips with a reason when
  one is missing, unless the tool is listed in ``DARKOS_REQUIRE_NATIVE``
  (comma-separated, or ``all``); ``scripts/local_ci.sh`` sets it for the tools it
  builds, so the native tier cannot be skipped silently there.
- ``drill``: fire-drill end-to-end runs; selectable with ``-m drill``.
- ``tool_lookup``: exercises the real binary lookups against fake binaries in a
  temporary ecosystem, so the binaries are not hidden (the roots still are).
- ``live``: needs sibling ecosystem checkouts; deselected by default.

``DARKOS_TEST_SHUFFLE_SEED=<int>`` runs the collected tests in a seeded random
order (order-dependence check; ``local_ci.sh`` runs it report-only).
"""

from __future__ import annotations

import os
import random
from pathlib import Path
from typing import Callable, Dict, List, Optional

import pytest

from darkos.control.executor import SubprocessExecutor

NATIVE_TOOLS = ("darklang", "ontofire", "ontologic")
_NATIVE_HINTS = {
    "darklang": "darklang binary not found (set DARKLANG_BIN or run scripts/local_ci.sh)",
    "ontofire": "ontofire binary not found (set ONTOFIRE_BIN or build the ontological-firewall checkout)",
    "ontologic": "ontologic binary not found (set ONTOLOGIC_BIN or put ontologic on PATH)",
}


def _lookups() -> Dict[str, Callable[[], Optional[Path]]]:
    from darkos.lang.bridge import RustDarkLangBridge
    from darkos.ontology.ontofire_bridge import OntoFireBridge
    from darkos.ontology.ontology import OntologySpider

    return {
        "darklang": RustDarkLangBridge.find_binary,
        "ontofire": OntoFireBridge.get_ontofire_binary,
        "ontologic": OntologySpider.get_ontologic_binary,
    }


def _required_native() -> List[str]:
    raw = os.environ.get("DARKOS_REQUIRE_NATIVE", "")
    names = [n.strip() for n in raw.split(",") if n.strip()]
    return list(NATIVE_TOOLS) if "all" in names else names


def native_tools(item: pytest.Item) -> List[str]:
    marker = item.get_closest_marker("native")
    if marker is None:
        return []
    tools = list(marker.args) or ["darklang"]
    unknown = [t for t in tools if t not in NATIVE_TOOLS]
    if unknown:
        raise pytest.UsageError(f"{item.nodeid}: unknown native tool(s) {unknown}; known: {NATIVE_TOOLS}")
    return tools


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "native(*tools): needs native binaries (darklang, ontofire, ontologic)")
    config.addinivalue_line("markers", "drill: fire-drill end-to-end run")
    config.addinivalue_line("markers", "tool_lookup: tests the real native-binary lookup with fake binaries")


def pytest_collection_modifyitems(config: pytest.Config, items: List[pytest.Item]) -> None:
    seed = os.environ.get("DARKOS_TEST_SHUFFLE_SEED")
    if seed:
        random.Random(int(seed)).shuffle(items)


def pytest_report_header(config: pytest.Config) -> str:
    seed = os.environ.get("DARKOS_TEST_SHUFFLE_SEED")
    required = ",".join(_required_native()) or "none"
    return f"darkos tiers: native required={required}" + (f"; shuffle seed={seed}" if seed else "")


def pytest_runtest_setup(item: pytest.Item) -> None:
    tools = native_tools(item)
    if not tools:
        return
    lookups = _lookups()
    required = _required_native()
    for tool in tools:
        if lookups[tool]() is None:
            if tool in required:
                pytest.fail(f"native tier required but {_NATIVE_HINTS[tool]}", pytrace=False)
            pytest.skip(_NATIVE_HINTS[tool])


@pytest.fixture(autouse=True)
def _hermetic_environment(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Isolate DarkOS state/cache/ecosystem roots and hide unrequested native binaries."""
    if request.node.get_closest_marker("live"):
        return
    # A native test keeps the binary its setup check found: pin it through the
    # explicit *_BIN variable before the ecosystem root is isolated.
    lookups = _lookups()
    for tool in native_tools(request.node):
        found = lookups[tool]()
        if found is not None:
            monkeypatch.setenv(f"{tool.upper()}_BIN", str(found))
    root = tmp_path_factory.mktemp("darkos-hermetic")
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(root / "ecosystem"))
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(root / "cache"))
    monkeypatch.setenv("DARKOS_HOME", str(root / "home"))
    from darkos.lang.bridge import RustDarkLangBridge
    from darkos.ontology.ontofire_bridge import OntoFireBridge
    from darkos.ontology.ontology import OntologySpider

    if request.node.get_closest_marker("tool_lookup"):
        return
    allowed = set(native_tools(request.node))
    hidden = classmethod(lambda cls: None)
    if "darklang" not in allowed:
        monkeypatch.setattr(RustDarkLangBridge, "find_binary", hidden)
    if "ontofire" not in allowed:
        monkeypatch.setattr(OntoFireBridge, "get_ontofire_binary", hidden)
    if "ontologic" not in allowed:
        monkeypatch.setattr(OntologySpider, "get_ontologic_binary", hidden)


@pytest.fixture
def host_executor() -> SubprocessExecutor:
    """Explicit host executor for tests that deliberately run on the host."""
    return SubprocessExecutor()
