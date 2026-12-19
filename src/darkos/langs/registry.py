"""Language profile registry: register, get, detect, and load third-party profiles."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Optional

from .base import LanguageProfile


class UnknownLanguageError(ValueError):
    """Raised when a requested language id is not registered."""


_REGISTRY: Dict[str, LanguageProfile] = {}


def register(profile: LanguageProfile) -> None:
    """Add *profile* to the registry (last write wins)."""
    _REGISTRY[profile.id] = profile


def get(lang_id: str) -> LanguageProfile:
    """Return the profile for *lang_id*.

    Raises UnknownLanguageError with the list of known ids if not found.
    Never silently falls back to a default.
    """
    p = _REGISTRY.get(lang_id)
    if p is None:
        known = sorted(_REGISTRY.keys())
        raise UnknownLanguageError(
            f"Unknown language {lang_id!r}. Known language ids: {known}. "
            "Register a profile with darkos.langs.registry.register() or via the "
            "'darkos.language_profiles' entry-point group."
        )
    return p


def detect(project: Optional[Path], intent_text: str) -> LanguageProfile:
    """Return the best available profile for *project* / *intent_text*.

    Checks ``planning/factory.config.json`` ``"language"`` key first; falls back
    to scoring each registered profile; finally defaults to ``"python"``.
    """
    # 1. explicit project override
    override = _read_project_lang(project)
    if override:
        return get(override)

    # 2. score all registered available profiles
    best_id, best_score = "python", -1.0
    for pid, prof in _REGISTRY.items():
        if not prof.available:
            continue
        try:
            score = prof.detect(project, intent_text)
        except Exception:
            score = 0.0
        if score > best_score:
            best_id, best_score = pid, score

    return get(best_id)


def get_default_profile() -> LanguageProfile:
    """Return the Python profile (the factory default)."""
    return get("python")


def resolve_selected_profile(
    lang: Optional[str] = None,
    project: Optional[Path] = None,
    intent_text: str = "",
    *,
    require_available: bool = True,
) -> LanguageProfile:
    """Resolve the active LanguageProfile for a make/build run.

    Precedence: explicit ``lang`` → project marker / ``factory.config.json``
    (via :func:`detect`) → scored detection → python default.

    When ``require_available`` is True (the make/build path), unavailable
    placeholder profiles raise :class:`UnknownLanguageError` with a clear
    "not implemented" message so callers can exit 2.
    """
    if lang:
        profile = get(lang)
    else:
        profile = detect(project, intent_text)
    if require_available and not profile.available:
        raise UnknownLanguageError(
            f"Language {profile.id!r} profile not implemented yet; see docs/LANGUAGES.md. "
            f"Known available ids: {[i for i in known_ids() if _REGISTRY[i].available]}."
        )
    return profile


def known_ids() -> List[str]:
    """Sorted list of registered language ids."""
    return sorted(_REGISTRY.keys())


# ---------------------------------------------------------------------------
# Project config helper
# ---------------------------------------------------------------------------

def _read_project_lang(project: Optional[Path]) -> Optional[str]:
    if project is None:
        return None
    cfg = Path(project) / "planning" / "factory.config.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            lang = data.get("language")
            return str(lang) if lang else None
        except (json.JSONDecodeError, OSError):
            return None
    # fall back to project marker
    marker = Path(project) / ".darkos" / "project.json"
    if marker.is_file():
        try:
            data = json.loads(marker.read_text(encoding="utf-8"))
            lang = data.get("language")
            return str(lang) if lang else None
        except (json.JSONDecodeError, OSError):
            return None
    return None


# ---------------------------------------------------------------------------
# Placeholder profiles for future languages
# ---------------------------------------------------------------------------

class _PlaceholderProfile(LanguageProfile):
    """A registered but not-yet-implemented language profile."""

    available = False

    def __init__(self, lang_id: str, fence: str = "") -> None:
        self.id = lang_id
        self.fence_lang = fence or lang_id


def _make_placeholder(lang_id: str, fence: str = "") -> _PlaceholderProfile:
    return _PlaceholderProfile(lang_id, fence)


# ---------------------------------------------------------------------------
# Bootstrap built-in profiles
# ---------------------------------------------------------------------------

def _bootstrap() -> None:
    from .python_profile import PythonProfile
    from .rust_profile import RustProfile
    register(PythonProfile())
    register(RustProfile())
    register(_make_placeholder("typescript", "typescript"))
    register(_make_placeholder("go", "go"))
    _load_entry_points()


def _load_entry_points() -> None:
    try:
        from importlib.metadata import entry_points
        for ep in entry_points(group="darkos.language_profiles"):
            try:
                register(ep.load()())
            except Exception:
                pass
    except Exception:
        pass


_bootstrap()
