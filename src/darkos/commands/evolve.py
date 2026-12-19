"""Meta-Meta Factory Self-Evolution & Governance CLI (`darkos evolve`)."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from .base import BaseCommand
from ..evolve import (
    ImmutableGateLock,
    OntologyEvolver,
    PolicyAdapter,
    SelfModificationGuard,
    StandardsEvolver,
    TelemetryMiner,
)

_ACTIONS = ("telemetry", "adapt", "ontology", "standards", "lock", "audit-selfmod")


def _resolve_repo(args: argparse.Namespace, orch: Optional[Any]) -> Path:
    raw = getattr(args, "repo", ".")
    if raw and raw != ".":
        return Path(raw).expanduser().resolve()
    target = getattr(orch, "target_dir", None) if orch else None
    return Path(target).expanduser().resolve() if target else Path(".").resolve()


def _emit(payload: Dict[str, Any], as_json: bool, lines: List[str]) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, sort_keys=True, default=str))
    else:
        for line in lines:
            print(line)


def _add_common(parser: argparse.ArgumentParser) -> argparse.ArgumentParser:
    parser.add_argument("--repo", default=".", help="Target repository path (default: .)")
    parser.add_argument("--json", action="store_true", help="Output as JSON")
    return parser


class EvolveCommand(BaseCommand):
    """Telemetry adaptation, ontology/standards evolution, and immutable gate lock."""

    @property
    def name(self) -> str:
        return "evolve"

    @property
    def aliases(self) -> List[str]:
        return ["meta", "selfmod"]

    @property
    def help(self) -> str:
        return "Meta-Meta factory self-evolution: telemetry adaptation, ontology/standards evolution, and immutable gate lock"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        sub = parser.add_subparsers(dest="evolve_action", help="Self-evolution action")

        _add_common(sub.add_parser("telemetry", help="Summarize factory run telemetry"))

        p_adapt = _add_common(sub.add_parser("adapt", help="Propose bounded adaptive policy from telemetry"))
        p_adapt.add_argument("--write", action="store_true", help="Persist planning/adaptive_policy.json")

        p_onto = _add_common(sub.add_parser("ontology", help="Extract, stage, or apply DSF-O ontology proposals"))
        p_onto.add_argument("--product-repo", action="append", default=[], help="Product repo to mine (repeatable)")
        p_onto.add_argument("--dsfo", default=None, help="Path to Tier 3 DSF-O Turtle file")
        p_onto.add_argument("--min-occurrences", type=int, default=1, help="Minimum repo occurrences (default: 1)")
        p_onto.add_argument("--stage", action="store_true", help="Write staged proposals under planning/evolution_proposals/")
        p_onto.add_argument("--apply", action="store_true", help="Validate and apply proposals to DSF-O")

        p_std = _add_common(sub.add_parser("standards", help="Harvest standards amendments and skill registry seeds"))
        p_std.add_argument("--stage", action="store_true", help="Write staged proposals under planning/evolution_proposals/")
        p_std.add_argument("--export-skills", action="store_true", help="Export staged skill-registry patch JSON")
        p_std.add_argument("--apply-external", action="store_true", help="Opt-in CRMA external registry patch")

        p_lock = _add_common(sub.add_parser("lock", help="Capture or verify cryptographic immutable gate lock"))
        p_lock.add_argument("--output", default=None, help="Save captured lock manifest JSON to path")
        p_lock.add_argument("--verify", default=None, help="Verify repo against saved lock manifest JSON")
        p_lock.add_argument("--hmac-key-env", default=None, help="Env var holding HMAC secret for seal/verify")

        p_audit = _add_common(sub.add_parser("audit-selfmod", help="Audit git branch diff against immutable gate rules"))
        p_audit.add_argument("--base", default="main", help="Base git ref (default: main)")
        p_audit.add_argument("--target", default="HEAD", help="Target git ref (default: HEAD)")
        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "evolve_action", None)
        if action not in _ACTIONS:
            print(f"usage: darkos evolve {{{','.join(_ACTIONS)}}} ...")
            return 2
        repo = _resolve_repo(args, orch)
        as_json = bool(getattr(args, "json", False))
        dispatch = {
            "telemetry": self._run_telemetry,
            "adapt": self._run_adapt,
            "ontology": self._run_ontology,
            "standards": self._run_standards,
            "lock": self._run_lock,
            "audit-selfmod": self._run_audit_selfmod,
        }
        return dispatch[action](repo, args, as_json)

    def _run_telemetry(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        summary = TelemetryMiner.summarize(repo)
        lines = [
            f"Telemetry ({repo}): runs={summary.total_runs} passed={summary.passed_runs} "
            f"failed={summary.failed_runs} pass_rate={summary.pass_rate:.2%}",
            f"  tokens={summary.total_tokens_used} avg_tokens={summary.avg_tokens_per_run:.1f} "
            f"budget_halts={summary.budget_halts} hotspots={len(summary.conflict_hotspots)}",
        ]
        _emit({"repo": str(repo), **summary.to_dict()}, as_json, lines)
        return 0

    def _run_adapt(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        summary = TelemetryMiner.summarize(repo)
        policy = PolicyAdapter.propose_policy(summary, current=PolicyAdapter.load_policy(repo))
        saved = PolicyAdapter.save_policy(repo, policy) if args.write else None
        payload = {
            "repo": str(repo), "written": bool(args.write), "policy_path": str(saved) if saved else None,
            "summary": summary.to_dict(), "policy": policy.to_dict(),
        }
        lines = [
            f"AdaptivePolicy: ambiguity={policy.ambiguity_threshold:.2f} concurrency={policy.max_wave_concurrency} "
            f"target_loc={policy.target_module_loc} retries={policy.max_worker_retries} floor={policy.default_complexity_floor}",
            *(f"  - {item}" for item in policy.rationale),
        ]
        if saved:
            lines.append(f"Saved policy to {saved}")
        _emit(payload, as_json, lines)
        return 0

    def _run_ontology(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        raw_dsfo = Path(args.dsfo).expanduser() if args.dsfo else (repo / "ontology" / "tier3_dsf_o.ttl")
        dsfo_path = raw_dsfo.resolve()
        if args.apply and not dsfo_path.is_relative_to(repo.resolve()):
            err = f"Refusing --apply outside target repo (CRMA): {dsfo_path}"
            _emit({"repo": str(repo), "dsfo_path": str(dsfo_path), "error": err}, as_json, [f"Error: {err}"])
            return 1
        if not dsfo_path.is_file():
            err = f"DSF-O file not found: {dsfo_path}"
            _emit({"repo": str(repo), "dsfo_path": str(dsfo_path), "error": err}, as_json, [f"Error: {err}"])
            return 1

        product_repos = [Path(p).expanduser().resolve() for p in args.product_repo] if args.product_repo else [repo]
        evolver = OntologyEvolver()
        proposals = evolver.extract_product_lessons(product_repos, dsfo_path, min_occurrences=args.min_occurrences)
        staged = evolver.stage_proposals(repo, proposals) if args.stage else None
        applied_ids, apply_errors, final_proposals = [], [], list(proposals)
        if args.apply:
            final_proposals = []
            for proposal in proposals:
                try:
                    updated = evolver.apply_proposal(dsfo_path, proposal)
                    applied_ids.append(updated.proposal_id)
                    final_proposals.append(updated)
                except (ValueError, OSError) as exc:
                    apply_errors.append(f"{proposal.proposal_id}: {exc}")
                    final_proposals.append(proposal)

        payload = {
            "repo": str(repo), "dsfo_path": str(dsfo_path), "count": len(final_proposals),
            "proposals": [p.to_dict() for p in final_proposals],
            "staged_path": str(staged) if staged else None, "applied": applied_ids, "errors": apply_errors,
        }
        lines = [f"Ontology evolution: {len(final_proposals)} proposal(s), applied={len(applied_ids)}"] + [
            f"  - {p.proposal_id}: {p.title} [{p.status}]" for p in final_proposals
        ]
        _emit(payload, as_json, lines + ([f"Staged manifest: {staged}"] if staged else []))
        return 1 if apply_errors else 0

    def _run_standards(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        evolver = StandardsEvolver()
        proposals = evolver.harvest_lessons(repo, summary=TelemetryMiner.summarize(repo))
        staged = evolver.stage_proposals(repo, proposals) if args.stage else []
        export = (
            evolver.export_skill_registry_patch(repo, proposals, apply_external=bool(args.apply_external))
            if (args.export_skills or args.apply_external) else None
        )
        payload = {
            "repo": str(repo), "count": len(proposals), "proposals": [p.to_dict() for p in proposals],
            "staged_files": [str(p) for p in staged], "skill_export": export,
        }
        lines = [f"Standards evolution: {len(proposals)} proposal(s), staged={len(staged)}"] + [
            f"  - {p.proposal_id} ({p.kind}): {p.title}" for p in proposals
        ]
        if export:
            lines.append(f"Skill export: {export['entries_count']} entry(ies) -> {export['staged_path']}")
        _emit(payload, as_json, lines)
        return 1 if (args.apply_external and not (export and export.get("applied_external"))) else 0

    def _run_lock(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        hmac_key: Optional[bytes] = None
        hmac_env = getattr(args, "hmac_key_env", None)
        if hmac_env:
            secret = os.environ.get(hmac_env, "")
            if not secret:
                err = f"HMAC key env var '{hmac_env}' is unset or empty"
                _emit({"mode": "verify" if args.verify else "capture", "repo": str(repo), "intact": False, "error": err}, as_json, [f"Gate lock error: {err}"])
                return 1
            hmac_key = secret.encode("utf-8")
        if args.verify:
            try:
                manifest = ImmutableGateLock.load(args.verify)
            except (OSError, json.JSONDecodeError, ValueError, KeyError, TypeError) as exc:
                _emit({"mode": "verify", "repo": str(repo), "intact": False, "error": str(exc)}, as_json, [f"Gate lock error: {exc}"])
                return 1
            violations = ImmutableGateLock.verify(repo, manifest, hmac_key=hmac_key)
            intact = len(violations) == 0
            payload = {
                "mode": "verify", "repo": str(repo), "manifest_path": str(args.verify),
                "intact": intact, "checked_files": len(manifest.hashes),
                "violations": [v.to_dict() for v in violations],
            }
            lines = [f"Gate lock verify: {'INTACT' if intact else 'VIOLATED'} ({len(violations)} violation(s))"] + [
                f"  - {v.path}: {v.reason}" for v in violations
            ]
            _emit(payload, as_json, lines)
            return 0 if intact else 1

        manifest = ImmutableGateLock.capture(repo, hmac_key=hmac_key)
        out_path = ImmutableGateLock.save(manifest, args.output) if args.output else None
        payload = {
            "mode": "capture", "repo": str(repo), "output_path": str(out_path) if out_path else None,
            "file_count": len(manifest.hashes), "manifest": manifest.to_dict(),
        }
        lines = [f"Gate lock captured: {len(manifest.hashes)} file(s), sha256={manifest.manifest_sha256[:16]}..."]
        _emit(payload, as_json, lines + ([f"Saved lock manifest to {out_path}"] if out_path else []))
        return 0

    def _run_audit_selfmod(self, repo: Path, args: argparse.Namespace, as_json: bool) -> int:
        result = SelfModificationGuard.audit_branch_diff(repo, args.base, args.target)
        lines = [
            f"Self-mod audit ({result.base_ref}..{result.target_ref}): "
            f"{'ALLOWED' if result.allowed else 'BLOCKED'} (self_target={result.is_self_target}, "
            f"changed={len(result.changed_files)}, violations={len(result.violating_paths)})",
            *(f"  - {reason}" for reason in result.reasons),
        ]
        _emit(result.to_dict(), as_json, lines)
        return 0 if result.allowed else 1
