"""DarkOS Fleet Command: Multi-Repository Discovery, Synchronization & Anchor Verification."""

import argparse
import json
from pathlib import Path
import re
import sys
from typing import Any, List, Optional

from .base import BaseCommand
from .fleet_converge_cmd import execute_fleet_converge, register_fleet_converge_subparser
from .fleet_verify_cmd import execute_fleet_verify, register_fleet_verify_subparser
from ..control.fleet import AnchorIntegrityError, FleetNode, FleetSynchronizer, PosetStratum
from ..control.paths import find_factory_root


class FleetCommand(BaseCommand):
    """Orchestrates multi-repository fleet discovery, anchor injection, and synchronization."""

    @property
    def name(self) -> str:
        return "fleet"

    @property
    def help(self) -> str:
        return "Manage multi-repository fleet synchronization and anchor verification"

    @property
    def aliases(self) -> List[str]:
        return ["fl"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        p = subparsers.add_parser(
            self.name,
            parents=[parent_parser],
            help=self.help,
            aliases=self.aliases,
        )
        sub = p.add_subparsers(dest="fleet_action", help="Fleet subaction")

        # 1. darkos fleet status
        status_p = sub.add_parser("status", help="Scan active workspace nodes and display fleet matrix")
        status_p.add_argument("--root", "-r", type=Path, default=None, help="Root directory to scan")
        status_p.add_argument("--json", action="store_true", help="Output raw JSON telemetry")

        # 2. darkos fleet sync
        sync_p = sub.add_parser("sync", help="Synchronize standards, scripts, and skills across fleet")
        sync_p.add_argument("path", nargs="?", type=Path, default=None, help="Target repository or fleet root")
        sync_p.add_argument("--all", action="store_true", help="Sync all discovered fleet nodes")
        sync_p.add_argument("--dry-run", action="store_true", help="Preview synchronization without writes")
        sync_p.add_argument("--no-anchors", action="store_true", help="Skip synergy anchor injection")
        sync_p.add_argument("--skip-dirty", action="store_true", default=True, help="Skip repositories with uncommitted changes (default: True)")
        sync_p.add_argument("--force-dirty", "--no-skip-dirty", dest="skip_dirty", action="store_false", help="Force sync on dirty repositories")
        sync_p.add_argument("--require-clean", action="store_true", help="Abort sync if any target repository is dirty")
        sync_p.add_argument("--no-locks", "--no-lock", dest="use_locks", action="store_false", default=True, help="Disable per-node file locking")
        sync_p.add_argument("--lock-timeout", type=float, default=5.0, help="Lock wait timeout in seconds (default: 5.0)")


        # 3. darkos fleet inject
        inject_p = sub.add_parser("inject", help="Inject or update non-destructive block anchors")
        inject_p.add_argument("path", type=Path, help="Target file or repository")
        inject_p.add_argument("--block-id", "-b", default="ecosystem-synergy", help="Anchor block identifier")
        inject_p.add_argument("--content", "-c", type=str, default=None, help="Content to inject into anchor block")

        # 4. darkos fleet verify
        verify_p = sub.add_parser("verify", help="Audit markdown files for unbalanced or corrupted anchors")
        verify_p.add_argument("path", nargs="?", type=Path, default=None, help="Target repository or directory")
        verify_p.add_argument("--strict", action="store_true", help="Exit with non-zero code on any failure")
        verify_p.add_argument("--json", action="store_true", help="Output raw JSON verification report")

        # 5. darkos fleet replicate
        rep_p = sub.add_parser("replicate", help="Replicate or project autonomous fleet node")
        rep_p.add_argument("target_path", type=Path, help="Target destination path")
        rep_p.add_argument("--source", "-s", type=Path, default=None, help="Source repository to clone")
        rep_p.add_argument("--archetype", "-a", default="node", help="Archetype template name (default: node)")
        rep_p.add_argument("--name", "-n", default=None, help="Project name for target node")
        rep_p.add_argument("--tier", "-t", type=int, default=60, help="Poset stratum tier (default: 60)")
        rep_p.add_argument("--force", "-f", action="store_true", help="Overwrite non-empty target")
        rep_p.add_argument("--dry-run", action="store_true", help="Preview without writes")
        rep_p.add_argument("--json", action="store_true", help="Output raw JSON telemetry")

        register_fleet_verify_subparser(sub)
        register_fleet_converge_subparser(sub)

        return p

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "fleet_action", None) or "status"

        if action == "status":
            return self._handle_status(args)
        elif action == "sync":
            return self._handle_sync(args)
        elif action == "inject":
            return self._handle_inject(args)
        elif action == "verify":
            return self._handle_verify(args)
        elif action == "verify-all":
            return execute_fleet_verify(args)
        elif action == "replicate":
            return self._handle_replicate(args)
        elif action == "converge":
            return execute_fleet_converge(args)
        else:
            print(f"❌ Unknown fleet action: '{action}'. Use status, sync, inject, verify, verify-all, replicate, or converge.", file=sys.stderr)
            return 1


    def _handle_status(self, args: argparse.Namespace) -> int:
        root_arg = getattr(args, "root", None)
        roots = [root_arg] if root_arg else None
        topology = FleetSynchronizer.discover_fleet(roots)

        if getattr(args, "json", False):
            print(json.dumps([n.to_dict() for n in topology.nodes], indent=2))
            return 0

        print("🌐 [DARKOS FLEET] Multi-Repository Topology & Poset Lattice Status")
        print(f"{'Repository':<24} | {'Stratum Tier':<12} | {'Stratum Classification':<30} | {'Compliance':<12}\n" + "-" * 84)
        for node in sorted(topology.nodes, key=lambda n: (int(n.stratum_tier), n.name)):
            comp = "✅ PASS" if node.has_compliance_script else "⚠️ MISSING"
            print(f"{node.name:<24} | Tier {int(node.stratum_tier):<7} | {node.stratum_tier.display_name:<30} | {comp:<12}")
        print("-" * 84 + f"\nTotal Discovered Fleet Nodes: {len(topology.nodes)}")
        return 0

    def _handle_sync(self, args: argparse.Namespace) -> int:
        factory_root = find_factory_root()
        target_path_arg = getattr(args, "path", None)
        sync_all = getattr(args, "all", False)
        dry_run = getattr(args, "dry_run", False)
        no_anchors = getattr(args, "no_anchors", False)
        skip_dirty = getattr(args, "skip_dirty", True)
        require_clean = getattr(args, "require_clean", False)
        use_locks = getattr(args, "use_locks", True)
        lock_timeout = getattr(args, "lock_timeout", 5.0)

        roots = [target_path_arg] if target_path_arg else None
        topology = FleetSynchronizer.discover_fleet(roots)

        target_nodes = topology.nodes
        if target_path_arg and not sync_all:
            resolved_target = target_path_arg.resolve()
            target_nodes = [n for n in topology.nodes if n.path.resolve() == resolved_target]
            if not target_nodes:
                stratum = FleetSynchronizer.classify_stratum(resolved_target)
                target_nodes = [
                    FleetNode(
                        name=resolved_target.name,
                        path=resolved_target,
                        stratum_tier=stratum,
                        has_git=(resolved_target / ".git").is_dir(),
                        has_planning=(resolved_target / "planning").is_dir() or (resolved_target / ".planning").is_dir(),
                        has_compliance_script=(resolved_target / "scripts" / "verify_factory_compliance.sh").is_file(),
                    )
                ]

        print(f"🔄 [DARKOS FLEET] Synchronizing {len(target_nodes)} fleet nodes (Dry Run: {dry_run})...")
        report = FleetSynchronizer.sync_fleet(
            fleet_nodes=target_nodes,
            source_factory_dir=factory_root,
            inject_synergy_anchors=not no_anchors,
            dry_run=dry_run,
            skip_dirty=skip_dirty,
            require_clean=require_clean,
            use_locks=use_locks,
            lock_timeout=lock_timeout,
        )

        print(f"  ✅ Nodes Synced        : {report['nodes_synced']}")
        print(f"  📜 Scripts Updated     : {report['scripts_updated']}")
        print(f"  📚 Standards Updated   : {report['standards_updated']}")
        print(f"  ⚓ Anchors Injected    : {report['anchors_injected']}")
        if report.get("locked_nodes"):
            print(f"  🔒 Locked: {', '.join(report['locked_nodes'])}")
        if report.get("skipped_dirty"):
            print(f"  ⚠️  Dirty Skipped ({len(report['skipped_dirty'])}): {', '.join(d['name'] for d in report['skipped_dirty'])}")
        if report.get("rolled_back_nodes"):
            print(f"  ↩️  Rolled Back ({len(report['rolled_back_nodes'])}): {', '.join(rb['name'] for rb in report['rolled_back_nodes'])}")
        if report["errors"]:
            for err in report["errors"]:
                print(f"  🚨 Error: {err}", file=sys.stderr)
            return 1
        return 0

    def _handle_inject(self, args: argparse.Namespace) -> int:
        block_id = getattr(args, "block_id", "ecosystem-synergy")
        if not re.match(r"^[A-Za-z0-9_\-\.]+$", block_id):
            print(f"❌ Error: Invalid block_id format: '{block_id}'", file=sys.stderr)
            return 1

        target = args.path.resolve()
        target_file = target if target.is_file() or target.suffix in (".md", ".markdown") else target / ".planning" / "codebase" / "ECOSYSTEM.md"
        content = getattr(args, "content", None) or "### 🌐 Ecosystem Synergy Contract\n- Auto-injected by darkos fleet inject"

        try:
            changed = FleetSynchronizer.inject_anchor(target_file, block_id, content)
            print(f"✅ Injected anchor '{block_id}' into {target_file}" if changed else f"ℹ️ Anchor '{block_id}' already up to date in {target_file}")
            return 0
        except Exception as e:
            print(f"❌ Error: {e}", file=sys.stderr)
            return 1

    def _handle_verify(self, args: argparse.Namespace) -> int:
        target = (getattr(args, "path", None) or Path.cwd()).resolve()
        strict, json_out = getattr(args, "strict", False), getattr(args, "json", False)
        results = FleetSynchronizer.verify_anchors(target)
        total_files = len(results)
        valid_files = sum(1 for r in results if r.valid)
        invalid_files = total_files - valid_files

        if json_out:
            payload = {
                "total_files": total_files, "valid_files": valid_files, "invalid_files": invalid_files,
                "results": [{"file": str(r.file_path), "valid": r.valid, "errors": r.errors, "blocks": len(r.blocks)} for r in results]
            }
            print(json.dumps(payload, indent=2))
            return 1 if (invalid_files > 0 and strict) else 0

        print(f"🔍 [DARKOS FLEET] Anchor Verification: {target}\n" + "-" * 60)
        for r in results:
            if not r.valid:
                print(f"❌ FAIL: {r.file_path}: {'; '.join(r.errors)}")
        print(f"{'-' * 60}\nFiles: {total_files} | Valid: {valid_files} | Corrupted: {invalid_files}")
        if invalid_files > 0:
            return 1 if strict else 0
        print("✨ All anchor blocks balanced and valid.")
        return 0

    def _handle_replicate(self, args: argparse.Namespace) -> int:
        from ..control.replicator import FleetReplicator, ReplicationConfig
        tier_val = getattr(args, "tier", 60)
        tier = PosetStratum(tier_val) if tier_val in PosetStratum._value2member_map_ else PosetStratum.DEVELOPER_TOOLING
        cfg = ReplicationConfig(
            target_path=args.target_path,
            source_path=getattr(args, "source", None),
            archetype=getattr(args, "archetype", "node"),
            project_name=getattr(args, "name", None),
            stratum_tier=tier,
            force=getattr(args, "force", False),
            dry_run=getattr(args, "dry_run", False),
        )
        res = FleetReplicator.replicate(cfg)
        if getattr(args, "json", False):
            import dataclasses
            print(json.dumps({**dataclasses.asdict(res), "target_path": str(res.target_path)}, indent=2))
            return 0 if res.success else 1
        tag = "(DRY RUN)" if cfg.dry_run else ""
        print(f"🚀 [DARKOS FLEET] Replicate {tag}\n  • Target: {res.target_path} | Mode: {res.mode} | Stratum: Tier {res.stratum_tier}")
        print(f"  • Files: {res.files_replicated} | Compliant: {res.compliance_passed} | Success: {res.success}")
        for err in res.errors:
            print(f"  ❌ Error: {err}", file=sys.stderr)
        return 0 if res.success else 1
