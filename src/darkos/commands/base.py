"""Base Command Protocol for DarkOS Subcommands."""

import argparse
from abc import ABC, abstractmethod
from typing import Any, List, Optional


class BaseCommand(ABC):
    """Abstract base class for all DarkOS CLI subcommands."""

    @property
    @abstractmethod
    def name(self) -> str:
        """Primary name of the command (e.g. 'status', 'audit')."""
        pass

    @property
    @abstractmethod
    def help(self) -> str:
        """Brief help string for CLI listing."""
        pass

    @property
    def aliases(self) -> List[str]:
        """Optional aliases for the command (e.g. ['init'] for bootstrap)."""
        return []

    @abstractmethod
    def register_parser(
        self, subparsers: Any, parent_parser: argparse.ArgumentParser
    ) -> argparse.ArgumentParser:
        """Configure arguments and options on the subparser."""
        pass

    @abstractmethod
    def execute(self, args: argparse.Namespace, orch: Optional[Any] = None) -> int:
        """Execute command logic and return exit code (0 for success)."""
        pass
