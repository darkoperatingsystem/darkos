"""
DarkOS Control Layer: Ontological Substrate Registry & Pluggable Role Resolution Engine.
Implements Inv-Onto-Bind-01 (Standard 17 & Standard 31): binds control-plane capabilities to
Tier 3 DSF-O ontological roles (`dsfo:SubstrateRole` subclasses) rather than hardcoded repositories,
making every substrate provider pluggable, removable, and extensible.
"""

from functools import partial
import json
import os
from pathlib import Path
import shutil
from typing import Any, Dict, List, Mapping, Optional, Set, Tuple

from ..state_paths import darkos_paths
from .substrate_trust import TRUST_REPO_HARMONY_ENV, TRUSTED_ROOTS_ENV, harmony_override_allowed
from .substrate_trust import trusted_executable, within_ecosystem
from .substrate_types import SubstrateProvider, SubstrateRole

__all__ = ["SubstrateProvider", "SubstrateRegistry", "SubstrateRole", "default_registry", "normalize_provider_id"]

# Declarative reference bindings mapping default ecosystem relative coordinates to Ontological Roles.
# All consumers resolve by `SubstrateRole.*` IRI, never by repository name or path.
_DEFAULT_ROLE_BINDINGS: List[Tuple[str, str, str, int]] = [
    (SubstrateRole.COGNITIVE_ROUTER, "mad", "autonomous-ai/mad", 100),
    (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, "reading-list", "knowledge-data/reading-list", 100),
    (SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, "feed-brain-gh", "software-engineering/feed-brain-gh", 90),
    (SubstrateRole.FORMAL_LOGIC_VERIFIER, "bil", "ontologies-semantics/bil", 100),
    (SubstrateRole.ONTOLOGY_TRANSLATOR, "clif2OntoLogic", "ontologies-semantics/clif2OntoLogic", 100),
    (SubstrateRole.DISTRIBUTED_MESH_BUS, "PostOffice", "infrastructure-devops/PostOffice", 100),
    (SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, "mgtls", "cybersecurity/mgtls", 100),
    (SubstrateRole.SECURITY_VERIFIER, "ontological-firewall", "ontologies-semantics/ontological-firewall", 100),
    (SubstrateRole.EXECUTION_SANDBOX_PROVIDER, "cvm", "autonomous-ai/cvm", 100),
    (SubstrateRole.CONSTITUTIONAL_KERNEL, "factory_instructions", "autonomous-ai/factory_instructions", 100),
    (SubstrateRole.CONSTITUTIONAL_KERNEL, "central_skills", "autonomous-ai/central_skills", 90),
    (SubstrateRole.CONSTITUTIONAL_KERNEL, "seed-brain-gh", "autonomous-ai/seed-brain-gh", 85),
]
_ID_LOOKUP = {pid.lower().replace("_", "-"): pid for _, pid, _, _ in _DEFAULT_ROLE_BINDINGS}


def normalize_provider_id(key: str) -> str:
    """Maps a harmony key (any case, `_` or `-`) to its canonical provider id; unknown keys pass through."""
    return _ID_LOOKUP.get(key.lower().replace("_", "-"), key)

_ENV_VARS = ("DARKOS_ECOSYSTEM_ROOT", "DARKOS_CACHE_DIR", "DARKOS_HOME", "PATH", TRUST_REPO_HARMONY_ENV, TRUSTED_ROOTS_ENV)
_BIN_VARS = tuple(f"{pid.upper().replace('-', '_')}_BIN" for _, pid, _, _ in _DEFAULT_ROLE_BINDINGS)


def _env_key() -> Tuple[Optional[str], ...]:
    """Values of every environment variable the registry reads; any change invalidates cached resolutions."""
    return tuple(os.environ.get(k) for k in _ENV_VARS + _BIN_VARS)


class _Dual:
    """Descriptor: instance access binds the instance; class access binds `default_registry()` (compat shim)."""

    def __init__(self, fn: Any, mutates: bool = False) -> None:
        self.fn, self.mutates = fn, mutates

    def __get__(self, obj: Any, owner: Any = None) -> Any:
        if obj is not None:
            return partial(self.fn, obj)

        def call(*args: Any, **kwargs: Any) -> Any:
            try:
                return self.fn(default_registry(), *args, **kwargs)
            finally:
                if self.mutates:
                    _invalidate_default()

        return call


