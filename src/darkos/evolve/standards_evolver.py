"""Phase 68.3b: Standards & Skill/Tool-Registry Evolution engine (Standard 18 & CRMA compliant)."""

from __future__ import annotations

import json, os, re, tempfile
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Set, Union

from darkos.evolve.models import EvolutionProposal, TelemetrySummary
from darkos.skills.validator import SkillValidator
from darkos.standards_registry import FactoryStandard, StandardsRegistry

EVOLUTION_PROPOSALS_DIR = Path("planning/evolution_proposals")
_IGNORED_DIRS = frozenset({".git", "node_modules", ".venv", "venv", "__pycache__"})
_SLUG_RE = re.compile(r"[^a-z0-9]+")
_PATCH_REL = str(EVOLUTION_PROPOSALS_DIR / "swe_skills_registry_patch.json")


def _slugify(value: str) -> str:
    return _SLUG_RE.sub("_", value.strip().lower()).strip("_") or "item"


def _std_target(std_by_num: Mapping[int, FactoryStandard], number: int, slug: str) -> str:
    std = std_by_num.get(number)
    return f"standards/{std.file_name}" if std else f"planning/evolution_proposals/standard_amendment_{slug}.md"


def _read_json_dict(path: Path) -> Optional[Dict[str, Any]]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, json.JSONDecodeError):
        return None


def _atomic_write_text(target: Path, content: str) -> None:
    """Writes text atomically via temp file in target.parent, preserving existing file mode."""
    orig_mode = (target.stat().st_mode & 0o777) if target.exists() else 0o644
    tmp_path: Optional[Path] = None
    try:
        fd, raw_tmp = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.", suffix=".tmp")
        tmp_path = Path(raw_tmp)
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content); handle.flush(); os.fsync(handle.fileno())
        os.chmod(tmp_path, orig_mode)
        os.replace(tmp_path, target)
        tmp_path = None
    finally:
        if tmp_path is not None and tmp_path.exists():
            tmp_path.unlink()


def _validate_external_seed_path(swe_root: Path, ext_seed: Path) -> Optional[str]:
    """Rejects symlinks and any path component escaping swe_root.resolve()."""
    cur = swe_root
    for part in ext_seed.relative_to(swe_root).parts:
        cur = cur / part
        if cur.is_symlink():
            return f"Refusing to write through symlink: {cur}"
    if not ext_seed.is_file():
        return f"External tool-registry seed not found: {ext_seed}"
    rroot = swe_root.resolve()
    if not (ext_seed.resolve().is_relative_to(rroot) and ext_seed.parent.resolve().is_relative_to(rroot)):
        return f"External seed path escapes SWE_SKILLS_ROOT: {ext_seed}"
    return None


def _load_existing_seed_names(repo: Path) -> Set[str]:
    names: Set[str] = set()
    for path in (repo / _PATCH_REL, repo / "docs" / "tool-registry.seed.json"):
        data = _read_json_dict(path) if path.is_file() else None
        for key in ("evolved_tools", "tools", "assimilated_tools", "entries") if data else ():
            block = data.get(key)
            if isinstance(block, dict):
                names.update(str(k) for k in block)
                names.update(str(v[f]) for v in block.values() if isinstance(v, dict) for f in ("name", "capability_id") if v.get(f))
            elif isinstance(block, list):
                names.update(str(v["name"]) for v in block if isinstance(v, dict) and v.get("name"))
    return names


def _render_amendment_md(proposal: EvolutionProposal) -> str:
    prov = "\n".join(f"- `{item}`" for item in proposal.provenance) or "- `none`"
    return (
        f"# {proposal.title}\n\n- **Proposal ID:** `{proposal.proposal_id}`\n"
        f"- **Target Path:** `{proposal.target_path}`\n"
        f"- **Status:** `{proposal.status}` (Standard 18 review required; `standards/` untouched)\n\n"
        f"## Rationale\n\n{proposal.rationale}\n\n## Provenance\n\n{prov}\n\n"
        f"## Proposed Additive Section\n\n{proposal.content.strip()}\n"
    )


