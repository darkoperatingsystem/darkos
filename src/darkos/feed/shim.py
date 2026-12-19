"""PEP 562 and sys.modules backward compatibility shim for feed_brain_gh."""

from __future__ import annotations

import sys
import types
import warnings
from typing import Any


def register_feed_brain_shim() -> None:
    """Installs feed_brain_gh shim into sys.modules redirecting to darkos.feed."""
    import darkos.feed as feed_module

    if "feed_brain_gh" not in sys.modules:
        shim_mod = types.ModuleType("feed_brain_gh")
        shim_mod.__doc__ = "Backward-compatibility alias redirecting to darkos.feed."
        shim_mod.__package__ = "feed_brain_gh"
        shim_mod.extractor = types.ModuleType("feed_brain_gh.extractor")
        shim_mod.extractor.CodebaseExtractor = feed_module.RepoExtractor
        shim_mod.models = feed_module.models
        shim_mod.dossier = feed_module.dossier

        for attr in dir(feed_module):
            if not attr.startswith("_"):
                setattr(shim_mod, attr, getattr(feed_module, attr))

        sys.modules["feed_brain_gh"] = shim_mod
        sys.modules["feed_brain_gh.extractor"] = shim_mod.extractor
        sys.modules["feed_brain_gh.models"] = feed_module.models
        sys.modules["feed_brain_gh.dossier"] = feed_module.dossier


def __getattr__(name: str) -> Any:
    """Module-level attribute lookup with deprecation warning."""
    if name.startswith("_"):
        raise AttributeError(f"module '{__name__}' has no attribute '{name}'")

    import darkos.feed as feed_module

    warnings.warn(
        f"feed_brain_gh is deprecated; use darkos.feed instead. Accessing {name}",
        DeprecationWarning,
        stacklevel=2,
    )
    return getattr(feed_module, name)
