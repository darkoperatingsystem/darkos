"""
DarkOS System Discovery: Stratum & Domain Classifier
Maps discovered items to Poset stratum tiers, factory domains, and assimilation actions.
"""

from pathlib import Path
from typing import List

from .models import AssimilationAction, RepoHealth, StratumTier


def classify_stratum(
    name: str, primary_lang: str, frameworks: List[str], dir_path: Path
) -> StratumTier:
    """Classify project into the 7-tier bounded poset semi-lattice."""
    n = name.lower()
    fw_lower = [f.lower() for f in frameworks]

    # Tier 70: UI & Presentation
    if any(ui_fw in fw_lower for ui_fw in ["react", "vue", "svelte", "next", "tailwind", "electron"]):
        return StratumTier.TIER_70
    if any(w in n for w in ["ui", "frontend", "web", "dashboard", "viewer", "app-ui"]):
        return StratumTier.TIER_70

    # Tier 60: Developer Tooling & CLI
    if any(cli_fw in fw_lower for cli_fw in ["clap", "click"]):
        return StratumTier.TIER_60
    if any(w in n for w in ["cli", "tool", "scripts", "harness", "driver", "status"]):
        return StratumTier.TIER_60

    # Tier 50: Swarms & Agent Skills
    if any(w in n for w in ["swarm", "agent", "skill", "dark-software-factory", "prompts", "eval"]):
        return StratumTier.TIER_50
    if (dir_path / "SKILL.md").is_file():
        return StratumTier.TIER_50

    # Tier 40: Governance & Security
    if any(w in n for w in ["security", "audit", "governance", "auth", "policy", "finops"]):
        return StratumTier.TIER_40

    # Tier 30: Knowledge Graphs & Data
    if any(w in n for w in ["graph", "brain", "feed", "seed", "cypher", "networkx", "ontology", "rdf"]):
        return StratumTier.TIER_30

    # Tier 20: Compilers, Logic & Types
    if any(w in n for w in ["lang", "dsl", "ir", "compiler", "parser", "ast", "type", "logic"]):
        return StratumTier.TIER_20

    # Tier 10: Foundational Infrastructure
    if any(w in n for w in ["infra", "skills", "central", "base", "docker", "k8s", "container", "instructions"]):
        return StratumTier.TIER_10

    # Language fallback heuristics
    if primary_lang in ["Rust", "C/C++", "Zig"]:
        return StratumTier.TIER_20
    if primary_lang == "Python":
        return StratumTier.TIER_30

    return StratumTier.UNCLASSIFIED


def classify_domain(name: str, tier: StratumTier, frameworks: List[str]) -> str:
    """Map repository to one of the 9 canonical DarkOS domains."""
    n = name.lower()
    if tier == StratumTier.TIER_70 or "ui" in n:
        return "ui"
    if tier == StratumTier.TIER_10 or "infra" in n:
        return "infra"
    if "tool" in n or "cli" in n or tier == StratumTier.TIER_60:
        return "tools"
    if "brain" in n or "seed" in n or "feed" in n:
        return "meta"
    if "data" in n or "corpus" in n or "dataset" in n:
        return "data"
    if "test" in n or "experiment" in n or "spike" in n:
        return "experiments"
    if "factory" in n or "darkos" in n or "core" in n:
        return "core"
    return "apps"


def determine_action(
    has_git: bool, health: RepoHealth, uncommitted: int, is_df_aware: bool
) -> AssimilationAction:
    """Determine next recommended assimilation action."""
    if not has_git:
        return AssimilationAction.GIT_INIT_REQUIRED
    if health == RepoHealth.DIRTY or uncommitted > 0:
        return AssimilationAction.CLEANUP_FIRST
    if is_df_aware:
        return AssimilationAction.DIRECT_INGEST
    return AssimilationAction.NEEDS_STRUCTURE