def _seed_proposal(pid: str, title: str, meta: Dict[str, Any], rationale: str, prov: str) -> EvolutionProposal:
    return EvolutionProposal(
        proposal_id=pid, kind="skill_seed", title=title, target_path=_PATCH_REL,
        content=json.dumps(meta, indent=2, sort_keys=True), rationale=rationale, provenance=[prov], metadata=meta,
    )


class StandardsEvolver:
    """Synthesizes reviewable standard amendments and skill-registry seed patches."""

    def harvest_lessons(self, repo_path: Union[Path, str], summary: Optional[TelemetrySummary] = None) -> List[EvolutionProposal]:
        repo = Path(repo_path)
        standards_dir = repo / "standards"
        std_by_num = {s.number: s for s in (StandardsRegistry.load_standards(standards_dir) if standards_dir.is_dir() else ())}
        return (self._from_summary(summary, std_by_num) if summary is not None else []) + self._from_capabilities(repo)

    def _from_summary(self, summary: TelemetrySummary, std_by_num: Mapping[int, FactoryStandard]) -> List[EvolutionProposal]:
        proposals: List[EvolutionProposal] = []
        hotspots = sorted(((p, c) for p, c in summary.conflict_hotspots.items() if c >= 2), key=lambda kv: (-kv[1], kv[0]))
        if hotspots:
            bullets = "\n".join(f"- `{p}` ({c} merge conflicts)" for p, c in hotspots)
            std38_ref = _std_target(std_by_num, 38, "entropy")
            proposals.append(EvolutionProposal(
                proposal_id="std33_modularity_hotspots", kind="standard_amendment",
                title="Standard 33/38 Additive Amendment: Conflict-Hotspot Modularity & Entropy Mitigation",
                target_path=_std_target(std_by_num, 33, "modularity"),
                content=f"### Additive Guidance: Conflict-Hotspot Decomposition (Standard 33 & Standard 38)\n\nCompanion reference: `{std38_ref}`.\n\nRecurring merge conflicts:\n{bullets}\n\nDecompose hotspot modules into orthogonal files with exclusive worker ownership.",
                rationale=f"Observed {len(hotspots)} merge-conflict hotspot(s) with >= 2 conflicts.",
                provenance=["telemetry:conflict_hotspots", *(f"hotspot:{p}={c}" for p, c in hotspots)],
                metadata={"standard_number": 33, "related_standards": [38], "related_target": std38_ref, "hotspots": dict(hotspots)},
            ))
        if summary.budget_halts >= 2:
            halt_types = dict(sorted(summary.budget_halt_types.items()))
            desc = ", ".join(f"{k}={v}" for k, v in halt_types.items()) or "unspecified"
            proposals.append(EvolutionProposal(
                proposal_id="std16_bounded_work_budget", kind="standard_amendment",
                title="Standard 16 Additive Amendment: Context Conservation & Token-Budget Guardrails",
                target_path=_std_target(std_by_num, 16, "budget"),
                content=f"### Additive Guidance: Context Indexing & Bounded Token Budgets (Standard 16)\n\nObserved {summary.budget_halts} budget halts (types: {desc}; avg tokens/run: {summary.avg_tokens_per_run:.1f}).\n\nEnforce bounded per-slice context/token budgets and checkpoint before 80% usage.",
                rationale=f"Telemetry recorded {summary.budget_halts} recurring budget halts.",
                provenance=["telemetry:budget_halts", f"budget_halts:{summary.budget_halts}"],
                metadata={"standard_number": 16, "budget_halts": summary.budget_halts, "budget_halt_types": halt_types},
            ))
        if summary.total_runs >= 3 and summary.pass_rate < 0.70:
            proposals.append(EvolutionProposal(
                proposal_id="std01_preflight_ambiguity", kind="standard_amendment",
                title="Standard 01 Additive Amendment: Pre-Flight Verification & Ambiguity Tightening",
                target_path=_std_target(std_by_num, 1, "preflight"),
                content=f"### Additive Guidance: Pre-Flight Ambiguity Gate (Standard 01)\n\nPass rate dropped to {summary.pass_rate:.2%} across {summary.total_runs} runs ({summary.failed_runs} failed).\n\nTighten pre-flight specification ambiguity scoring and executable acceptance gates.",
                rationale=f"Pass rate {summary.pass_rate:.2%} (< 70%) over {summary.total_runs} runs.",
                provenance=["telemetry:pass_rate", f"pass_rate:{summary.pass_rate:.4f}", f"total_runs:{summary.total_runs}"],
                metadata={"standard_number": 1, "total_runs": summary.total_runs, "failed_runs": summary.failed_runs, "pass_rate": round(summary.pass_rate, 4)},
            ))
        return proposals

    def _from_capabilities(self, repo: Path) -> List[EvolutionProposal]:
        proposals, seen = [], _load_existing_seed_names(repo)
        cap_data = _read_json_dict(repo / "docs" / "capabilities.json")
        caps = cap_data.get("capabilities", []) if cap_data else []
        for cap in sorted((c for c in caps if isinstance(c, dict)), key=lambda c: (str(c.get("id", "")), str(c.get("name", "")))):
            if str(cap.get("status", "")).upper() != "OPERATIONAL":
                continue
            cap_id, name = str(cap.get("id", "")).strip(), str(cap.get("name", "")).strip()
            name = name or cap_id
            if not name or name in seen or (cap_id and cap_id in seen):
                continue
            seen.update(x for x in (name, cap_id) if x)
            ep = cap.get("entrypoints") if isinstance(cap.get("entrypoints"), dict) else {}
            cmd = str(ep.get("cli") or ep.get("script") or ep.get("api") or cap.get("command") or "").strip()
            meta: Dict[str, Any] = {"name": name, "command": cmd, "category": str(cap.get("category") or "general").strip(), "verification_command": str(cap.get("verification_command") or "").strip()}
            if cap_id:
                meta["capability_id"] = cap_id
            proposals.append(_seed_proposal(f"skill_seed_cap_{_slugify(cap_id or name)}", f"Register operational capability: {name}", meta, "Operational capability not yet in staged tool-registry seed.", "docs/capabilities.json"))

        skills_dir = repo / "skills"
        if skills_dir.is_dir():
            for skill_md in sorted(skills_dir.rglob("SKILL.md")):
                if any(part in _IGNORED_DIRS for part in skill_md.parts):
                    continue
                try:
                    text = skill_md.read_text(encoding="utf-8")
                except (OSError, UnicodeDecodeError):
                    continue
                fm, _ = SkillValidator.parse_frontmatter(text)
                name = (fm.get("name") or skill_md.parent.name).strip()
                if not name or name in seen or not SkillValidator.validate_content(text, expected_name=skill_md.parent.name).is_valid:
                    continue
                seen.add(name)
                rel = skill_md.relative_to(repo).as_posix()
                meta = {"name": name, "command": (fm.get("command") or f"darkos skill show {name}").strip(), "category": (fm.get("category") or "skill").strip(), "verification_command": (fm.get("verification_command") or f"darkos skill validate {name}").strip()}
                proposals.append(_seed_proposal(f"skill_seed_skill_{_slugify(name)}", f"Register local skill: {name}", meta, f"Local skill in {rel} not yet in staged tool-registry seed.", rel))
        return proposals

    def stage_proposals(self, repo_path: Union[Path, str], proposals: List[EvolutionProposal]) -> List[Path]:
        out_dir = Path(repo_path) / EVOLUTION_PROPOSALS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        ordered = sorted(proposals, key=lambda p: (p.kind, p.proposal_id))
        json_path = out_dir / "standards_proposals.json"
        json_path.write_text(json.dumps([p.to_dict() for p in ordered], indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written = [json_path]
        for proposal in ordered:
            if proposal.kind == "standard_amendment":
                md_path = out_dir / f"proposal_{_slugify(proposal.proposal_id)}.md"
                md_path.write_text(_render_amendment_md(proposal), encoding="utf-8")
                written.append(md_path)
        return written

    def export_skill_registry_patch(
        self, repo_path: Union[Path, str], proposals: List[EvolutionProposal],
        apply_external: bool = False, env: Optional[Mapping[str, str]] = None,
    ) -> Dict[str, Any]:
        out_dir = Path(repo_path) / EVOLUTION_PROPOSALS_DIR
        out_dir.mkdir(parents=True, exist_ok=True)
        staged_path = out_dir / "swe_skills_registry_patch.json"
        evolved: Dict[str, Dict[str, Any]] = {}
        existing = _read_json_dict(staged_path) if staged_path.is_file() else None
        if existing:
            if isinstance(existing.get("evolved_tools"), dict):
                evolved.update({str(k): dict(v) for k, v in existing["evolved_tools"].items() if isinstance(v, dict)})
            for item in existing.get("entries") if isinstance(existing.get("entries"), list) else ():
                if isinstance(item, dict) and item.get("name"):
                    evolved.setdefault(str(item["name"]), dict(item))
        for p in sorted((x for x in proposals if x.kind == "skill_seed"), key=lambda x: (str(x.metadata.get("name", x.proposal_id)), x.proposal_id)):
            m, name = p.metadata, str(p.metadata.get("name") or p.proposal_id).strip()
            entry: Dict[str, Any] = {"name": name, "command": str(m.get("command", "")), "category": str(m.get("category", "general")), "verification_command": str(m.get("verification_command", "")), "proposal_id": p.proposal_id, "provenance": list(p.provenance)}
            if m.get("capability_id"):
                entry["capability_id"] = str(m["capability_id"])
            evolved[name] = entry
        ordered = dict(sorted(evolved.items()))
        payload = {"schema_version": "1.0", "evolved_tools": ordered, "entries": [ordered[k] for k in ordered]}
        _atomic_write_text(staged_path, json.dumps(payload, indent=2, sort_keys=True) + "\n")
        res: Dict[str, Any] = {"staged_path": str(staged_path), "entries_count": len(ordered), "applied_external": False, "external_path": None, "reason": "Staged locally only (apply_external=False; CRMA default)."}
        if not apply_external:
            return res
        swe_root_str = str((os.environ if env is None else env).get("SWE_SKILLS_ROOT", "")).strip()
        if not swe_root_str:
            return {**res, "reason": "SWE_SKILLS_ROOT environment variable is not set."}
        swe_root = Path(swe_root_str)
        ext_seed = swe_root / "docs" / "tool-registry.seed.json"
        res["external_path"] = str(ext_seed)
        if (path_err := _validate_external_seed_path(swe_root, ext_seed)):
            return {**res, "reason": path_err}
        seed_data = _read_json_dict(ext_seed)
        if seed_data is None or (seed_data.get("evolved_tools") is not None and not isinstance(seed_data.get("evolved_tools"), dict)):
            return {**res, "reason": f"External tool-registry seed is unreadable or invalid JSON: {ext_seed}"}
        merged: Dict[str, Any] = dict(seed_data.get("evolved_tools") or {})
        for k, v in ordered.items():
            merged.setdefault(k, v)
        seed_data["evolved_tools"] = dict(sorted(merged.items()))
        try:
            _atomic_write_text(ext_seed, json.dumps(seed_data, indent=2, sort_keys=True) + "\n")
        except OSError as exc:
            return {**res, "reason": f"Failed writing external seed: {exc}"}
        return {**res, "applied_external": True, "reason": f"Merged {len(ordered)} evolved tool entries into {ext_seed}."}
