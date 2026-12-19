"""`darkos.langs` – language profile abstraction for the Dark Software Factory.

The active profile controls language-specific build behaviour: skeleton prompts,
test synthesis, red-baseline parsing, sandbox environment, and more.

Quick start::

    from darkos.langs.registry import get, get_default_profile, detect, register
    from darkos.langs.base import LanguageProfile, RedResult

Third-party profiles register via the ``darkos.language_profiles`` entry-point
group, or programmatically with :func:`darkos.langs.registry.register`.
"""

from .base import LanguageProfile, RedResult
from .registry import (
    UnknownLanguageError,
    detect,
    get,
    get_default_profile,
    known_ids,
    register,
    resolve_selected_profile,
)

__all__ = [
    "LanguageProfile",
    "RedResult",
    "UnknownLanguageError",
    "detect",
    "get",
    "get_default_profile",
    "known_ids",
    "register",
    "resolve_selected_profile",
]
