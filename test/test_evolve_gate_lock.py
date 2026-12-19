"""Tests for Phase 68.4: ImmutableGateLock and SelfModificationGuard."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
import subprocess
from types import SimpleNamespace
from typing import Dict

import pytest

from darkos.evolve.gate_lock import (
    IMMUTABLE_GATE_FILES,
    GateLockViolationError,
    ImmutableGateLock,
    is_immutable_gate_path,
    normalize_relative_path,
)
from darkos.evolve.models import GateLockManifest
from darkos.evolve.self_mod_guard import SelfModificationGuard

REPO_ROOT = Path(__file__).resolve().parents[1]


def _write(root: Path, rel: str, text: str) -> Path:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return target


def _make_fixture_repo(tmp_path: Path, name: str = "repo") -> Path:
    repo = tmp_path / name
    _write(repo, "pyproject.toml", '[project]\nname = "darkos"\n')
    _write(repo, "scripts/verify_factory_compliance.sh", "#!/bin/sh\nexit 0\n")
    _write(repo, "src/darkos/control/test_synth.py", "# synth\n")
    _write(repo, "src/darkos/evolve/gate_lock.py", "# gate lock\n")
    _write(repo, "ontology/shapes/gate_lock.shacl.ttl", "@prefix sh: <http://www.w3.org/ns/shacl#> .\n")
    _write(repo, "custom/extra.shacl.ttl", "@prefix sh: <http://www.w3.org/ns/shacl#> .\n")
    _write(repo, "tests/test_acceptance.py", "def test_ok(): assert True\n")
    _write(repo, "src/darkos/feature.py", "VALUE = 1\n")
    _write(repo, ".venv/ignored.shacl.ttl", "ignored\n")
    _write(repo, "__pycache__/ignored.shacl.ttl", "ignored\n")
    _write(repo, "node_modules/ignored.shacl.ttl", "ignored\n")
    return repo


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=str(repo), check=True, capture_output=True, text=True)


def _init_git_repo(repo: Path) -> None:
    _git(repo, "init", "-b", "main")
    _git(repo, "config", "user.email", "test@darkos.local")
    _git(repo, "config", "user.name", "DarkOS Test")
    _git(repo, "add", ".")
    _git(repo, "commit", "-m", "initial")


def test_is_immutable_gate_path_classification() -> None:
    for gate in IMMUTABLE_GATE_FILES:
        assert is_immutable_gate_path(gate) is True
    for enforcer in (
        "src/darkos/commands/approve.py", "src/darkos/control/ship_pipeline.py",
        "src/darkos/control/worktree_swarm.py", "src/darkos/control/worktree_merge.py",
        "src/darkos/control/verification.py", "src/darkos/ontology/ontology_reasoner.py",
    ):
        assert enforcer in IMMUTABLE_GATE_FILES
        assert is_immutable_gate_path(enforcer.upper()) is True
    assert is_immutable_gate_path(r"scripts\verify_factory_compliance.sh") is True
    assert is_immutable_gate_path("./scripts/local_ci.sh") is True
    assert is_immutable_gate_path("ontology/shapes/custom.ttl") is True
    assert is_immutable_gate_path("any/dir/policy.shacl.ttl") is True
    assert is_immutable_gate_path("test/test_anything.py") is True
    assert is_immutable_gate_path("tests/helper.py") is True
    assert is_immutable_gate_path("src/darkos/test_inline.py") is True
    assert is_immutable_gate_path("src/darkos/conftest.py") is True
    # Traversal, absolute, empty, dot, and NUL paths fail closed.
    for bad in ("../outside.py", r"..\outside.py", "src/../outside.py", "/etc/passwd", "", ".", "src/a\x00.py"):
        assert is_immutable_gate_path(bad) is True
    # Normal application paths (including dot-prefixed dirs) are allowed.
    assert normalize_relative_path(".github/workflows/ci.yml") == (".github/workflows/ci.yml", False)
    assert is_immutable_gate_path("src/darkos/evolve/policy.py") is False
    assert is_immutable_gate_path("docs/README.md") is False


def test_capture_verify_and_roundtrip_fixture_and_real_repo(tmp_path: Path) -> None:
    repo = _make_fixture_repo(tmp_path)
    key = b"super-secret-gate-key"
    manifest = ImmutableGateLock.capture(repo, hmac_key=key)
    for expected in (
        "scripts/verify_factory_compliance.sh", "ontology/shapes/gate_lock.shacl.ttl",
        "custom/extra.shacl.ttl", "tests/test_acceptance.py",
    ):
        assert expected in manifest.hashes
    for ignored in (".venv/ignored.shacl.ttl", "__pycache__/ignored.shacl.ttl", "node_modules/ignored.shacl.ttl"):
        assert ignored not in manifest.hashes
    assert manifest.hmac_sha256 is not None

    saved = ImmutableGateLock.save(manifest, tmp_path / "locks" / "gate.json")
    loaded = ImmutableGateLock.load(saved)
    assert loaded == manifest
    assert ImmutableGateLock.verify(repo, loaded, hmac_key=key) == []
    ImmutableGateLock.assert_intact(repo, loaded, hmac_key=key)

    real_manifest = ImmutableGateLock.capture(REPO_ROOT, hmac_key=key)
    assert {"scripts/verify_factory_compliance.sh", "src/darkos/evolve/gate_lock.py", "src/darkos/commands/approve.py"} <= set(real_manifest.hashes)
    assert ImmutableGateLock.verify(REPO_ROOT, real_manifest, hmac_key=key) == []


@pytest.mark.parametrize(
    "tampered_rel",
    [
        "scripts/verify_factory_compliance.sh", "src/darkos/control/test_synth.py",
        "ontology/shapes/gate_lock.shacl.ttl", "tests/test_acceptance.py",
    ],
)
def test_detect_tampered_gate_files(tmp_path: Path, tampered_rel: str) -> None:
    repo = _make_fixture_repo(tmp_path)
    manifest = ImmutableGateLock.capture(repo)
    _write(repo, tampered_rel, "# TAMPERED\n")
    violations = ImmutableGateLock.verify(repo, manifest)
    assert len(violations) == 1
    assert violations[0].path == tampered_rel and violations[0].reason == "sha256_mismatch"
    with pytest.raises(GateLockViolationError, match=tampered_rel):
        ImmutableGateLock.assert_intact(repo, manifest)


def test_detect_deleted_and_unexpected_gate_files(tmp_path: Path) -> None:
    repo = _make_fixture_repo(tmp_path)
    manifest = ImmutableGateLock.capture(repo)
    (repo / "scripts/verify_factory_compliance.sh").unlink()
    violations = ImmutableGateLock.verify(repo, manifest)
    assert [(v.path, v.reason) for v in violations] == [("scripts/verify_factory_compliance.sh", "missing_file")]

    _write(repo, "scripts/verify_factory_compliance.sh", "#!/bin/sh\nexit 0\n")
    _write(repo, "ontology/shapes/sneaky.shacl.ttl", "# injected\n")
    added_violations = ImmutableGateLock.verify(repo, manifest)
    assert any(v.path == "ontology/shapes/sneaky.shacl.ttl" and v.reason == "unexpected_gate_file" for v in added_violations)


def test_detect_forged_manifest_hmac_empty_replay_and_malformed_json(tmp_path: Path) -> None:
    repo = _make_fixture_repo(tmp_path, "repo_a")
    repo_b = _make_fixture_repo(tmp_path, "repo_b")
    key = b"hmac-seal-key"
    manifest = ImmutableGateLock.capture(repo, hmac_key=key)

    # 1. Tampered manifest_sha256 & fail-closed when hmac_key is omitted.
    bad_sha = replace(manifest, manifest_sha256="0" * 64)
    reasons_sha = {v.reason for v in ImmutableGateLock.verify(repo, bad_sha)}
    assert {"manifest_sha256_mismatch", "hmac_key_required"} <= reasons_sha
    assert any(v.reason == "hmac_key_required" for v in ImmutableGateLock.verify(repo, manifest, hmac_key=None))

    # 2. Forged HMAC, stripped HMAC, and altered hashes.
    forged_hmac = replace(manifest, hmac_sha256="f" * 64)
    assert "hmac_mismatch" in {v.reason for v in ImmutableGateLock.verify(repo, forged_hmac, hmac_key=key)}
    stripped = replace(manifest, hmac_sha256=None)
    assert "missing_hmac_seal" in {v.reason for v in ImmutableGateLock.verify(repo, stripped, hmac_key=key)}
    altered_hashes: Dict[str, str] = dict(manifest.hashes)
    altered_hashes["scripts/verify_factory_compliance.sh"] = "a" * 64
    resealed = replace(manifest, hashes=altered_hashes)
    assert {"manifest_sha256_mismatch", "hmac_mismatch", "sha256_mismatch"} <= {
        v.reason for v in ImmutableGateLock.verify(repo, resealed, hmac_key=key)
    }

    # 3. Empty hashes manifest rejected.
    empty_manifest = replace(manifest, hashes={})
    assert "empty_gate_manifest" in {v.reason for v in ImmutableGateLock.verify(repo, empty_manifest, hmac_key=key)}

    # 4. Cross-repo replay rejected (verbatim and with rewritten repo_root).
    assert "repo_root_mismatch" in {v.reason for v in ImmutableGateLock.verify(repo_b, manifest, hmac_key=key)}
    rewritten_root = replace(manifest, repo_root=str(repo_b.resolve()))
    assert {"manifest_sha256_mismatch", "hmac_mismatch"} <= {
        v.reason for v in ImmutableGateLock.verify(repo_b, rewritten_root, hmac_key=key)
    }

    # 5. Malformed hashes / hmac_sha256 in GateLockManifest.from_dict rejected.
    for bad_data in (
        {"hashes": "not-a-dict"},
        {"hashes": {"a.py": 123}},
        {"hashes": {}, "hmac_sha256": 999},
    ):
        with pytest.raises(ValueError):
            GateLockManifest.from_dict(bad_data)


def test_detect_symlink_escape_in_gate_lock_and_guard(tmp_path: Path) -> None:
    repo = _make_fixture_repo(tmp_path)
    manifest = ImmutableGateLock.capture(repo)

    outside = tmp_path / "outside_copy.sh"
    outside.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
    locked_file = repo / "scripts/verify_factory_compliance.sh"
    locked_file.unlink()
    locked_file.symlink_to(outside)

    violations = ImmutableGateLock.verify(repo, manifest)
    assert any(v.path == "scripts/verify_factory_compliance.sh" and v.reason == "symlink_escape" for v in violations)

    alias = repo / "src/darkos/innocent_alias.py"
    alias.symlink_to(repo / "src/darkos/control/test_synth.py")
    outside_link = repo / "src/darkos/outside_alias.py"
    outside_link.symlink_to(outside)

    errors = SelfModificationGuard.validate_proposed_writes(
        repo,
        [
            "src/darkos/feature.py", "src/darkos/innocent_alias.py",
            "src/darkos/outside_alias.py", "../escape.py", "", ".", "src/a\x00b.py",
        ],
    )
    assert len(errors) == 6
    assert any("innocent_alias.py" in e and "test_synth.py" in e for e in errors)
    assert any("outside_alias.py" in e and "escapes repository root" in e for e in errors)


def test_self_target_detection_and_dag_validation(tmp_path: Path) -> None:
    assert SelfModificationGuard.is_self_target(REPO_ROOT) is True
    assert SelfModificationGuard.is_self_target(_make_fixture_repo(tmp_path)) is True

    other = tmp_path / "other_project"
    _write(other, "pyproject.toml", '[project]\nname = "unrelated"\n')
    assert SelfModificationGuard.is_self_target(other) is False

    clean_dag = SimpleNamespace(nodes={"t1": SimpleNamespace(task_id="t1", owned_files={"src/darkos/feature.py"})})
    assert SelfModificationGuard.validate_dag_for_self_mod(clean_dag) == []

    bad_dag = SimpleNamespace(
        nodes={
            "t1": SimpleNamespace(task_id="t1", owned_files={"scripts/verify_factory_compliance.sh"}),
            "t2": SimpleNamespace(task_id="t2", owned_files={"src/darkos/commands/approve.py"}),
            "t3": SimpleNamespace(task_id="t3", owned_files={"src/darkos/control/ship_pipeline.py"}),
            "t4": SimpleNamespace(task_id="t4", owned_files={"", ".", "../escape.py", "src/bad\x00.py"}),
        }
    )
    dag_errors = SelfModificationGuard.validate_dag_for_self_mod(bad_dag)
    assert len(dag_errors) == 7
    assert any("verify_factory_compliance.sh" in e for e in dag_errors)
    assert any("approve.py" in e for e in dag_errors)
    assert any("ship_pipeline.py" in e for e in dag_errors)


def test_git_branch_diff_audit_and_bypass_regressions(tmp_path: Path) -> None:
    repo = _make_fixture_repo(tmp_path)
    _init_git_repo(repo)

    # 1. Clean feature branch passes.
    _git(repo, "checkout", "-b", "feat/clean")
    _write(repo, "src/darkos/feature.py", "VALUE = 2\n")
    _git(repo, "add", "src/darkos/feature.py")
    _git(repo, "commit", "-m", "clean feature")
    res_clean = SelfModificationGuard.audit_branch_diff(repo, "main", "HEAD", merge_base=True)
    assert res_clean.is_self_target is True and res_clean.allowed is True
    assert res_clean.changed_files == ["src/darkos/feature.py"]

    # 2. git mv bypass of compliance script caught via --no-renames --raw -z.
    _git(repo, "checkout", "main")
    _git(repo, "checkout", "-b", "factory/mv-bypass")
    _git(repo, "mv", "scripts/verify_factory_compliance.sh", "src/darkos/old.sh")
    _git(repo, "commit", "-m", "rename compliance script")
    _git(repo, "checkout", "main")
    res_mv = SelfModificationGuard.audit_branch_diff(repo, "main", "factory/mv-bypass")
    assert res_mv.allowed is False
    assert "scripts/verify_factory_compliance.sh" in res_mv.violating_paths

    # 3. Symlinks committed on unmerged factory/* branch caught while main is checked out.
    _git(repo, "checkout", "-b", "factory/symlink-gate", "main")
    (repo / "src/darkos/gate_link.sh").symlink_to("../../scripts/verify_factory_compliance.sh")
    (repo / "src/darkos/abs_link").symlink_to("/etc/passwd")
    _git(repo, "add", "src/darkos/gate_link.sh", "src/darkos/abs_link")
    _git(repo, "commit", "-m", "commit evil symlinks")
    _git(repo, "checkout", "main")
    assert not (repo / "src/darkos/gate_link.sh").exists()
    res_sym = SelfModificationGuard.audit_branch_diff(repo, "main", "factory/symlink-gate")
    assert res_sym.allowed is False
    assert {"src/darkos/gate_link.sh", "src/darkos/abs_link"} <= set(res_sym.violating_paths)

    # 4. Non-ASCII .shacl.ttl path caught without C-quoting bypass.
    _git(repo, "checkout", "-b", "factory/unicode-shacl", "main")
    non_ascii = "ontology/café_policy.shacl.ttl"
    _write(repo, non_ascii, "@prefix sh: <http://www.w3.org/ns/shacl#> .\n")
    _git(repo, "add", non_ascii)
    _git(repo, "commit", "-m", "add non-ascii shacl")
    _git(repo, "checkout", "main")
    res_uni = SelfModificationGuard.audit_branch_diff(repo, "main", "factory/unicode-shacl")
    assert res_uni.allowed is False
    assert non_ascii in res_uni.violating_paths

    # 5. Modifying test file or gate enforcer fails closed.
    _git(repo, "checkout", "-b", "factory/tamper-enforcer", "main")
    _write(repo, "src/darkos/commands/approve.py", "# weakened approve\n")
    _git(repo, "add", "src/darkos/commands/approve.py")
    _git(repo, "commit", "-m", "weaken approve")
    _git(repo, "checkout", "main")
    res_enf = SelfModificationGuard.audit_branch_diff(repo, "main", "factory/tamper-enforcer")
    assert res_enf.allowed is False
    assert res_enf.violating_paths == ["src/darkos/commands/approve.py"]

    # 6. Invalid ref / option injection / range injection fails closed.
    for bad_ref in ("nonexistent-ref", "--stat", "main..HEAD"):
        res_bad = SelfModificationGuard.audit_branch_diff(repo, bad_ref, "HEAD")
        assert res_bad.allowed is False and res_bad.reasons
