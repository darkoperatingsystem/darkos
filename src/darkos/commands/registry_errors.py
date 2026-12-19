"""Turn registry client failures into a clean CLI error and exit code 1."""

from __future__ import annotations

import functools
import sys
from typing import Any, Callable

from ..control.registry_client import RegistryClientError
from ..control.registry_storage import RegistryStorageError


def registry_errors_exit_1(execute: Callable[..., int]) -> Callable[..., int]:
    """Decorate a command's execute(): registry client/storage errors print 'Error: ...' and return 1."""

    @functools.wraps(execute)
    def wrapper(self: Any, args: Any, orch: Any = None) -> int:
        try:
            return execute(self, args, orch)
        except (RegistryClientError, RegistryStorageError) as e:
            print(f"Error: {e}", file=sys.stderr)
            return 1

    return wrapper
