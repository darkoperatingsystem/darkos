"""Unit tests for Phase 68.3b Standards & Skill/Tool-Registry Evolution."""

from __future__ import annotations

import hashlib, json, os
from pathlib import Path
from typing import Dict
import pytest

from darkos.evolve.models import TelemetrySummary
from darkos.evolve.standards_evolver import EVOLUTION_PROPOSALS_DIR, StandardsEvolver


def _make_summary(**overrides) -> TelemetrySummary:
    defaults = dict(
        total_runs=5, passed_runs=5, failed_runs=0, pass_rate=1.0, avg_duration_seconds=12.0,
        total_tokens_used=5000, avg_tokens_per_run=1000.0, total_llm_calls=10, budget_halts=0,
        budget_halt_types={}, conflict_hotspots={}, recurring_failures={}, avg_ambiguity_score=0.1,
    )
    defaults.update(overrides)
    return TelemetrySummary(**defaults)


def _seed_standards(repo: Path) -> Dict[str, str]:
    std_dir = repo / "standards"
    std_dir.mkdir(parents=True, exist_ok=True)
    files = {
        "01_SPEC_DRIVEN_DEVELOPMENT.md": "# Standard 01: Spec Driven Development\n**Status:** MANDATORY\n",
        "16_CONTEXT_INDEXING_AND_PREDICTABILITY.md": "# Standard 16: Context Indexing\n**Status:** MANDATORY\n",
        "33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md": "# Standard 33: Modularity\n**Status:** MANDATORY\n",
        "38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md": "# Standard 38: Entropy\n**Status:** MANDATORY\n",
    }
    hashes: Dict[str, str] = {}
    for name, body in files.items():
        (std_dir / name).write_text(body, encoding="utf-8")
        hashes[name] = hashlib.sha256(body.encode("utf-8")).hexdigest()
    return hashes


def _seed_caps_and_skills(repo: Path) -> None:
    docs_dir = repo / "docs"
    docs_dir.mkdir(parents=True, exist_ok=True)
    caps = {
        "capabilities": [
            {
                "id": "CAP-ALPHA", "name": "Alpha Runner", "category": "Execution", "status": "OPERATIONAL",
                "entrypoints": {"cli": "darkos alpha run"}, "verification_command": "pytest test/test_alpha.py",
            },
            {
                "id": "CAP-BETA", "name": "Beta Preview", "category": "Experimental",
                "status": "PLANNED", "entrypoints": {"cli": "darkos beta"},
            },
        ]
    }
    (docs_dir / "capabilities.json").write_text(json.dumps(caps), encoding="utf-8")

    valid_skill = repo / "skills" / "alpha-skill" / "SKILL.md"
    valid_skill.parent.mkdir(parents=True, exist_ok=True)
    valid_skill.write_text(
        "---\nname: alpha-skill\ndescription: Automates alpha verification workflows\ncategory: QA\n---\n\n"
        "# Alpha Skill\nRun `darkos alpha run` and validate all outputs.\n",
        encoding="utf-8",
    )
    invalid_skill = repo / "skills" / "broken-skill" / "SKILL.md"
    invalid_skill.parent.mkdir(parents=True, exist_ok=True)
    invalid_skill.write_text("Missing YAML frontmatter entirely.\n", encoding="utf-8")


def test_harvest_handles_empty_and_missing_dirs(tmp_path: Path) -> None:
    evolver = StandardsEvolver()
    assert evolver.harvest_lessons(tmp_path) == []

    summary = _make_summary(
        total_runs=4, passed_runs=2, failed_runs=2, pass_rate=0.5,
        budget_halts=2, conflict_hotspots={"src/shared.py": 3},
    )
    proposals = evolver.harvest_lessons(tmp_path, summary=summary)
    amendments = {p.proposal_id: p for p in proposals if p.kind == "standard_amendment"}
    assert set(amendments) == {"std33_modularity_hotspots", "std16_bounded_work_budget", "std01_preflight_ambiguity"}
    assert amendments["std33_modularity_hotspots"].target_path == (
        "planning/evolution_proposals/standard_amendment_modularity.md"
    )


