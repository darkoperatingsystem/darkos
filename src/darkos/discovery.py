"""
Ecosystem Node Discovery & Ontological Role Resolver for DarkOS.
Resolves nodes via `SubstrateRegistry` (`dsfo:SubstrateRole`) while preserving backward-compatible attributes.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional

from .control.substrate_registry import SubstrateProvider, SubstrateRegistry, SubstrateRole, default_registry
from .control.substrate_trust import harmony_override_allowed
from .state_paths import darkos_paths


@dataclass
class EcosystemNodes:
    """Discovered paths for Dark Software Factory and ontological substrate nodes."""

    factory_instructions: Optional[Path] = None
    seed_brain: Optional[Path] = None
    feed_brain: Optional[Path] = None
    central_skills: Optional[Path] = None
    target_repo: Optional[Path] = None
    mad: Optional[Path] = None
    cvm: Optional[Path] = None
    postoffice: Optional[Path] = None
    mgtls: Optional[Path] = None
    bil: Optional[Path] = None
    clif2ontologic: Optional[Path] = None
    reading_list: Optional[Path] = None
    ontological_firewall: Optional[Path] = None

    def by_role(self, role_iri: str, registry: Optional[SubstrateRegistry] = None) -> List[Path]:
        """Returns resolved repository paths for all active providers bearing `role_iri`."""
        providers = (registry or default_registry()).resolve_all(role_iri, only_available=True, target_repo=self.target_repo)
        return [p.root_path for p in providers]


class NodeDiscovery:
    """Resolves relative, environment, and ontological role paths for ecosystem nodes."""

    @staticmethod
    def _first_existing(candidates: list[Path]) -> Optional[Path]:
        for c in candidates:
            if c.is_dir():
                return c.resolve()
        return None

    @classmethod
    def discover(
        cls, target_repo: Optional[Path] = None, registry: Optional[SubstrateRegistry] = None
    ) -> EcosystemNodes:
        target = (target_repo or Path.cwd()).resolve()
        nodes = EcosystemNodes(target_repo=target)

        cfg_file = target / "planning" / "factory.config.json"
        if not cfg_file.is_file():
            cfg_file = target / ".planning" / "factory.config.json"

        if cfg_file.is_file():
            try:
                with open(cfg_file, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                harmony = cfg.get("system_harmony") if isinstance(cfg, dict) else None
                harmony = harmony if isinstance(harmony, dict) else {}

                from .uri import URIResolver

                def _resolve_val(val: str) -> Optional[Path]:
                    if val.startswith("darkos://") or val.startswith("urn:darkfactory:"):
                        p = URIResolver.resolve_path(val, base_dir=target)
                    else:
                        p = (target / val).resolve()
                    return p if p and p.is_dir() and harmony_override_allowed(p) else None

                for attr in (
                    "factory_instructions", "seed_brain", "feed_brain", "central_skills",
                    "mad", "cvm", "postoffice", "mgtls", "bil", "clif2ontologic",
                    "reading_list", "ontological_firewall",
                ):
                    if attr in harmony:
                        resolved = _resolve_val(str(harmony[attr]))
                        if resolved:
                            setattr(nodes, attr, resolved)
            except (OSError, json.JSONDecodeError, ValueError):
                pass

        home = Path.home()
        eco = darkos_paths().ecosystem_root

        if not nodes.factory_instructions:
            nodes.factory_instructions = cls._first_existing([
                target / "../factory_instructions",
                eco / "autonomous-ai" / "factory_instructions",
                target / "../../grok/factory_instructions",
                home / "src" / "grok" / "factory_instructions",
                Path(__file__).resolve().parent.parent.parent,
            ])

        if not nodes.seed_brain:
            nodes.seed_brain = cls._first_existing([
                target / "../seed-brain-gh",
                eco / "autonomous-ai" / "seed-brain-gh",
                target / "../../meta/seed-brain-gh",
                home / "src" / "meta" / "seed-brain-gh",
            ])

        if not nodes.feed_brain:
            nodes.feed_brain = cls._first_existing([
                target / "../feed-brain-gh",
                eco / "software-engineering" / "feed-brain-gh",
                target / "../../meta/feed-brain-gh",
                home / "src" / "meta" / "feed-brain-gh",
            ])

        if not nodes.central_skills:
            nodes.central_skills = cls._first_existing([
                target / "../central_skills",
                eco / "autonomous-ai" / "central_skills",
                target / "../../grok/central_skills",
                home / "src" / "grok" / "central_skills",
            ])

        # Resolve pluggable substrates via Ontological Role constructs (`SubstrateRegistry`)
        role_attr_bindings = [
            ("mad", SubstrateRole.COGNITIVE_ROUTER, "mad"),
            ("cvm", SubstrateRole.EXECUTION_SANDBOX_PROVIDER, "cvm"),
            ("postoffice", SubstrateRole.DISTRIBUTED_MESH_BUS, "PostOffice"),
            ("mgtls", SubstrateRole.CRYPTOGRAPHIC_PKI_PROVIDER, "mgtls"),
            ("bil", SubstrateRole.FORMAL_LOGIC_VERIFIER, "bil"),
            ("clif2ontologic", SubstrateRole.ONTOLOGY_TRANSLATOR, "clif2OntoLogic"),
            ("reading_list", SubstrateRole.SEMANTIC_CONTEXT_PROVIDER, "reading-list"),
            ("ontological_firewall", SubstrateRole.SECURITY_VERIFIER, "ontological-firewall"),
        ]
        for attr, role_iri, pref_id in role_attr_bindings:
            if getattr(nodes, attr) is None:
                avail: List[SubstrateProvider] = (registry or default_registry()).resolve_all(
                    role_iri, only_available=True, target_repo=target
                )
                match = next((p for p in avail if p.provider_id == pref_id), avail[0] if avail else None)
                if match and match.root_path.is_dir():
                    setattr(nodes, attr, match.root_path.resolve())

        return nodes
