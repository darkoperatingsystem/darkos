"""Borg Repository Scanner & Assimilation CLI (`darkos assimilate` / `darkos borg`)."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .base import BaseCommand
from ..assimilate.ledger import AssimilationLedger, LedgerEntry, VALID_STATUSES
from ..assimilate.quarantine import QuarantineAdapter
from ..assimilate.sensors import LongRangeSensors, RepoDescriptor
from ..assimilate.triage import DistinctivenessScanner
from ..state_paths import darkos_paths


def _repo_root(orch: Optional[Any]) -> Path:
    target = getattr(orch, "target_dir", None) if orch else None
    return Path(target) if target else Path.cwd()


def _desc_from_target(target: str, sensors: LongRangeSensors) -> RepoDescriptor:
    path = Path(target).expanduser()
    if path.exists():
        return sensors._inspect_local_repo(path.resolve())
    if target.startswith(("http://", "https://", "git@")):
        name = target.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
        return RepoDescriptor(
            full_name=name, clone_url=target, default_branch="main", pushed_at="",
            etag=None, primary_language=None, topics=[], is_archived=False, is_fork=False,
        )
    full_name = target if "/" in target else f"bsommers/{target}"
    return RepoDescriptor(
        full_name=full_name, clone_url=f"https://github.com/{full_name}.git",
        default_branch="main", pushed_at="", etag=None, primary_language=None,
        topics=[], is_archived=False, is_fork=False,
    )


def _discover(
    sensors: LongRangeSensors,
    ledger: AssimilationLedger,
    owner: str,
    local_roots: List[str],
    include_forks: bool = False,
    refresh: bool = False,
) -> List[RepoDescriptor]:
    if local_roots:
        return sensors.discover_local([Path(r).expanduser() for r in local_roots])
    return sensors.discover_github(
        owner=owner, include_forks=include_forks, refresh=refresh, ledger=ledger
    )


def _emit(payload: Dict[str, Any], as_json: bool, lines: List[str]) -> None:
    if as_json:
        print(json.dumps(payload, indent=2, default=str))
    else:
        for line in lines:
            print(line)


class AssimilateCommand(BaseCommand):
    """Discover, triage, quarantine, and assimilate candidate repositories."""

    @property
    def name(self) -> str:
        return "assimilate"

    @property
    def aliases(self) -> List[str]:
        return ["borg"]

    @property
    def help(self) -> str:
        return "Borg repository scanner, distinctiveness triage, and assimilation engine"

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(
            self.name, parents=[parent_parser], help=self.help, aliases=self.aliases
        )
        sub = parser.add_subparsers(dest="assimilate_action", help="Assimilation stage")

        p_scan = sub.add_parser("scan", help="Discover and cache candidate repositories")
        p_scan.add_argument("--owner", default="bsommers", help="GitHub owner/org (default: bsommers)")
        p_scan.add_argument("--local-root", action="append", default=[], help="Local git root (repeatable)")
        p_scan.add_argument("--include-forks", action="store_true", help="Include forked repositories")
        p_scan.add_argument("--refresh", action="store_true", help="Bypass ETag cache")
        p_scan.add_argument("--json", action="store_true", help="Output as JSON")

        p_triage = sub.add_parser("triage", help="Score and rank candidate repositories")
        p_triage.add_argument("--owner", default="bsommers", help="GitHub owner/org (default: bsommers)")
        p_triage.add_argument("--local-root", action="append", default=[], help="Local git root (repeatable)")
        p_triage.add_argument("--min-score", type=float, default=0.65, help="Minimum score (default: 0.65)")
        p_triage.add_argument("--limit", type=int, default=20, help="Maximum candidates (default: 20)")
        p_triage.add_argument("--json", action="store_true", help="Output as JSON")

        p_run = sub.add_parser("run", help="Quarantine and assimilate a candidate repository")
        p_run.add_argument("target", help="Repository name, URL, or local path")
        p_run.add_argument("--role", default=None, help="Target dsfo:SubstrateRole")
        p_run.add_argument("--dry-run", action="store_true", help="Evaluate without mutating state")
        p_run.add_argument(
            "--executor", choices=["docker", "cvm", "subprocess"], default="subprocess",
            help="Sandbox executor (default: subprocess)",
        )
        p_run.add_argument("--json", action="store_true", help="Output as JSON")

        p_ledger = sub.add_parser("ledger", help="Inspect assimilation ledger and emit RDF")
        p_ledger.add_argument("--status", choices=list(VALID_STATUSES), default=None, help="Filter by status")
        p_ledger.add_argument("--emit-turtle", action="store_true", help="Write ontology/assimilated.ttl")
        p_ledger.add_argument("--json", action="store_true", help="Output as JSON")
        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "assimilate_action", None)
        if action not in ("scan", "triage", "run", "ledger"):
            print("usage: darkos assimilate {scan,triage,run,ledger} ...")
            return 2

        root = _repo_root(orch)
        paths = darkos_paths()
        cache_dir = paths.cache / "assimilate"
        ledger = AssimilationLedger(root / "planning" / "assimilation_ledger.json")
        sensors = LongRangeSensors(cache_dir=cache_dir)
        as_json = bool(getattr(args, "json", False))

        if action == "scan":
            repos = _discover(
                sensors, ledger, args.owner, args.local_root, args.include_forks, args.refresh
            )
            payload = {"count": len(repos), "repos": [asdict(r) for r in repos]}
            lines = [f"Discovered {len(repos)} repository(ies):"] + [
                f"  - {r.full_name} ({r.primary_language or 'unknown'})" for r in repos
            ]
            _emit(payload, as_json, lines)
            return 0

        if action == "triage":
            repos = _discover(sensors, ledger, args.owner, args.local_root)
            scanner = DistinctivenessScanner()
            reports = [scanner.scan_candidate(r, cache_dir / "triage_tmp") for r in repos]
            filtered = sorted(
                (r for r in reports if r.distinctiveness_score >= args.min_score),
                key=lambda r: r.distinctiveness_score,
                reverse=True,
            )[: max(0, args.limit)]
            payload = {"count": len(filtered), "reports": [asdict(r) for r in filtered]}
            lines = [f"Triaged {len(filtered)} candidate(s) (min_score={args.min_score}):"] + [
                f"  - {r.repo}: score={r.distinctiveness_score:.2f} verdict={r.verdict}" for r in filtered
            ]
            _emit(payload, as_json, lines)
            return 0

        if action == "run":
            desc = _desc_from_target(args.target, sensors)
            triage = DistinctivenessScanner().scan_candidate(desc, cache_dir / "triage_tmp")
            role = args.role or (triage.matched_substrate_roles[0] if triage.matched_substrate_roles else "")
            if args.dry_run:
                payload = {
                    "dry_run": True, "target": args.target, "executor": args.executor,
                    "role": role or None, "triage": asdict(triage),
                }
                _emit(payload, as_json, [
                    f"[DRY-RUN] {triage.repo}: score={triage.distinctiveness_score:.2f} "
                    f"verdict={triage.verdict} executor={args.executor}"
                ])
                return 0

            qres = QuarantineAdapter(executor=args.executor).process(
                desc, triage, sandbox_root=paths.quarantine / "assimilate"
            )
            status = "assimilated" if (qres.passed and triage.verdict == "assimilate") else (
                "redundant" if triage.verdict == "redundant" else "deferred" if qres.passed else "rejected"
            )
            ledger.upsert(LedgerEntry(
                repo=triage.repo, status=status, head_sha=triage.head_sha, pushed_at=desc.pushed_at,
                distinctiveness_score=triage.distinctiveness_score, substrate_role=role,
                reason="; ".join(qres.findings) or triage.rationale,
            ))
            ledger.save()
            payload = {
                "dry_run": False, "status": status, "triage": asdict(triage),
                "quarantine": asdict(qres),
            }
            _emit(payload, as_json, [
                f"{triage.repo}: status={status} passed={qres.passed} findings={len(qres.findings)}"
            ])
            return 0 if qres.passed else 1

        entries = ledger.filter_by_status(args.status)
        ttl_path = ledger.emit_turtle(root / "ontology" / "assimilated.ttl") if args.emit_turtle else None
        payload = {
            "ledger_path": str(ledger.ledger_path),
            "count": len(entries),
            "entries": [{"repo": e.repo, **e.to_dict()} for e in entries],
        }
        if ttl_path is not None:
            payload["turtle_path"] = str(ttl_path)
        lines = [f"Ledger ({ledger.ledger_path}): {len(entries)} entry(ies)"] + [
            f"  - {e.repo}: {e.status} (score={e.distinctiveness_score:.2f})" for e in entries
        ]
        _emit(payload, as_json, lines)
        return 0