def test_harvest_telemetry_thresholds_and_standard_targets(tmp_path: Path) -> None:
    _seed_standards(tmp_path)
    evolver = StandardsEvolver()

    benign = _make_summary(
        total_runs=2, passed_runs=1, failed_runs=1, pass_rate=0.50,
        budget_halts=1, conflict_hotspots={"src/one_hit.py": 1},
    )
    assert evolver.harvest_lessons(tmp_path, summary=benign) == []
    assert evolver.harvest_lessons(tmp_path, summary=_make_summary(total_runs=5, passed_runs=4, failed_runs=1, pass_rate=0.70)) == []

    failing = _make_summary(
        total_runs=5, passed_runs=3, failed_runs=2, pass_rate=0.60, budget_halts=3,
        budget_halt_types={"tokens": 2, "calls": 1}, conflict_hotspots={"src/hot.py": 4, "src/cold.py": 1},
    )
    proposals = {p.proposal_id: p for p in evolver.harvest_lessons(tmp_path, summary=failing)}
    assert proposals["std33_modularity_hotspots"].target_path == "standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md"
    assert proposals["std33_modularity_hotspots"].metadata["related_target"] == "standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md"
    assert proposals["std33_modularity_hotspots"].metadata["hotspots"] == {"src/hot.py": 4}
    assert proposals["std16_bounded_work_budget"].target_path == "standards/16_CONTEXT_INDEXING_AND_PREDICTABILITY.md"
    assert proposals["std01_preflight_ambiguity"].target_path == "standards/01_SPEC_DRIVEN_DEVELOPMENT.md"


def test_harvest_capabilities_skills_and_idempotent_patch_merge(tmp_path: Path) -> None:
    _seed_caps_and_skills(tmp_path)
    evolver = StandardsEvolver()

    proposals = evolver.harvest_lessons(tmp_path)
    seeds = [p for p in proposals if p.kind == "skill_seed"]
    by_name = {p.metadata["name"]: p for p in seeds}
    assert set(by_name) == {"Alpha Runner", "alpha-skill"}
    assert by_name["Alpha Runner"].metadata == {
        "name": "Alpha Runner", "command": "darkos alpha run", "category": "Execution",
        "verification_command": "pytest test/test_alpha.py", "capability_id": "CAP-ALPHA",
    }
    assert by_name["alpha-skill"].metadata["command"] == "darkos skill show alpha-skill"
    assert by_name["alpha-skill"].metadata["verification_command"] == "darkos skill validate alpha-skill"

    # Run 1 -> Run 2 -> Run 3: idempotent merge, zero destructive oscillation / truncation
    res1 = evolver.export_skill_registry_patch(tmp_path, proposals, apply_external=False)
    assert res1["entries_count"] == 2
    assert evolver.harvest_lessons(tmp_path) == []
    res2 = evolver.export_skill_registry_patch(tmp_path, [], apply_external=False)
    assert res2["entries_count"] == 2
    staged = json.loads(Path(res2["staged_path"]).read_text(encoding="utf-8"))
    assert sorted(staged["evolved_tools"]) == ["Alpha Runner", "alpha-skill"]
    assert [e["name"] for e in staged["entries"]] == ["Alpha Runner", "alpha-skill"]
    assert evolver.harvest_lessons(tmp_path) == []


def test_stage_proposals_deterministic_and_never_mutates_standards(tmp_path: Path) -> None:
    before_hashes = _seed_standards(tmp_path)
    _seed_caps_and_skills(tmp_path)
    evolver = StandardsEvolver()

    summary = _make_summary(
        total_runs=4, passed_runs=2, failed_runs=2, pass_rate=0.50,
        budget_halts=2, conflict_hotspots={"src/hot.py": 2},
    )
    proposals = evolver.harvest_lessons(tmp_path, summary=summary)
    written_a = evolver.stage_proposals(tmp_path, proposals)
    snap_a = {p.name: p.read_text(encoding="utf-8") for p in written_a}
    written_b = evolver.stage_proposals(tmp_path, list(reversed(proposals)))
    assert snap_a == {p.name: p.read_text(encoding="utf-8") for p in written_b}

    out_dir = tmp_path / EVOLUTION_PROPOSALS_DIR
    assert len(json.loads((out_dir / "standards_proposals.json").read_text(encoding="utf-8"))) == len(proposals)
    assert sorted(p.name for p in out_dir.glob("proposal_*.md")) == [
        "proposal_std01_preflight_ambiguity.md",
        "proposal_std16_bounded_work_budget.md",
        "proposal_std33_modularity_hotspots.md",
    ]
    md_text = (out_dir / "proposal_std33_modularity_hotspots.md").read_text(encoding="utf-8")
    assert "## Rationale" in md_text and "## Provenance" in md_text and "src/hot.py" in md_text

    std_dir = tmp_path / "standards"
    assert {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(std_dir.iterdir())} == before_hashes


