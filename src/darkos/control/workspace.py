"""Workspace Topology & Semantic Domain Coordinate Mapping Engine.

Implements Standard 19 (Workspace Topology & Routing), Standard 22 (Strict Relative
Pathing & Portability), Standard 28 (Sovereign Node Independence), and Standard 31
(Cross-Repository Boundary Isolation & Tiered Mutation Authority).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


# 9 Canonical Semantic Domains per Standard 19
ECOSYSTEM_DOMAINS: Dict[str, List[str]] = {
    "data-science": [
        "ApEn4PM",
        "dp",
        "DataArchitect",
        "token-finops",
    ],
    "cybersecurity": [
        "oscal-xdr",
        "security-skills",
        "RiskGraph",
        "synth",
        "lss",
        "npcat",
    ],
    "autonomous-ai": [
        "climah",
        "agent-manager-fe",
        "ai-model-learning",
        "claude-skills",
        "central_skills",
        "eval",
        "testclaude",
        "memory",
        "cvm",
        "product-owner",
        "multi-agent-system-guide",
        "factory_instructions",
        "seed-brain-gh",
    ],
    "software-engineering": [
        "diagrams-as-code",
        "pydiff",
        "developer",
        "architector",
        "se_intro",
        "uitoolbox",
        "chatgpt-exporter-ext",
        "gemini-chat-exporter",
        "mc-lite",
        "feed-brain-gh",
        "catalog",
        "notes",
        "hello-world",
        "graphctl",
    ],
    "infrastructure-devops": [
        "airflow",
        "prox-k8s",
        "docker-nexus3",
        "rancher-catalog",
        "rancher.github.io",
        "hpc",
        "subnet-calculator",
        "ubuntu-migrator",
        "backup",
    ],
    "hardware-iot": [
        "3dmouse_test",
        "MPU6050_driver",
        "HiveMQEdgeI2C",
        "raspberry-hivemq",
        "hivemq-mointoring-metrics-restapi",
        "hivemq-branding-skill",
        "ppws",
        "floppy-music",
    ],
    "ontologies-semantics": [
        "OntoLogic",
        "OntoSemKG",
        "onto-corpus-idx",
        "morphisms-bfo-ext-domains",
        "docs-knowledge-graph",
    ],
    "systems-programming": [
        "gael",
        "flowscope",
    ],
    "media-rendering": [
        "OpenGLTutorial",
        "greener-noise",
    ],
}

DOMAIN_DESCRIPTIONS: Dict[str, str] = {
    "data-science": "Math, Statistical Modeling & FinOps",
    "cybersecurity": "Risk, Hardening & Vulnerability Scanners",
    "autonomous-ai": "Swarms, Orchestrators & Self-Driving Agent Machinery",
    "software-engineering": "Compilers, Exporters, IDEs & Meta Engineering Tools",
    "infrastructure-devops": "K8s, Clouds, Registries, Migration & Network Utilities",
    "hardware-iot": "Microcontrollers, Telemetry, Sensors & Edge Brokers",
    "ontologies-semantics": "BFO/CCO/OWL Ontologies & Graph Knowledge Models",
    "systems-programming": "Low-Level Runtimes, Execution Sandboxes & DSL Compilers",
    "media-rendering": "Audio, 3D Graphics, Shaders & Visualizers",
}

REPO_ALIASES: Dict[str, str] = {
    "central_skills": "central-skills",
    "central-skills": "central_skills",
}

REPO_POSET_TIERS: Dict[str, int] = {
    "factory_instructions": 10,
    "central_skills": 10,
    "central-skills": 10,
    "seed-brain-gh": 10,
    "feed-brain-gh": 20,
    "OntoLogic": 30,
    "OntoSemKG": 30,
    "onto-corpus-idx": 30,
    "gael": 40,
    "flowscope": 40,
    "cvm": 40,
    "climah": 50,
    "oscal-xdr": 50,
    "RiskGraph": 50,
    "ApEn4PM": 60,
    "DataArchitect": 60,
    "token-finops": 60,
    "diagrams-as-code": 60,
    "pydiff": 60,
    "prox-k8s": 70,
    "docker-nexus3": 70,
    "rancher-catalog": 70,
    "MPU6050_driver": 70,
    "HiveMQEdgeI2C": 70,
    "raspberry-hivemq": 70,
    "OpenGLTutorial": 80,
    "greener-noise": 80,
}


@dataclass
class DomainMapping:
    """Canonical semantic domain metadata."""
    name: str
    description: str
    repos: List[str] = field(default_factory=list)


@dataclass
class RepoNodeCoordinate:
    """Positional coordinate for a repository within the ecosystem topology."""
    repo_name: str
    domain: str
    poset_tier: int
    relative_path: str
    canonical_uri: str
    aliases: List[str] = field(default_factory=list)


class WorkspaceTopologyMapper:
    """Maps repository identifiers to canonical domains, relative coordinates, and Poset tiers."""

    @classmethod
    def list_domains(cls) -> List[str]:
        """Returns list of 9 canonical domain identifiers."""
        return list(ECOSYSTEM_DOMAINS.keys())

    @classmethod
    def get_domain_info(cls, domain: str) -> Optional[DomainMapping]:
        """Returns domain metadata including description and repository list."""
        if domain not in ECOSYSTEM_DOMAINS:
            return None
        return DomainMapping(
            name=domain,
            description=DOMAIN_DESCRIPTIONS.get(domain, ""),
            repos=list(ECOSYSTEM_DOMAINS[domain]),
        )

    @classmethod
    def list_repos_in_domain(cls, domain: str) -> List[str]:
        """Returns list of repositories assigned to domain."""
        return list(ECOSYSTEM_DOMAINS.get(domain, []))

    @classmethod
    def get_domain_for_repo(cls, repo_name: str) -> Optional[str]:
        """Resolves the canonical domain for a repository name or alias."""
        target = repo_name.lower()
        for domain, repos in ECOSYSTEM_DOMAINS.items():
            for r in repos:
                if r.lower() == target:
                    return domain
                alias = REPO_ALIASES.get(r)
                if alias and alias.lower() == target:
                    return domain
        return None

    @classmethod
    def get_canonical_name(cls, repo_name: str) -> str:
        """Returns the canonical casing/naming for a repository."""
        target = repo_name.lower()
        for repos in ECOSYSTEM_DOMAINS.values():
            for r in repos:
                if r.lower() == target:
                    return r
                alias = REPO_ALIASES.get(r)
                if alias and alias.lower() == target:
                    return r
        return repo_name

    @classmethod
    def get_poset_tier(cls, repo_name: str) -> int:
        """Returns the Poset semi-lattice tier (defaulting to Tier 50 if unranked)."""
        canonical = cls.get_canonical_name(repo_name)
        if canonical in REPO_POSET_TIERS:
            return REPO_POSET_TIERS[canonical]
        if repo_name in REPO_POSET_TIERS:
            return REPO_POSET_TIERS[repo_name]
        return 50

    @classmethod
    def get_aliases(cls, repo_name: str) -> List[str]:
        """Returns known aliases for a repository."""
        canonical = cls.get_canonical_name(repo_name)
        aliases: List[str] = []
        for k, v in REPO_ALIASES.items():
            if k.lower() == canonical.lower() and v.lower() != canonical.lower():
                aliases.append(v)
            elif v.lower() == canonical.lower() and k.lower() != canonical.lower():
                aliases.append(k)
        return sorted(list(set(aliases)))

    @classmethod
    def resolve_canonical_uri(cls, repo_name: str) -> Optional[str]:
        """Returns the canonical DarkOS URI format: darkos://<domain>/<repo>."""
        domain = cls.get_domain_for_repo(repo_name)
        if not domain:
            return None
        canonical = cls.get_canonical_name(repo_name)
        return f"darkos://{domain}/{canonical}"

    @classmethod
    def get_coordinate(cls, repo_name: str) -> Optional[RepoNodeCoordinate]:
        """Generates full topological coordinate object for a repository."""
        domain = cls.get_domain_for_repo(repo_name)
        if not domain:
            return None
        canonical = cls.get_canonical_name(repo_name)
        return RepoNodeCoordinate(
            repo_name=canonical,
            domain=domain,
            poset_tier=cls.get_poset_tier(canonical),
            relative_path=f"{domain}/{canonical}",
            canonical_uri=f"darkos://{domain}/{canonical}",
            aliases=cls.get_aliases(canonical),
        )

    @classmethod
    def resolve_relative_path(cls, from_repo: str, to_repo: str) -> Optional[str]:
        """Generates relative filesystem path between two ecosystem repositories."""
        from_dom = cls.get_domain_for_repo(from_repo)
        to_dom = cls.get_domain_for_repo(to_repo)
        if not from_dom or not to_dom:
            return None
        to_canonical = cls.get_canonical_name(to_repo)
        if from_dom == to_dom:
            return f"../{to_canonical}"
        return f"../../{to_dom}/{to_canonical}"

    @classmethod
    def validate_topology(cls) -> List[str]:
        """Validates 9-domain taxonomy integrity, checking for collisions and orphan aliases."""
        errors: List[str] = []
        if len(ECOSYSTEM_DOMAINS) != 9:
            errors.append(f"Expected 9 domains, found {len(ECOSYSTEM_DOMAINS)}")

        seen_repos: Dict[str, str] = {}
        for domain, repos in ECOSYSTEM_DOMAINS.items():
            for r in repos:
                r_lower = r.lower()
                if r_lower in seen_repos:
                    errors.append(f"Repository '{r}' in '{domain}' collides with domain '{seen_repos[r_lower]}'")
                else:
                    seen_repos[r_lower] = domain

        for alias, canonical in REPO_ALIASES.items():
            if alias.lower() == canonical.lower():
                errors.append(f"Trivial self-referential alias '{alias}' -> '{canonical}'")
            if not cls.get_domain_for_repo(canonical):
                errors.append(f"Alias '{alias}' references unmapped repository '{canonical}'")

        return errors

    @classmethod
    def get_all_coordinates(cls) -> Dict[str, RepoNodeCoordinate]:
        """Returns coordinate dictionary for all repositories across all domains."""
        coords: Dict[str, RepoNodeCoordinate] = {}
        for repos in ECOSYSTEM_DOMAINS.values():
            for r in repos:
                coord = cls.get_coordinate(r)
                if coord:
                    coords[coord.repo_name] = coord
        return coords
