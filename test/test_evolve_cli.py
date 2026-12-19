"""CLI tests for `darkos evolve` (`meta` / `selfmod` aliases)."""

from __future__ import annotations

import json
from pathlib import Path
import subprocess

import pytest

import darkos.evolve as evolve_pkg
from darkos.cli import main
from darkos.commands import CommandRegistry, EvolveCommand
from darkos.evolve import RunTelemetryRecord, TelemetryMiner


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)


def _init_git_repo(repo: Path) -> None:
    repo.mkdir(parents=True, exist_ok=True)
    _git(repo, "init", "-q", "-b", "main")
    _git(repo, "config", "user.email", "test@example.com")
    _git(repo, "config", "user.name", "Tester")


def _seed_telemetry(repo: Path) -> None:
    for idx in range(3):
        TelemetryMiner.record_run(
            repo,
            RunTelemetryRecord(
                source=f"run-{idx}",
                timestamp="2026-11-19T00:00:00Z",
                passed=(idx == 0),
                exit_code=0 if idx == 0 else 1,
                duration_seconds=10.0 + idx,
                tokens_used=1000 * (idx + 1),
                llm_calls=4,
                budget_exceeded="tokens" if idx > 0 else None,
                conflict_files=["src/darkos/hot.py"] if idx > 0 else [],
                failure_reasons=["budget_exceeded"] if idx > 0 else [],
            ),
        )


def test_evolve_public_api_exports() -> None:
    expected = {
        "AdaptivePolicy", "EvolutionProposal", "GateLockManifest", "GateLockViolation",
        "RunTelemetryRecord", "SelfModAuditResult", "TelemetrySummary",
        "TelemetryMiner", "PolicyAdapter", "OntologyEvolver", "StandardsEvolver",
        "ImmutableGateLock", "GateLockViolationError", "is_immutable_gate_path",
        "SelfModificationGuard",
    }
    assert expected.issubset(set(evolve_pkg.__all__))
    for name in expected:
        assert hasattr(evolve_pkg, name)


def test_evolve_registered_with_aliases() -> None:
    registry = CommandRegistry()
    cmd = registry.get_command("evolve")
    assert isinstance(cmd, EvolveCommand)
    assert registry.get_command("meta") is cmd
    assert registry.get_command("selfmod") is cmd