def test_export_skill_registry_patch_crma_symlink_and_atomic_mode(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, ext_root = tmp_path / "repo", tmp_path / "ext_swe_skills"
    _seed_caps_and_skills(repo)
    evolver = StandardsEvolver()
    proposals = evolver.harvest_lessons(repo)

    seed_path = ext_root / "docs" / "tool-registry.seed.json"
    seed_path.parent.mkdir(parents=True, exist_ok=True)
    original_seed = {
        "version": "2.0", "tools": {"existing_cli": {"command": "existing"}},
        "evolved_tools": {"Alpha Runner": {"name": "Alpha Runner", "command": "custom-preserved"}},
    }
    seed_path.write_text(json.dumps(original_seed, indent=2) + "\n", encoding="utf-8")
    os.chmod(seed_path, 0o644)
    before_bytes = seed_path.read_bytes()

    # CRMA default apply_external=False never mutates external seed
    res_local = evolver.export_skill_registry_patch(repo, proposals, apply_external=False, env={"SWE_SKILLS_ROOT": str(ext_root)})
    assert res_local["applied_external"] is False and res_local["entries_count"] == 2
    assert seed_path.read_bytes() == before_bytes

    # Missing env or missing seed rejected cleanly
    assert evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={})["applied_external"] is False
    res_missing = evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={"SWE_SKILLS_ROOT": str(tmp_path / "missing")})
    assert res_missing["applied_external"] is False and "not found" in res_missing["reason"].lower()

    # Reject direct symlink and symlinked parent dir
    outside = tmp_path / "outside.json"
    outside.write_text("{}\n", encoding="utf-8")
    sym_root = tmp_path / "sym_ext"
    (sym_root / "docs").mkdir(parents=True)
    (sym_root / "docs" / "tool-registry.seed.json").symlink_to(outside)
    res_sym = evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={"SWE_SKILLS_ROOT": str(sym_root)})
    assert res_sym["applied_external"] is False and "symlink" in res_sym["reason"].lower()
    assert outside.read_text(encoding="utf-8") == "{}\n"

    sym_dir_root = tmp_path / "sym_dir_ext"
    sym_dir_root.mkdir()
    outside_dir = tmp_path / "outside_docs"
    outside_dir.mkdir()
    (outside_dir / "tool-registry.seed.json").write_text("{}\n", encoding="utf-8")
    (sym_dir_root / "docs").symlink_to(outside_dir)
    res_sym_dir = evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={"SWE_SKILLS_ROOT": str(sym_dir_root)})
    assert res_sym_dir["applied_external"] is False and "symlink" in res_sym_dir["reason"].lower()

    # Simulate OSError during external atomic replace -> temp cleaned & original untouched
    orig_replace = os.replace
    def _fail_ext(src: Path, dst: Path) -> None:
        if Path(dst) == seed_path:
            raise OSError("disk full")
        orig_replace(src, dst)

    monkeypatch.setattr(os, "replace", _fail_ext)
    res_err = evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={"SWE_SKILLS_ROOT": str(ext_root)})
    assert res_err["applied_external"] is False and "disk full" in res_err["reason"]
    assert seed_path.read_bytes() == before_bytes
    assert list(seed_path.parent.glob(".*.tmp")) == []

    # Valid external merge preserves mode (0o644), existing custom entry, and sorted keys
    monkeypatch.undo()
    res_applied = evolver.export_skill_registry_patch(repo, proposals, apply_external=True, env={"SWE_SKILLS_ROOT": str(ext_root)})
    assert res_applied["applied_external"] is True and (seed_path.stat().st_mode & 0o777) == 0o644
    merged = json.loads(seed_path.read_text(encoding="utf-8"))
    assert merged["version"] == "2.0" and merged["tools"] == {"existing_cli": {"command": "existing"}}
    assert merged["evolved_tools"]["Alpha Runner"]["command"] == "custom-preserved"
    assert merged["evolved_tools"]["alpha-skill"]["command"] == "darkos skill show alpha-skill"
    assert list(merged["evolved_tools"]) == sorted(merged["evolved_tools"])


def test_module_invariants_and_readonly_darkos_harvest() -> None:
    module_path = Path(__file__).resolve().parent.parent / "src" / "darkos" / "evolve" / "standards_evolver.py"
    source = module_path.read_text(encoding="utf-8")
    assert len(source.splitlines()) <= 250
    assert "except Exception" not in source
    for forbidden in ("darkos.commands", "darkos.cli", "darkos.daemon"):
        assert forbidden not in source

    repo_root = Path(__file__).resolve().parent.parent
    proposals = StandardsEvolver().harvest_lessons(repo_root)
    assert any(p.kind == "skill_seed" for p in proposals)
