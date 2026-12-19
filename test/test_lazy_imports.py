"""Lazy package exports (docs/ARCHITECTURE_REVIEW.md P1.1)."""

import subprocess
import sys
import types
from pathlib import Path

import pytest

import darkos
import darkos.control as control

SRC = Path(__file__).resolve().parents[1] / "src"


def _fresh_python(code: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code], env={"PYTHONPATH": str(SRC)},
                          capture_output=True, text=True, timeout=60)


def test_importing_one_submodule_does_not_load_the_control_plane():
    res = _fresh_python(
        "import sys, darkos.control.paths\n"
        "heavy = [m for m in ('darkos.control.fleet', 'darkos.control.cvm', 'darkos.control.runtime',"
        " 'darkos.workspace', 'darkos.crypto.identity') if m in sys.modules]\n"
        "assert not heavy, heavy\n"
    )
    assert res.returncode == 0, res.stderr


def test_import_darkos_is_lightweight():
    res = _fresh_python("import sys, darkos\nassert 'darkos.control' not in sys.modules\n")
    assert res.returncode == 0, res.stderr


@pytest.mark.parametrize("name", control.__all__)
def test_every_exported_name_resolves(name):
    assert getattr(control, name) is not None


def test_export_count_unchanged():
    assert len(control.__all__) == 128


def test_submodule_attribute_access():
    assert isinstance(control.fleet, types.ModuleType)
    assert control.fleet.FleetLock is control.FleetLock


def test_unknown_attribute_raises():
    with pytest.raises(AttributeError):
        control.DefinitelyNotAThing  # noqa: B018


def test_from_import_and_star_import():
    from darkos.control import GitCommitter, find_factory_root  # noqa: F401

    namespace: dict = {}
    exec("from darkos.control import *", namespace)
    assert "FactoryRuntime" in namespace and "strip_secrets" in namespace


def test_dir_lists_exports():
    assert {"FleetLock", "CVMExecutor"} <= set(dir(control))


def test_top_level_lazy_names():
    from darkos import ECOSYSTEM_DOMAINS, WorkspaceManager

    assert WorkspaceManager.__name__ == "WorkspaceManager"
    assert isinstance(ECOSYSTEM_DOMAINS, dict)
    with pytest.raises(AttributeError):
        darkos.NotAThing  # noqa: B018
