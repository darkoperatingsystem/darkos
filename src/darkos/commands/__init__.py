"""DarkOS Pluggable Subcommands Module."""

from .align import AlignCommand
from .approve import ApproveCommand
from .assimilate import AssimilateCommand
from .base import BaseCommand
from .boot import BootCommand
from .capabilities import CapabilitiesCommand
from .changelog import ChangelogCommand
from .crypto import CryptoCommand
from .daemon import DaemonCommand
from .dispatch import DispatchCommand
from .doctor import DoctorCommand
from .evolve import EvolveCommand
from .fleet import FleetCommand
from .image import ImageCommand
from .ingest import IngestCommand
from .init import InitCommand
from .intent_cmd import IntentCommand
from .inventory import InventoryCommand
from .kvm import KvmCommand
from .mesh import MeshCommand
from .logo import LogoCommand
from .oci import OCIRegistryCommand
from .ontology import OntologyCommand
from .operator_cmd import OperatorCommand
from .provenance import ProvenanceCommand
from .quarantine import QuarantineCommand
from .raft import RaftCommand
from .refresh import RefreshCommand
from .registry import CommandRegistry
from .remediate import RemediateCommand
from .repair import RepairCommand
from .sbom import SBOMCommand
from .security_cmd import SecurityCommand
from .sign import SignCommand, VerifyImageCommand
from .swarm import SwarmCommand
from .telemetry import TelemetryCommand

__all__ = [
    "AlignCommand",
    "ApproveCommand",
    "AssimilateCommand",
    "BaseCommand",
    "BootCommand",
    "CapabilitiesCommand",
    "ChangelogCommand",
    "CryptoCommand",
    "DaemonCommand",
    "DispatchCommand",
    "DoctorCommand",
    "EvolveCommand",
    "FleetCommand",
    "ImageCommand",
    "IngestCommand",
    "InitCommand",
    "IntentCommand",
    "InventoryCommand",
    "KvmCommand",
    "MeshCommand",
    "LogoCommand",
    "OCIRegistryCommand",
    "OntologyCommand",
    "OperatorCommand",
    "ProvenanceCommand",
    "QuarantineCommand",
    "RaftCommand",
    "RefreshCommand",
    "CommandRegistry",
    "RemediateCommand",
    "RepairCommand",
    "SBOMCommand",
    "SecurityCommand",
    "SignCommand",
    "SwarmCommand",
    "TelemetryCommand",
    "VerifyImageCommand",
]