@pytest.mark.parametrize("cmd_name", ["evolve", "meta", "selfmod"])
def test_evolve_help_and_missing_action(cmd_name: str, capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        main([cmd_name, "--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for sub in ("telemetry", "adapt", "ontology", "standards", "lock", "audit-selfmod"):
        assert sub in out

    assert main([cmd_name]) == 2
    assert "usage: darkos evolve" in capsys.readouterr().out


def test_evolve_telemetry_json_and_text(tmp_path: Path, capsys) -> None:
    _seed_telemetry(tmp_path)
    assert main(["evolve", "telemetry", "--repo", str(tmp_path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["total_runs"] == 3
    assert data["passed_runs"] == 1
    assert data["failed_runs"] == 2
    assert data["budget_halts"] == 2
    assert data["conflict_hotspots"]["src/darkos/hot.py"] == 2

    assert main(["meta", "telemetry", "--repo", str(tmp_path)]) == 0
    assert "runs=3 passed=1 failed=2" in capsys.readouterr().out


def test_evolve_adapt_dry_run_and_write(tmp_path: Path, capsys) -> None:
    _seed_telemetry(tmp_path)
    policy_file = tmp_path / "planning" / "adaptive_policy.json"

    assert main(["evolve", "adapt", "--repo", str(tmp_path), "--json"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["written"] is False
    assert not policy_file.exists()
    assert data["policy"]["budget_warning_ratio"] == 0.65
    assert "src/darkos/hot.py" in data["policy"]["conflict_hotspot_files"]

    assert main(["evolve", "adapt", "--repo", str(tmp_path), "--write", "--json"]) == 0
    written = json.loads(capsys.readouterr().out)
    assert written["written"] is True
    assert policy_file.is_file()
    persisted = json.loads(policy_file.read_text(encoding="utf-8"))
    assert persisted["max_worker_retries"] == 1


def test_evolve_ontology_stage_apply_and_missing_dsfo(tmp_path: Path, capsys) -> None:
    assert main(["evolve", "ontology", "--repo", str(tmp_path), "--json"]) == 1
    assert "error" in json.loads(capsys.readouterr().out)

    dsfo = tmp_path / "ontology" / "tier3_dsf_o.ttl"
    dsfo.parent.mkdir(parents=True, exist_ok=True)
    dsfo.write_text(
        "@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n"
        "@prefix owl: <http://www.w3.org/2002/07/owl#> .\n"
        "@prefix cco: <http://www.ontologyrepository.com/CommonCoreOntologies/> .\n"
        "@prefix dsfo: <https://darkos.org/ontology/dsfo#> .\n\n"
        "dsfo:ExistingUnit a owl:Class ;\n    rdfs:subClassOf cco:InformationContentEntity .\n",
        encoding="utf-8",
    )
    prod = tmp_path / "product_a"
    prod_ttl = prod / "ontology" / "product_domain.ttl"
    prod_ttl.parent.mkdir(parents=True, exist_ok=True)
    prod_ttl.write_text(
        '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .\n'
        '@prefix owl: <http://www.w3.org/2002/07/owl#> .\n'
        '@prefix cco: <http://www.ontologyrepository.com/CommonCoreOntologies/> .\n'
        '@prefix prod: <https://example.org/prod#> .\n\n'
        'prod:TelemetryWidget a owl:Class ;\n'
        '    rdfs:subClassOf cco:InformationContentEntity ;\n'
        '    rdfs:label "Telemetry Widget" .\n',
        encoding="utf-8",
    )

    assert main([
        "evolve", "ontology", "--repo", str(tmp_path), "--product-repo", str(prod),
        "--dsfo", str(dsfo), "--min-occurrences", "1", "--stage", "--json",
    ]) == 0
    staged = json.loads(capsys.readouterr().out)
    assert staged["count"] == 1
    assert Path(staged["staged_path"]).is_file()
    assert "dsfo:TelemetryWidget" not in dsfo.read_text(encoding="utf-8")

    assert main([
        "evolve", "ontology", "--repo", str(tmp_path), "--product-repo", str(prod),
        "--dsfo", str(dsfo), "--apply", "--json",
    ]) == 0
    applied = json.loads(capsys.readouterr().out)
    assert applied["applied"] == ["onto-class-TelemetryWidget"]
    assert "dsfo:TelemetryWidget" in dsfo.read_text(encoding="utf-8")


def test_evolve_standards_stage_and_export(tmp_path: Path, monkeypatch, capsys) -> None:
    _seed_telemetry(tmp_path)
    docs_dir = tmp_path / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    (docs_dir / "capabilities.json").write_text(
        json.dumps({"capabilities": [{"id": "cap_evolve", "name": "evolve-tool", "status": "OPERATIONAL"}]}),
        encoding="utf-8",
    )
    ext_root = tmp_path / "ext_skills"
    ext_seed = ext_root / "docs" / "tool-registry.seed.json"
    ext_seed.parent.mkdir(parents=True, exist_ok=True)
    ext_seed.write_text(json.dumps({"evolved_tools": {}}), encoding="utf-8")
    monkeypatch.setenv("SWE_SKILLS_ROOT", str(ext_root))

    assert main(["evolve", "standards", "--repo", str(tmp_path), "--stage", "--export-skills", "--json"]) == 0
    local = json.loads(capsys.readouterr().out)
    assert local["count"] >= 3
    assert len(local["staged_files"]) >= 1
    assert local["skill_export"]["applied_external"] is False
    assert json.loads(ext_seed.read_text(encoding="utf-8"))["evolved_tools"] == {}

    Path(local["skill_export"]["staged_path"]).unlink()
    assert main(["evolve", "standards", "--repo", str(tmp_path), "--apply-external", "--json"]) == 0
    ext = json.loads(capsys.readouterr().out)
    assert ext["skill_export"]["applied_external"] is True
    assert "evolve-tool" in json.loads(ext_seed.read_text(encoding="utf-8"))["evolved_tools"]

    monkeypatch.delenv("SWE_SKILLS_ROOT", raising=False)
    assert main(["evolve", "standards", "--repo", str(tmp_path), "--export-skills", "--apply-external", "--json"]) == 1
    fail_ext = json.loads(capsys.readouterr().out)
    assert fail_ext["skill_export"]["applied_external"] is False


def test_evolve_lock_capture_and_verify_pass_fail(tmp_path: Path, capsys) -> None:
    gate_file = tmp_path / "scripts" / "verify_factory_compliance.sh"
    gate_file.parent.mkdir(parents=True, exist_ok=True)
    gate_file.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    shacl_file = tmp_path / "ontology" / "shapes" / "core.shacl.ttl"
    shacl_file.parent.mkdir(parents=True, exist_ok=True)
    shacl_file.write_text("# shacl shape\n", encoding="utf-8")
    manifest_path = tmp_path / "planning" / "gate_lock.json"

    assert main(["selfmod", "lock", "--repo", str(tmp_path), "--output", str(manifest_path), "--json"]) == 0
    cap = json.loads(capsys.readouterr().out)
    assert cap["mode"] == "capture"
    assert cap["file_count"] == 2
    assert manifest_path.is_file()

    assert main(["evolve", "lock", "--repo", str(tmp_path), "--verify", str(manifest_path), "--json"]) == 0
    ok = json.loads(capsys.readouterr().out)
    assert ok["intact"] is True
    assert ok["violations"] == []

    gate_file.write_text("#!/usr/bin/env bash\n# tampered\nexit 0\n", encoding="utf-8")
    assert main(["evolve", "lock", "--repo", str(tmp_path), "--verify", str(manifest_path), "--json"]) == 1
    bad = json.loads(capsys.readouterr().out)
    assert bad["intact"] is False
    assert bad["violations"][0]["reason"] == "sha256_mismatch"


def test_evolve_audit_selfmod_pass_and_fail(tmp_path: Path, capsys) -> None:
    repo = tmp_path / "darkos_clone"
    _init_git_repo(repo)
    (repo / "pyproject.toml").write_text('[project]\nname = "darkos"\n', encoding="utf-8")
    (repo / "scripts").mkdir()
    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    (repo / "src" / "darkos").mkdir(parents=True)
    (repo / "src" / "darkos" / "app.py").write_text("VALUE = 1\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "base")

    _git(repo, "checkout", "-q", "-b", "safe-branch")
    (repo / "src" / "darkos" / "app.py").write_text("VALUE = 2\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "safe edit")
    assert main(["evolve", "audit-selfmod", "--repo", str(repo), "--base", "main", "--target", "HEAD", "--json"]) == 0
    res_ok = json.loads(capsys.readouterr().out)
    assert res_ok["allowed"] is True
    assert res_ok["is_self_target"] is True

    (repo / "scripts" / "verify_factory_compliance.sh").write_text("#!/bin/sh\n# weakened\nexit 0\n", encoding="utf-8")
    _git(repo, "add", ".")
    _git(repo, "commit", "-q", "-m", "unsafe gate edit")
    assert main(["evolve", "audit-selfmod", "--repo", str(repo), "--base", "main", "--target", "HEAD", "--json"]) == 1
    res_bad = json.loads(capsys.readouterr().out)
    assert res_bad["allowed"] is False
    assert "scripts/verify_factory_compliance.sh" in res_bad["violating_paths"]


def test_evolve_ontology_apply_rejects_external_dsfo_and_lock_hmac_env(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    inner = tmp_path / "inner_repo"
    inner.mkdir()
    outside = tmp_path / "outside.ttl"
    outside.write_text("@prefix owl: <http://www.w3.org/2002/07/owl#> .\n", encoding="utf-8")
    assert main(["evolve", "ontology", "--repo", str(inner), "--dsfo", str(outside), "--apply", "--json"]) == 1
    assert "CRMA" in json.loads(capsys.readouterr().out)["error"]
    link = inner / "link_outside.ttl"
    link.symlink_to(outside)
    assert main(["evolve", "ontology", "--repo", str(inner), "--dsfo", str(link), "--apply", "--json"]) == 1
    assert "CRMA" in json.loads(capsys.readouterr().out)["error"]

    gate_file = inner / "scripts" / "verify_factory_compliance.sh"
    gate_file.parent.mkdir(parents=True, exist_ok=True)
    gate_file.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
    manifest = inner / "planning" / "hmac_lock.json"

    monkeypatch.setenv("DARKOS_HMAC_TEST_KEY", "s3cr3t-hmac-key")
    assert main(["evolve", "lock", "--repo", str(inner), "--output", str(manifest), "--hmac-key-env", "DARKOS_HMAC_TEST_KEY", "--json"]) == 0
    cap = json.loads(capsys.readouterr().out)
    assert cap["manifest"]["hmac_sha256"]

    assert main(["evolve", "lock", "--repo", str(inner), "--verify", str(manifest), "--hmac-key-env", "DARKOS_HMAC_TEST_KEY", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["intact"] is True

    monkeypatch.setenv("DARKOS_HMAC_TEST_KEY", "wrong-key")
    assert main(["evolve", "lock", "--repo", str(inner), "--verify", str(manifest), "--hmac-key-env", "DARKOS_HMAC_TEST_KEY", "--json"]) == 1
    bad = json.loads(capsys.readouterr().out)
    assert bad["intact"] is False
    assert bad["violations"][0]["reason"] == "hmac_mismatch"

    bad_manifest = inner / "planning" / "bad_type.json"
    bad_manifest.write_text(json.dumps({"hashes": None, "manifest_sha256": 123}), encoding="utf-8")
    assert main(["evolve", "lock", "--repo", str(inner), "--verify", str(bad_manifest), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["intact"] is False
    monkeypatch.delenv("DARKOS_HMAC_TEST_KEY", raising=False)
    assert main(["evolve", "lock", "--repo", str(inner), "--verify", str(manifest), "--hmac-key-env", "DARKOS_HMAC_TEST_KEY", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["intact"] is False
