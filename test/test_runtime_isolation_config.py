"""Fail-closed factory.config.json loading (docs/ARCHITECTURE_REVIEW.md P0.2)."""

import json
from pathlib import Path

import pytest

from darkos.control.runtime import FactoryConfigError, _load_factory_isolation_cfg


def _write(tmp_path: Path, text: str, folder: str = "planning") -> Path:
    cfg = tmp_path / folder / "factory.config.json"
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text, encoding="utf-8")
    return cfg


def test_missing_config_returns_empty(tmp_path: Path):
    assert _load_factory_isolation_cfg(tmp_path) == {}


def test_valid_config_returns_isolation(tmp_path: Path):
    _write(tmp_path, json.dumps({"isolation": {"executor": "docker", "offline": True}}))
    assert _load_factory_isolation_cfg(tmp_path) == {"executor": "docker", "offline": True}


def test_dot_planning_is_used(tmp_path: Path):
    _write(tmp_path, json.dumps({"isolation": {"executor": "cvm"}}), folder=".planning")
    assert _load_factory_isolation_cfg(tmp_path) == {"executor": "cvm"}


def test_config_without_isolation_returns_empty(tmp_path: Path):
    _write(tmp_path, json.dumps({"name": "x"}))
    assert _load_factory_isolation_cfg(tmp_path) == {}


def test_malformed_json_raises_and_names_file(tmp_path: Path):
    cfg = _write(tmp_path, '{"isolation": {"executor": "docker",}')
    with pytest.raises(FactoryConfigError, match="Cannot parse") as excinfo:
        _load_factory_isolation_cfg(tmp_path)
    assert str(cfg) in str(excinfo.value)


def test_non_object_top_level_raises(tmp_path: Path):
    _write(tmp_path, "[1, 2, 3]")
    with pytest.raises(FactoryConfigError, match="must contain a JSON object"):
        _load_factory_isolation_cfg(tmp_path)


def test_non_object_isolation_raises(tmp_path: Path):
    _write(tmp_path, json.dumps({"isolation": ["docker"]}))
    with pytest.raises(FactoryConfigError, match="'isolation'"):
        _load_factory_isolation_cfg(tmp_path)
