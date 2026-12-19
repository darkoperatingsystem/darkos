"""
DarkOS CLI: Embedded Raft Distributed Consensus Command.
Provides status inspection, log auditing, and cluster membership introspection.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Any, Dict, List, Optional

from .base import BaseCommand
from ..state_paths import darkos_paths
from ..consensus.raft_models import RaftRole
from ..consensus.raft_storage import RaftLogStore

DEFAULT_RAFT_DIR = darkos_paths().raft


class RaftCommand(BaseCommand):
    """Command managing embedded Raft consensus node status, logs, and cluster inspection."""

    @property
    def name(self) -> str:
        return "raft"

    @property
    def help(self) -> str:
        return "Inspect and manage distributed Raft consensus state, log entries, and peers"

    @property
    def aliases(self) -> List[str]:
        return ["consensus"]

    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        parser = subparsers.add_parser(self.name, parents=[parent_parser], help=self.help, aliases=self.aliases)
        sub_actions = parser.add_subparsers(dest="raft_action", help="Raft action to execute")

        # 1. status
        stat_p = sub_actions.add_parser("status", help="Inspect local Raft node status and term")
        stat_p.add_argument("--dir", type=Path, default=DEFAULT_RAFT_DIR, help="Raft state directory")
        stat_p.add_argument("--json", action="store_true", help="Output status as JSON")

        # 2. log
        log_p = sub_actions.add_parser("log", help="Inspect Raft log entries and snapshot metadata")
        log_p.add_argument("--dir", type=Path, default=DEFAULT_RAFT_DIR, help="Raft state directory")
        log_p.add_argument("--limit", type=int, default=20, help="Number of recent entries to show")
        log_p.add_argument("--json", action="store_true", help="Output entries as JSON")

        # 3. cluster
        cls_p = sub_actions.add_parser("cluster", help="Display cluster peers and quorum configuration")
        cls_p.add_argument("--dir", type=Path, default=DEFAULT_RAFT_DIR, help="Raft state directory")
        cls_p.add_argument("--json", action="store_true", help="Output cluster info as JSON")

        return parser

    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        action = getattr(args, "raft_action", None)
        if not action:
            print("Error: raft action required (status, log, cluster)", file=sys.stderr)
            return 1
        handler = getattr(self, f"_handle_{action}", None)
        if not handler:
            print(f"Error: Unknown raft action '{action}'", file=sys.stderr)
            return 1
        return handler(args)

    def _handle_status(self, args: argparse.Namespace) -> int:
        store = RaftLogStore(args.dir)
        info = {
            "current_term": store.current_term,
            "voted_for": store.voted_for or "none",
            "last_log_index": store.last_log_index,
            "last_log_term": store.last_log_term,
            "uncompacted_entries": len(store.log),
            "snapshot_index": store.last_snapshot_index,
            "snapshot_term": store.last_snapshot_term,
        }

        if getattr(args, "json", False):
            print(json.dumps(info, indent=2))
            return 0

        print(f"Raft Node Status ({args.dir}):")
        print(f"  Current Term       : {info['current_term']}")
        print(f"  Voted For          : {info['voted_for']}")
        print(f"  Last Log Index     : {info['last_log_index']} (Term {info['last_log_term']})")
        print(f"  Uncompacted Entries: {info['uncompacted_entries']}")
        print(f"  Last Snapshot Index: {info['snapshot_index']} (Term {info['snapshot_term']})")
        return 0

    def _handle_log(self, args: argparse.Namespace) -> int:
        store = RaftLogStore(args.dir)
        entries = store.log[-args.limit :] if args.limit > 0 else store.log
        entries_dict = [e.to_dict() for e in entries]

        if getattr(args, "json", False):
            print(json.dumps(entries_dict, indent=2))
            return 0

        print(f"Raft Log Entries (Showing last {len(entries)}):")
        if store.snapshot:
            print(f"  [Snapshot @ Index {store.last_snapshot_index}, Term {store.last_snapshot_term}]")
        for e in entries:
            print(f"  Idx {e.index:4d} | Term {e.term:3d} | Cmd: {e.command_type:20s} | {e.data}")
        return 0

    def _handle_cluster(self, args: argparse.Namespace) -> int:
        cfg_file = args.dir / "cluster.json"
        peers = []
        if cfg_file.is_file():
            try:
                data = json.loads(cfg_file.read_text(encoding="utf-8"))
                peers = data.get("peers", [])
            except Exception:
                pass

        total_nodes = len(peers) + 1
        quorum = total_nodes // 2 + 1
        cluster_info = {
            "local_dir": str(args.dir),
            "known_peers": peers,
            "total_nodes": total_nodes,
            "quorum_size": quorum,
        }

        if getattr(args, "json", False):
            print(json.dumps(cluster_info, indent=2))
            return 0

        print(f"Raft Cluster Configuration:")
        print(f"  Known Peers : {len(peers)} ({', '.join(peers) if peers else 'standalone'})")
        print(f"  Total Nodes : {total_nodes}")
        print(f"  Quorum Size : {quorum}")
        return 0