class SubstrateRegistry:
    """
    Ontological registry resolving `dsfo:SubstrateRole` constructs to pluggable providers.
    Instances are isolated; the class-level `register/unregister/reset/resolve_*` are compat shims
    that delegate to the cached `default_registry()`.
    """

    def __init__(
        self,
        bindings: Optional[List[Tuple[str, str, str, int]]] = None,
        operator_overrides: Optional[Mapping[str, Any]] = None,
    ) -> None:
        """`operator_overrides` may carry `custom` (role -> providers) and `disabled` ((role, id) set); stored by reference."""
        ov: Mapping[str, Any] = operator_overrides if operator_overrides is not None else {}
        self._bindings = list(bindings) if bindings is not None else list(_DEFAULT_ROLE_BINDINGS)
        self._custom: Dict[str, List[SubstrateProvider]] = ov["custom"] if "custom" in ov else {}
        self._disabled: Set[Tuple[str, str]] = ov["disabled"] if "disabled" in ov else set()
        self._memo: Dict[Any, List[SubstrateProvider]] = {}

    def _register(self, provider: SubstrateProvider) -> None:
        """Plugs a new or custom provider into an ontological role construct."""
        self._memo.clear()
        self._disabled.discard((provider.role_iri, provider.provider_id))
        bucket = self._custom.setdefault(provider.role_iri, [])
        bucket[:] = [p for p in bucket if p.provider_id != provider.provider_id]
        bucket.append(provider)

    def _unregister(self, role_iri: str, provider_id: str) -> bool:
        """Unplugs a provider; returns True only if an active (default or custom) provider was actually removed."""
        self._memo.clear()
        key = (role_iri, provider_id)
        bucket = self._custom.get(role_iri, [])
        had_custom = any(p.provider_id == provider_id for p in bucket)
        had_default = any(r == role_iri and pid == provider_id for r, pid, _, _ in self._bindings)
        was_active = key not in self._disabled and (had_custom or had_default)
        self._disabled.add(key)
        bucket[:] = [p for p in bucket if p.provider_id != provider_id]
        return was_active

    def _reset(self) -> None:
        """Clears runtime registrations and disabled provider overrides."""
        self._memo.clear()
        self._custom.clear()
        self._disabled.clear()

    register = _Dual(_register, mutates=True)
    unregister = _Dual(_unregister, mutates=True)
    reset = _Dual(_reset, mutates=True)

    @staticmethod
    def _probe_provider_artifacts(provider_id: str, root: Path) -> Tuple[Optional[Path], Optional[Path]]:
        """Probes executable entrypoints and Python source roots inside a provider directory."""
        env_key = f"{provider_id.upper().replace('-', '_')}_BIN"
        bin_candidates = [
            os.environ.get(env_key),
            shutil.which(provider_id),
            str(darkos_paths().substrate_cache / "bin" / provider_id),
            str(root / "bin" / provider_id),
            str(root / provider_id) if (root / provider_id).is_file() else None,
            str(root / ".venv" / "bin" / provider_id),
            str(root / "target" / "release" / provider_id),
            str(root / "target" / "debug" / provider_id),
        ]
        found_bin: Optional[Path] = None
        for c in bin_candidates:
            if c and trusted_executable(Path(c)):
                found_bin = Path(c).resolve()
                break
        py_src = (root / "src").resolve() if (root / "src").is_dir() else None
        return found_bin, py_src


    def _discover_role_providers(self, role_iri: str, target_repo: Optional[Path] = None) -> List[SubstrateProvider]:
        eco = darkos_paths().ecosystem_root
        target = (target_repo or Path.cwd()).resolve()
        providers: Dict[str, SubstrateProvider] = {}

        # 1. Default ontological bindings in ecosystem or sibling relative directories
        env_eco = os.environ.get("DARKOS_ECOSYSTEM_ROOT")
        for bound_role, pid, rel_eco, prio in self._bindings:
            if bound_role != role_iri or (role_iri, pid) in self._disabled:
                continue
            candidates = [eco / rel_eco]
            sibling = target / f"../{pid}"
            if not env_eco and sibling.is_dir() and within_ecosystem(sibling):
                candidates.append(sibling)
            chosen = next((c.resolve() for c in candidates if c.is_dir()), (eco / rel_eco))
            b_path, py_src = self._probe_provider_artifacts(pid, chosen)
            providers[pid] = SubstrateProvider(
                provider_id=pid,
                role_iri=role_iri,
                root_path=chosen,
                stratum_tier=SubstrateRole.ROLE_TO_STRATUM.get(role_iri, 80),
                priority=prio,
                entrypoint_bin=b_path,
                python_src_dir=py_src,
                metadata={"trusted_root": True},  # default binding or in-ecosystem sibling, never repo-chosen
            )

        # 2. Check target repository's factory.config.json for declarative role/harmony overrides
        for cfg_rel in ("planning/factory.config.json", ".planning/factory.config.json"):
            cfg_file = target / cfg_rel
            if cfg_file.is_file():
                try:
                    cfg = json.loads(cfg_file.read_text(encoding="utf-8"))
                    harmony = cfg.get("system_harmony") if isinstance(cfg, dict) else None
                    for key, val in (harmony.items() if isinstance(harmony, dict) else ()):
                        norm_id = normalize_provider_id(key)
                        if norm_id in providers and (role_iri, norm_id) not in self._disabled:
                            p = (target / str(val)).resolve()
                            if p.is_dir() and harmony_override_allowed(p):
                                b_path, py_src = self._probe_provider_artifacts(norm_id, p)
                                providers[norm_id].root_path = p
                                providers[norm_id].entrypoint_bin = b_path
                                providers[norm_id].python_src_dir = py_src
                except (OSError, ValueError):  # JSONDecodeError and UnicodeDecodeError are ValueErrors
                    pass

        # 3. Overlay runtime-plugged custom providers
        for custom in self._custom.get(role_iri, []):
            if (role_iri, custom.provider_id) not in self._disabled:
                providers[custom.provider_id] = custom

        return sorted(providers.values(), key=lambda p: p.priority, reverse=True)

    def _resolve_all(
        self,
        role_iri: str,
        only_available: bool = False,
        target_repo: Optional[Path] = None,
    ) -> List[SubstrateProvider]:
        """Returns all providers bearing `role_iri` ordered by priority (memoised per env + target)."""
        target = (target_repo or Path.cwd()).resolve()
        key = (role_iri, str(target), only_available, _env_key())
        hit = self._memo.get(key)
        if hit is None:
            items = self._discover_role_providers(role_iri, target_repo=target)
            hit = [p for p in items if p.is_available] if only_available else items
            self._memo[key] = hit
        return list(hit)

    def _resolve_primary(
        self,
        role_iri: str,
        only_available: bool = False,
        target_repo: Optional[Path] = None,
    ) -> Optional[SubstrateProvider]:
        """Returns the highest-priority provider bearing `role_iri`."""
        items = self._resolve_all(role_iri, only_available=only_available, target_repo=target_repo)
        return items[0] if items else None

    resolve_all = _Dual(_resolve_all)
    resolve_primary = _Dual(_resolve_primary)


# Shared operator state backing the default registry (survives cache invalidation).
_DEFAULT_STATE: Dict[str, Any] = {"custom": {}, "disabled": set()}
_default: Optional[SubstrateRegistry] = None
_default_key: Optional[Tuple[Optional[str], ...]] = None


def _invalidate_default() -> None:
    global _default
    _default = None


def default_registry() -> SubstrateRegistry:
    """Cached process-wide registry; rebuilt after register/unregister/reset or a relevant env change."""
    global _default, _default_key
    key = _env_key()
    if _default is None or key != _default_key:
        _default, _default_key = SubstrateRegistry(operator_overrides=_DEFAULT_STATE), key
    return _default
