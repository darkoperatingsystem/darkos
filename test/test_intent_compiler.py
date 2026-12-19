"""
Unit & Integration Test Suite for Natural Language Intent -> DarkLang Transpiler
Verifies domain inference, DarkIR AST synthesis, compile-time SMT invariant proving,
CLI execution, and file complexity budgets (Standard 01, 04, 30, 31).
"""

import json
from pathlib import Path
import pytest

from darkos.cli import main
from darkos.control.intent_compiler import IntentTranspiler, TAXONOMY_DOMAINS
from darkos.lang.bridge import RustDarkLangBridge

requires_darklang = pytest.mark.native("darklang")


def test_domain_inference():
    """Verifies heuristic domain mapping across representative requirements."""
    transpiler = IntentTranspiler()
    assert transpiler.infer_domain("Implement OAuth2 JWT authentication") == "security-compliance"
    assert transpiler.infer_domain("Deploy K8s operator in cluster") == "devops-infrastructure"
    assert transpiler.infer_domain("LLM cognitive prompt reasoning loop") == "reasoning-cognitive"
    assert transpiler.infer_domain("SPARQL query over RDF ontology graph") == "data-knowledge"
    assert transpiler.infer_domain("UDS socket message broker network mesh") == "integration-mesh"
    assert transpiler.infer_domain("Web cockpit dashboard terminal UI") == "human-interface"
    assert transpiler.infer_domain("CVM container sandbox execution runtime") == "execution-runtimes"
    assert transpiler.infer_domain("Poset scheduler topological wave drift") == "control-plane"
    assert transpiler.infer_domain("Generic mathematical calculation") == "foundational"


def test_derive_intent_name():
    """Verifies PascalCase identifier normalization from natural language."""
    transpiler = IntentTranspiler()
    assert transpiler.derive_intent_name("build oauth2 auth system") == "BuildOauth2AuthSystem"
    assert transpiler.derive_intent_name("") == "AutonomousFeature"
    assert transpiler.derive_intent_name("123 numerical leading") == "Intent123NumericalLeading"


@requires_darklang
def test_transpile_and_smt_verification():
    """Verifies that generated DarkIR compiles and passes native Rust SMT proofs."""
    transpiler = IntentTranspiler()
    req = "Build automated security audit and vulnerability scanner"
    is_valid, darkir, report = transpiler.compile_and_verify(req)

    assert is_valid is True
    assert "intent \"BuildAutomatedSecurityAudit\"" in darkir
    assert "assert lateral_writes == blocked" in darkir
    assert "assert no_absolute_paths" in darkir
    assert isinstance(report, dict)
    assert report.get("errors_count", 0) == 0


@requires_darklang
def test_compile_to_file(tmp_path: Path):
    """Verifies manifest writing to disk with target repository override."""
    transpiler = IntentTranspiler()
    out_file = tmp_path / "custom.darkir"
    req = "Deploy k3s operator"

    is_valid, darkir, report = transpiler.compile_and_verify(
        req,
        output_path=out_file,
        target_repo="darkos://repos/k8s-operator",
        gear=3,
        timeout=1800,
    )

    assert is_valid is True
    assert out_file.is_file()
    saved_text = out_file.read_text(encoding="utf-8")
    assert "repo: \"darkos://repos/k8s-operator\"" in saved_text
    assert "gear: 3" in saved_text
    assert "timeout: 1800" in saved_text


@requires_darklang
def test_cli_intent_compile_stdout(capsys):
    """Verifies darkos intent compile CLI command output format."""
    code = main(["intent", "compile", "Implement SPARQL RDF query engine"])
    assert code == 0
    captured = capsys.readouterr()
    assert "Natural Language -> DarkIR Compilation" in captured.out
    assert "SMT Proof : ✅ VALID" in captured.out
    assert "data-knowledge" in captured.out


@requires_darklang
def test_cli_intent_compile_json(capsys):
    """Verifies darkos intent compile --json produces valid JSON payload."""
    code = main(["intent", "compile", "Setup KVM virtual disk appliance", "--json"])
    assert code == 0
    captured = capsys.readouterr()
    data = json.loads(captured.out)
    assert data["is_valid"] is True
    assert data["domain"] == "execution-runtimes"
    assert "BuildAndVerify" in data["darkir"]


@requires_darklang
def test_cli_intent_check(tmp_path: Path, capsys):
    """Verifies darkos intent check command against valid manifest."""
    manifest_p = tmp_path / "valid.dark"
    transpiler = IntentTranspiler()
    _, darkir, _ = transpiler.compile_and_verify("Verify CLI check command", output_path=manifest_p)

    code = main(["intent", "check", str(manifest_p)])
    assert code == 0
    captured = capsys.readouterr()
    assert "Status : ✅ VALID" in captured.out


def test_complexity_budgets():
    """Verifies that all Phase 57.2 modules adhere to Standard 31 (<= 250 LOC)."""
    base_dir = Path(__file__).parent.parent
    files = [
        base_dir / "src/darkos/control/intent_compiler.py",
        base_dir / "src/darkos/commands/intent_cmd.py",
        Path(__file__),
    ]
    for f in files:
        assert f.is_file(), f"Missing file: {f}"
        line_count = len(f.read_text(encoding="utf-8").splitlines())
        assert line_count <= 250, f"File {f.name} exceeds 250 LOC: {line_count}"


def _offline(tmp_path: Path) -> IntentTranspiler:
    return IntentTranspiler(bridge=RustDarkLangBridge(binary_path=tmp_path / "no-darklang"))


def test_compile_fails_closed_without_darklang(tmp_path: Path):
    """Finding 15: a missing verifier must never report a proof as VALID."""
    out = tmp_path / "x.dark"
    is_valid, darkir, report = _offline(tmp_path).compile_and_verify("Deploy k3s operator", output_path=out)
    assert is_valid is False
    assert "DARKLANG_BIN" in report["error"]
    assert "simulated" not in report
    assert "intent" in darkir and not out.exists()


def test_cli_intent_check_without_darklang(tmp_path: Path, capsys, monkeypatch):
    import darkos.lang.bridge as bridge_mod

    manifest = tmp_path / "m.dark"
    manifest.write_text("intent \"X\" {}\n", encoding="utf-8")
    monkeypatch.setattr(bridge_mod.RustDarkLangBridge, "find_binary", classmethod(lambda cls: None))
    assert main(["intent", "check", str(manifest)]) == 1
    assert "DARKLANG_BIN" in capsys.readouterr().err
