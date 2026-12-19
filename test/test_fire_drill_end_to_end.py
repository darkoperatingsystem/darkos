"""End-to-end integration test suite for Autonomous Lights-Out Fire-Drill.

Standard 01 / Standard 04 / Standard 08 / Standard 28 / Standard 29 / Standard 31 / Standard 41:
Verifies 8-stage zero-keystroke sprint: context assimilation, DarkIR SMT solving,
COW sandboxing, TDD self-repair, K8s CRD reconciliation, Ed25519 signing, and CLI.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict

import pytest

from darkos.commands.intent_cmd import IntentCommand
from darkos.control.agent_engine import BaseLLMDriver, DriverConfig
from darkos.validation.fire_drill import FireDrillOrchestrator


pytestmark = pytest.mark.drill


REPO_ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.native("darklang")
def test_fire_drill_orchestrator_full_sprint() -> None:
    """Verify complete 8-stage autonomous sprint execution and Toulmin telemetry."""
    orchestrator = FireDrillOrchestrator(repo_root=REPO_ROOT, mock=True)
    prompt = "Implement telemetry cache flush mechanism and verify unit tests"
    report = orchestrator.run_sprint(prompt=prompt, domain="autonomous-ai")

    assert report["all_passed"] is True
    assert report["mode"] == "mock"
    assert report["total_duration_ms"] > 0
    stages = report["stages"]

    # 1. Context Assimilation
    assert stages["1_context_assimilation"]["status"] == "PASSED"
    assert stages["1_context_assimilation"]["files_ingested"] > 0

    # 2. SMT Intent Transpilation
    assert stages["2_intent_transpilation"]["status"] == "PASSED"
    assert stages["2_intent_transpilation"]["smt_invariants_verified"] is True

    # 3. COW Sandboxing
    assert stages["3_cow_sandboxing"]["status"] == "PASSED"
    assert stages["3_cow_sandboxing"]["crma_isolated"] is True

    # 4. TDD Convergence
    assert stages["4_tdd_convergence"]["status"] == "PASSED"
    assert stages["4_tdd_convergence"]["retries"] <= 5
    assert stages["4_tdd_convergence"]["files_synthesized"] > 0

    # 5. K8s CRD Reconciliation
    assert stages["5_k8s_reconciliation"]["status"] == "PASSED"
    assert stages["5_k8s_reconciliation"]["workspace_phase"] == "Ready"
    assert stages["5_k8s_reconciliation"]["task_phase"] == "Succeeded"
    assert stages["5_k8s_reconciliation"]["exit_code"] == 0

    # 6. Cryptographic Attestation
    assert stages["6_crypto_attestation"]["status"] == "PASSED"
    assert stages["6_crypto_attestation"]["algorithm"] == "Ed25519"
    assert stages["6_crypto_attestation"]["verified"] is True

    # 7. Compliance Assurance
    assert stages["7_compliance_assurance"]["status"] == "PASSED"
    assert stages["7_compliance_assurance"]["grade"] == "Grade A"
    assert stages["7_compliance_assurance"]["exit_code"] == 0
    assert stages["7_compliance_assurance"]["passed_gates"] == 11
    assert stages["7_compliance_assurance"]["total_gates"] == 11

    # 8. Toulmin Scientific Argument
    toulmin = report["toulmin_argument"]
    assert "Lights-Out Autonomous Factory" in toulmin["claim"]
    assert toulmin["qualifier"] == "Deterministic"
    assert "Standards 01" in toulmin["backing"]


def test_fire_drill_orchestrator_fails_closed_without_driver_or_mock() -> None:
    """Verify FireDrillOrchestrator fails closed unless driver or mock=True is supplied."""
    with pytest.raises(ValueError, match="explicit LLM driver or mock=True"):
        FireDrillOrchestrator(repo_root=REPO_ROOT)


def test_fire_drill_stage_7_reflects_real_compliance_output(tmp_path: Path) -> None:
    """Verify Stage 7 runs verify_factory_compliance.sh and parses failure output."""
    scripts_dir = tmp_path / "scripts"
    scripts_dir.mkdir(parents=True)
    script = scripts_dir / "verify_factory_compliance.sh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        "echo '📊 AUDIT SUMMARY: 10/11 structural gates passed (1 defects detected)'\n"
        "echo '⚠️  FACTORY COMPLIANCE VERDICT: CONDITIONALLY COMPLIANT [Grade B (90% Gates Passed)]'\n"
        "exit 1\n",
        encoding="utf-8",
    )
    script.chmod(0o755)

    class _StubLiveDriver(BaseLLMDriver):
        def generate(
            self,
            prompt: str,
            system: Any = None,
            json_schema: Any = None,
        ) -> Dict[str, Any]:
            return {"files": [], "rationale": "ok"}

    orch = FireDrillOrchestrator(
        repo_root=tmp_path,
        driver=_StubLiveDriver(DriverConfig(base_url="http://localhost:11434", model="test")),
    )
    assert orch.mode == "live"
    stage7 = orch._run_compliance_check()
    assert stage7["status"] == "FAILED"
    assert stage7["grade"] == "Grade B"
    assert stage7["exit_code"] == 1
    assert stage7["passed_gates"] == 10
    assert stage7["total_gates"] == 11


@pytest.mark.native("darklang")
def test_cli_intent_firedrill_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    """Verify darkos intent firedrill CLI subcommand in stdout and JSON modes."""
    cmd = IntentCommand()
    parser = argparse.ArgumentParser()
    subparsers = parser.add_subparsers(dest="command")
    cmd.register_parser(subparsers, argparse.ArgumentParser(add_help=False))

    # Test stdout format
    args_std = parser.parse_args([
        "intent",
        "firedrill",
        "Implement secure token rotation handler",
        "-d",
        "security-compliance",
        "--mock",
    ])
    code_std = cmd.execute(args_std)
    assert code_std == 0

    # Test json format
    args_json = parser.parse_args([
        "intent",
        "firedrill",
        "Implement raft snapshot exporter",
        "--json",
        "--mock",
    ])
    code_json = cmd.execute(args_json)
    assert code_json == 0


def test_standard_31_loc_budgets() -> None:
    """Assert all Phase 57.4 files strictly obey the <= 250 LOC budget."""
    files_to_check = [
        REPO_ROOT / "src" / "darkos" / "validation" / "fire_drill.py",
        REPO_ROOT / "src" / "darkos" / "commands" / "intent_cmd.py",
        REPO_ROOT / "test" / "test_fire_drill_end_to_end.py",
    ]
    for file_path in files_to_check:
        lines = len(file_path.read_text(encoding="utf-8").splitlines())
        assert lines <= 250, f"{file_path.name} exceeds 250 LOC limit: {lines} lines"
