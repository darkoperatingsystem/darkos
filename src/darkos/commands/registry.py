"""Central Command Registry for DarkOS CLI Subcommands."""

import argparse
from typing import Any, Dict, List, Optional

from .align import AlignCommand
from .approve import ApproveCommand
from .steer_cmd import RunsCommand, SteerCommand, WatchCommand
from .assimilate import AssimilateCommand
from .audit import AuditCommand
from .base import BaseCommand
from .boot import BootCommand
from .bootstrap_cmd import BootstrapCommand
from .capabilities import CapabilitiesCommand
from .changelog import ChangelogCommand
from .docs import DocsCommand
from .crypto import CryptoCommand
from .daemon import DaemonCommand
from .discover import DiscoverCommand
from .dispatch import DispatchCommand
from .doctor import DoctorCommand
from .evolve import EvolveCommand
from .feed import FeedCommand
from .fleet import FleetCommand
from .harvest import HarvestCommand
from .hookback import HookbackCommand
from .image import ImageCommand
from .ingest import IngestCommand
from .init import InitCommand
from .intent_cmd import IntentCommand
from .introspect import IntrospectCommand
from .inventory import InventoryCommand
from .lang import LangCommand
from .kvm import KvmCommand
from .mesh import MeshCommand
from .logo import LogoCommand
from .make_cmd import BuildCommand, MakeCommand
from .oci import OCIRegistryCommand
from .ontology import OntologyCommand
from .operator_cmd import OperatorCommand
from .provenance import ProvenanceCommand
from .quarantine import QuarantineCommand
from .raft import RaftCommand
from .refresh import RefreshCommand
from .remediate import RemediateCommand
from .repair import RepairCommand
from .resolve import ResolveCommand
from .route_cmd import RouteCommand
from .sbom import SBOMCommand
from .security_cmd import SecurityCommand
from .seed import SeedCommand
from .sign import SignCommand, VerifyImageCommand
from .skill_cmd import SkillCommand
from .standards import StandardsCommand
from .status import StatusCommand
from .substrate_cmd import SubstrateCommand
from .swarm import SwarmCommand
from .telemetry import TelemetryCommand
from .workspace import WorkspaceCommand


class CommandRegistry:
    """Registry coordinating discovery, registration, and dispatch of subcommands."""

    def __init__(self) -> None:
        self._commands: Dict[str, BaseCommand] = {}
        self._register_default_commands()

    def register(self, command: BaseCommand) -> None:
        """Register a command instance by its primary name and aliases."""
        self._commands[command.name] = command
        for alias in command.aliases:
            self._commands[alias] = command

    def get(self, name: str) -> Optional[BaseCommand]:
        """Retrieve a command instance by primary name or alias."""
        return self._commands.get(name)

    def _register_default_commands(self) -> None:

        """Register all built-in DarkOS subcommands."""
        builtins: List[BaseCommand] = [
            StatusCommand(),
            InitCommand(),
            BootCommand(),
            BootstrapCommand(),
            ApproveCommand(),
            MakeCommand(),
            BuildCommand(),
            SteerCommand(),
            WatchCommand(),
            RunsCommand(),
            AuditCommand(),
            HookbackCommand(),
            SeedCommand(),
            FeedCommand(),
            HarvestCommand(),
            StandardsCommand(),
            ResolveCommand(),
            WorkspaceCommand(),
            LangCommand(),
            DiscoverCommand(),
            IntrospectCommand(),
            FleetCommand(),
            ImageCommand(),
            ChangelogCommand(),
            DocsCommand(),
            CapabilitiesCommand(),
            CryptoCommand(),
            OntologyCommand(),
            LogoCommand(),
            KvmCommand(),
            MeshCommand(),
            OCIRegistryCommand(),
            InventoryCommand(),
            RefreshCommand(),
            SwarmCommand(),
            DispatchCommand(),
            SignCommand(),
            VerifyImageCommand(),
            SBOMCommand(),
            SecurityCommand(),
            ProvenanceCommand(),
            RaftCommand(),
            TelemetryCommand(),
            DaemonCommand(),
            IntentCommand(),
            OperatorCommand(),
            SkillCommand(),
            IngestCommand(),
            RemediateCommand(),
            QuarantineCommand(),
            RepairCommand(),
            RouteCommand(),
            SubstrateCommand(),
            DoctorCommand(),
            AssimilateCommand(),
            EvolveCommand(),
            AlignCommand(),
        ]
        for cmd in builtins:
            self.register(cmd)

    def register_parsers(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> None:
        """Register all commands on the provided subparsers object."""
        registered_classes = set()
        for cmd in self._commands.values():
            if type(cmd) not in registered_classes:
                cmd.register_parser(subparsers, parent_parser)
                registered_classes.add(type(cmd))

    def dispatch(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        """Dispatch parsed arguments to the matching registered command."""
        command_name = getattr(args, "command", None)
        if not command_name:
            # Default to status command
            status_cmd = self._commands.get("status")
            if status_cmd:
                return status_cmd.execute(args, orch)
            return 0

        cmd = self._commands.get(command_name)
        if cmd:
            return cmd.execute(args, orch)

        return 1

    def get_command(self, name: str) -> Optional[BaseCommand]:
        """Retrieve registered command by primary name or alias."""
        return self._commands.get(name)

    def list_commands(self) -> List[str]:
        """Return sorted list of unique registered command names."""
        return sorted(list(self._commands.keys()))

