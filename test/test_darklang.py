"""Unit and Integration Tests for DarkLang DSL, Parser, and DarkIR."""

import json
from pathlib import Path

import pytest
from darkos.cli import main
from darkos.lang import (
    DarkIRModule,
    DarkLangParser,
    ExecutionState,
    IntentNode,
    Invariant,
    PhaseNode,
    StepNode,
    TemporalHorizon,
    WorkflowNode,
)

REPO_ROOT = Path(__file__).resolve().parent.parent
TEMPLATE_PATH = REPO_ROOT / "templates" / "DARKLANG_MANIFEST_TEMPLATE.dark"


def test_temporal_horizons():
    assert TemporalHorizon.NANO.value == "nano"
    assert TemporalHorizon.MICRO.value == "micro"
    assert TemporalHorizon.MESO.value == "meso"
    assert TemporalHorizon.MACRO.value == "macro"


def test_execution_states():
    states = [s.value for s in ExecutionState]
    for expected in ["PENDING", "DISPATCHED", "RUNNING", "VERIFYING", "CONVERGED", "BLOCKED", "HALTED"]:
        assert expected in states


def test_darkir_roundtrip_serialization():
    intent = IntentNode(
        name="TestIntent",
        epoch="2026-Q3",
        horizon=TemporalHorizon.MESO,
        tier=10,
        invariants=[Invariant(expression="test_coverage >= 0.90")],
        target={"repo": "darkos://meta/feed-brain-gh"},
    )
    wf = WorkflowNode(
        name="TestWF",
        gear=2,
        phases=[
            PhaseNode(
                name="Phase1",
                horizon=TemporalHorizon.MICRO,
                steps=[
                    StepNode(
                        name="Step1",
                        op="EXEC",
                        cmd="echo 'hello'",
                        horizon=TemporalHorizon.NANO,
                        verify_expr="status == 0",
                    )
                ],
            )
        ],
    )
    module = DarkIRModule(version="1.0.0", intent=intent, workflows=[wf])

    json_str = module.to_json()
    assert "TestIntent" in json_str
    assert "test_coverage >= 0.90" in json_str

    deserialized = DarkIRModule.from_json(json_str)
    assert deserialized.intent is not None
    assert deserialized.intent.name == "TestIntent"
    assert deserialized.intent.horizon == TemporalHorizon.MESO
    assert len(deserialized.intent.invariants) == 1
    assert len(deserialized.workflows) == 1
    assert deserialized.workflows[0].phases[0].steps[0].cmd == "echo 'hello'"


def test_darkir_bash_compilation():
    intent = IntentNode(
        name="BashCompileTest",
        invariants=[Invariant(expression="no_absolute_paths")],
    )
    wf = WorkflowNode(
        name="SimpleFlow",
        phases=[
            PhaseNode(
                name="Build",
                steps=[StepNode(name="Make", op="EXEC", cmd="make all")],
            )
        ],
    )
    module = DarkIRModule(intent=intent, workflows=[wf])
    bash = module.compile_to_bash()

    assert "#!/usr/bin/env bash" in bash
    assert "no_absolute_paths" in bash
    assert "make all" in bash
    assert "All phases converged successfully" in bash


def test_parser_from_file():
    assert TEMPLATE_PATH.is_file()
    module = DarkLangParser.parse_file(TEMPLATE_PATH)
    assert module.intent is not None
    assert module.intent.name == "AutonomousFeatureConstruction"
    assert module.intent.horizon == TemporalHorizon.MESO
    assert len(module.intent.invariants) == 4
    assert len(module.workflows) == 1
    assert len(module.workflows[0].phases) == 3


def test_cli_lang_validate(capsys):
    ret = main(["lang", "validate", str(TEMPLATE_PATH)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "[VALID]" in captured.out
    assert "AutonomousFeatureConstruction" in captured.out


def test_cli_lang_inspect(capsys):
    ret = main(["lang", "inspect", str(TEMPLATE_PATH)])
    assert ret == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["intent"]["name"] == "AutonomousFeatureConstruction"


def test_cli_lang_compile(capsys):
    ret = main(["lang", "compile", str(TEMPLATE_PATH), "--target", "bash"])
    assert ret == 0
    captured = capsys.readouterr()
    assert "#!/usr/bin/env bash" in captured.out
    assert "cargo build" in captured.out


def test_cli_lang_status(capsys):
    ret = main(["lang", "status", str(TEMPLATE_PATH)])
    assert ret == 0
    captured = capsys.readouterr()
    assert "DARKLANG MULTI-SCALE TEMPORAL HORIZON STATUS" in captured.out
    assert "[MACRO/MESO]" in captured.out
    assert "[MICRO]" in captured.out
    assert "[NANO]" in captured.out
