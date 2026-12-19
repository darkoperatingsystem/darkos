"""Tests for the local-CI lint/type ratchet (A+ roadmap M74)."""

import importlib.util
from pathlib import Path

SPEC = importlib.util.spec_from_file_location(
    "ci_ratchet", Path(__file__).resolve().parent.parent / "scripts" / "ci_ratchet.py"
)
ci_ratchet = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(ci_ratchet)


def test_rise_is_a_regression():
    reg, imp = ci_ratchet.compare({"ruff": {"F401": 3}}, {"ruff": {"F401": 4}})
    assert reg == ["ruff F401: 3 -> 4 (+1)"] and imp == []


def test_new_code_is_a_regression():
    reg, _ = ci_ratchet.compare({"mypy": {}}, {"mypy": {"attr-defined": 1}})
    assert reg == ["mypy attr-defined: 0 -> 1 (+1)"]


def test_fall_is_an_improvement_not_a_failure():
    reg, imp = ci_ratchet.compare({"ruff": {"E701": 5}}, {"ruff": {"E701": 2}})
    assert reg == [] and imp == ["ruff E701: 5 -> 2"]


def test_equal_counts_pass():
    counts = {"ruff": {"F401": 2}, "mypy": {"arg-type": 7}}
    assert ci_ratchet.compare(counts, counts) == ([], [])


def test_tighten_never_loosens_and_drops_zeros():
    base = {"ruff": {"F401": 3, "E701": 2}, "mypy": {"arg-type": 1}}
    cur = {"ruff": {"F401": 5, "E701": 1}, "mypy": {}}
    assert ci_ratchet.tighten(base, cur) == {"ruff": {"E701": 1, "F401": 3}, "mypy": {}}


def test_tighten_does_not_admit_new_codes():
    assert ci_ratchet.tighten({"ruff": {}}, {"ruff": {"B006": 4}}) == {"ruff": {}}


def test_mypy_code_pattern():
    line = 'src/x.py:3: error: Module "a" has no attribute "B"  [attr-defined]'
    assert ci_ratchet.MYPY_CODE.search(line).group(1) == "attr-defined"
