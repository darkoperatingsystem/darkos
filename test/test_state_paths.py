"""Single owner for DarkOS filesystem locations (docs/ARCHITECTURE_REVIEW.md P1.3)."""

import re
from pathlib import Path

import pytest

from darkos.state_paths import darkos_paths

SRC = Path(__file__).resolve().parents[1] / "src" / "darkos"
ENV_VARS = ("DARKOS_CACHE_DIR", "DARKOS_HOME", "DARKOS_ECOSYSTEM_ROOT")


@pytest.fixture
def clean_env(monkeypatch, tmp_path: Path) -> Path:
    for var in ENV_VARS:
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))
    return tmp_path


def test_defaults_match_previous_hardcoded_locations(clean_env: Path):
    p = darkos_paths()
    assert p.quarantine == clean_env / ".cache" / "darkos" / "quarantine"
    assert p.admitted_manifest == clean_env / ".cache" / "darkos" / "quarantine" / "admitted" / "admitted_fleet.json"
    assert p.raw_crawls == clean_env / ".cache" / "darkos" / "quarantine" / "raw_crawls"
    assert p.feed_db == clean_env / ".cache" / "darkos" / "feed" / "sensory_graph.db"
    assert p.registry == clean_env / ".darkos" / "registry"
    assert p.raft == clean_env / ".darkos" / "raft"
    assert p.keystore == clean_env / ".darkos" / "identities"
    assert p.telemetry_spool == clean_env / ".darkos" / "telemetry" / "spool"
    assert p.ecosystem_root == clean_env / "ecosystem"


def test_environment_overrides(clean_env: Path, monkeypatch):
    monkeypatch.setenv("DARKOS_CACHE_DIR", str(clean_env / "c"))
    monkeypatch.setenv("DARKOS_HOME", str(clean_env / "s"))
    monkeypatch.setenv("DARKOS_ECOSYSTEM_ROOT", str(clean_env / "eco"))
    p = darkos_paths()
    assert p.quarantine == clean_env / "c" / "quarantine"
    assert p.registry == clean_env / "s" / "registry"
    assert p.ecosystem_root == clean_env / "eco"


@pytest.mark.parametrize("var", ENV_VARS)
def test_empty_variable_falls_back_to_default(clean_env: Path, monkeypatch, var: str):
    monkeypatch.setenv(var, "")
    p = darkos_paths()
    assert p.cache == clean_env / ".cache" / "darkos"
    assert p.state == clean_env / ".darkos"
    assert p.ecosystem_root == clean_env / "ecosystem"


def test_paths_are_resolved_per_call(clean_env: Path, monkeypatch):
    first = darkos_paths()
    monkeypatch.setenv("DARKOS_HOME", str(clean_env / "moved"))
    assert darkos_paths().state != first.state


def test_no_hardcoded_darkos_home_locations_outside_state_paths():
    pattern = re.compile(r'Path\.home\(\)\s*/\s*"(\.cache|\.darkos|ecosystem)"')
    offenders = [
        f"{path.relative_to(SRC.parent)}:{lineno}"
        for path in SRC.rglob("*.py")
        if path.name != "state_paths.py"
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if pattern.search(line)
    ]
    assert offenders == [], f"Use darkos.state_paths.darkos_paths() instead: {offenders}"
