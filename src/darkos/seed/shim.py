"""PEP 562 and sys.modules backward compatibility shim for seed_brain_gh."""

from __future__ import annotations

import sys
import types
import warnings
from typing import Any


def register_seed_brain_shim() -> None:
    """Installs seed_brain_gh shim into sys.modules redirecting to darkos.seed."""
    import darkos.seed as seed_module

    if "seed_brain_gh" not in sys.modules:
        shim_mod = types.ModuleType("seed_brain_gh")
        shim_mod.__doc__ = "Backward-compatibility alias redirecting to darkos.seed."
        shim_mod.__package__ = "seed_brain_gh"
        shim_mod.injector = types.ModuleType("seed_brain_gh.injector")
        shim_mod.injector.DocumentInjector = seed_module.AnchorInjector
        shim_mod.models = seed_module.models
        shim_mod.collective = types.ModuleType("seed_brain_gh.collective")
        shim_mod.collective.CollectiveSyncEngine = seed_module.CollectiveSyncEngine

        for attr in dir(seed_module):
            if not attr.startswith("_"):
                setattr(shim_mod, attr, getattr(seed_module, attr))

        sys.modules["seed_brain_gh"] = shim_mod
        sys.modules["seed_brain_gh.injector"] = shim_mod.injector
        sys.modules["seed_brain_gh.models"] = seed_module.models
        sys.modules["seed_brain_gh.collective"] = shim_mod.collective


def __getattr__(name: str) -> Any:
    """Module-level attribute lookup with deprecation warning."""
    if name.startswith("_"):
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

    import darkos.seed as seed_module

    warnings.warn(
        f"seed_brain_gh is deprecated; use darkos.seed instead. Accessing {name}",
        DeprecationWarning,
        stacklevel=2,
    )
    return getattr(seed_module, name)
