"""Dynamic Poset Semi-Lattice Wave Scheduler (Phase 45.1).

Computes topological partial order schedules across the 9-domain ecosystem
and partitions repositories into independent, parallel execution waves (W0..Wk).
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from .workspace import ECOSYSTEM_DOMAINS, REPO_POSET_TIERS, WorkspaceTopologyMapper


class PosetCycleError(Exception):
    """Raised when a circular dependency cycle is detected in the Poset DAG."""


@dataclass
class PosetWave:
    """A discrete execution wave containing mutually independent repository nodes."""
    wave_index: int
    tier_range: Tuple[int, int]
    repo_names: List[str] = field(default_factory=list)
    domains: List[str] = field(default_factory=list)
    can_run_parallel: bool = True

    @property
    def node_count(self) -> int:
        return len(self.repo_names)


@dataclass
class WaveSchedulePlan:
    """Execution telemetry and wave decomposition for multi-repo task dispatch."""
    total_repos: int
    total_waves: int
    waves: List[PosetWave] = field(default_factory=list)
    dependency_edges_count: int = 0
    max_parallelism: int = 1

    def get_wave_for_repo(self, repo_name: str) -> Optional[int]:
        for w in self.waves:
            if repo_name in w.repo_names:
                return w.wave_index
        return None


class PosetWaveScheduler:
    """Calculates partial order waves and topological execution plans."""

    def __init__(
        self,
        mapper: Optional[WorkspaceTopologyMapper] = None,
        explicit_edges: Optional[Dict[str, List[str]]] = None,
    ) -> None:
        self.mapper = mapper or WorkspaceTopologyMapper()
        # explicit_edges: {dependent_repo: [upstream_repos]}
        self.explicit_edges: Dict[str, List[str]] = explicit_edges or {
            "feed-brain-gh": ["factory_instructions"],
            "OntoLogic": ["feed-brain-gh"],
            "RiskGraph": ["feed-brain-gh"],
            "oscal-xdr": ["RiskGraph"],
            "cvm": ["factory_instructions"],
            "agent-manager-fe": ["cvm", "eval"],
            "uitoolbox": ["developer"],
            "architector": ["diagrams-as-code", "feed-brain-gh"],
        }

    def get_upstream_dependencies(self, repo_name: str) -> List[str]:
        """Returns direct upstream dependencies for a repository."""
        canonical = self.mapper.get_canonical_name(repo_name)
        deps = list(self.explicit_edges.get(canonical, []))
        # Ensure Tier 10 roots precede Tier 20+ if not explicitly stated
        tier = self.mapper.get_poset_tier(canonical)
        if tier > 10 and not deps and canonical != "factory_instructions":
            deps.append("factory_instructions")
        return sorted(list(set(deps)))

    def get_downstream_dependents(self, repo_name: str) -> List[str]:
        """Returns repositories that directly depend on the given repository."""
        canonical = self.mapper.get_canonical_name(repo_name)
        dependents = []
        for r, upstreams in self.explicit_edges.items():
            if canonical in upstreams:
                dependents.append(r)
        return sorted(dependents)

    def _detect_cycles(self, nodes: Set[str], adj: Dict[str, Set[str]]) -> None:
        """Validates acyclicity using depth-first search cycle detection."""
        visited: Set[str] = set()
        rec_stack: Set[str] = set()

        def dfs(node: str, path: List[str]) -> None:
            visited.add(node)
            rec_stack.add(node)
            for neighbor in adj.get(node, set()):
                if neighbor not in nodes:
                    continue
                if neighbor in rec_stack:
                    cycle = " -> ".join(path + [neighbor])
                    raise PosetCycleError(f"Poset cycle detected: {cycle}")
                if neighbor not in visited:
                    dfs(neighbor, path + [neighbor])
            rec_stack.remove(node)

        for n in nodes:
            if n not in visited:
                dfs(n, [n])

    def build_wave_schedule(
        self,
        repo_filter: Optional[List[str]] = None,
        domain_filter: Optional[str] = None,
    ) -> WaveSchedulePlan:
        """Computes topological wave partitions for the targeted repositories."""
        # 1. Gather targeted repositories
        all_repos: Set[str] = set()
        if repo_filter:
            all_repos = {self.mapper.get_canonical_name(r) for r in repo_filter}
        elif domain_filter and domain_filter in ECOSYSTEM_DOMAINS:
            all_repos = {self.mapper.get_canonical_name(r) for r in ECOSYSTEM_DOMAINS[domain_filter]}
        else:
            for r_list in ECOSYSTEM_DOMAINS.values():
                for r in r_list:
                    all_repos.add(self.mapper.get_canonical_name(r))

        # 2. Build local dependency adjacency
        in_degree: Dict[str, int] = {r: 0 for r in all_repos}
        adj_downstream: Dict[str, Set[str]] = {r: set() for r in all_repos}
        edges_count = 0

        for r in all_repos:
            upstreams = self.get_upstream_dependencies(r)
            for u in upstreams:
                if u in all_repos and u != r:
                    adj_downstream[u].add(r)
                    in_degree[r] += 1
                    edges_count += 1

        # 3. Check for cycles
        self._detect_cycles(all_repos, adj_downstream)

        # 4. Kahn's algorithm grouped by wave levels
        # Stratum-based secondary ordering
        waves: List[PosetWave] = []
        current_zero_in: List[str] = [r for r, deg in in_degree.items() if deg == 0]
        assigned_count = 0
        wave_idx = 0

        while current_zero_in:
            # Sort current wave deterministically by Poset tier then name
            current_zero_in.sort(key=lambda x: (self.mapper.get_poset_tier(x), x))
            
            # Extract tiers and domains
            tiers = [self.mapper.get_poset_tier(r) for r in current_zero_in]
            tier_range = (min(tiers), max(tiers)) if tiers else (50, 50)
            domains = sorted(list({self.mapper.get_domain_for_repo(r) or "unclassified" for r in current_zero_in}))

            wave = PosetWave(
                wave_index=wave_idx,
                tier_range=tier_range,
                repo_names=list(current_zero_in),
                domains=domains,
                can_run_parallel=True,
            )
            waves.append(wave)
            assigned_count += len(current_zero_in)

            # Advance to next wave level
            next_zero_in: List[str] = []
            for r in current_zero_in:
                for down in adj_downstream.get(r, set()):
                    in_degree[down] -= 1
                    if in_degree[down] == 0:
                        next_zero_in.append(down)

            current_zero_in = next_zero_in
            wave_idx += 1

        max_parallelism = max([len(w.repo_names) for w in waves]) if waves else 0

        return WaveSchedulePlan(
            total_repos=len(all_repos),
            total_waves=len(waves),
            waves=waves,
            dependency_edges_count=edges_count,
            max_parallelism=max_parallelism,
        )

    def render_ascii_schedule(self, plan: WaveSchedulePlan) -> str:
        """Formats wave schedule plan into a human-readable ASCII table."""
        lines = [
            "================================================================================",
            "                 POSET TOPOLOGICAL WAVE SCHEDULE PLAN                           ",
            "================================================================================",
            f"Total Target Repositories: {plan.total_repos} | Waves: {plan.total_waves} | Max Concurrency: {plan.max_parallelism}",
            "--------------------------------------------------------------------------------",
            f"{'Wave':<8} {'Tier':<10} {'Nodes':<7} {'Domains':<25} {'Repositories'}",
            "--------------------------------------------------------------------------------",
        ]
        for w in plan.waves:
            tier_str = f"T{w.tier_range[0]}" if w.tier_range[0] == w.tier_range[1] else f"T{w.tier_range[0]}-T{w.tier_range[1]}"
            dom_str = ", ".join(w.domains[:2]) + ("..." if len(w.domains) > 2 else "")
            repos_str = ", ".join(w.repo_names[:4]) + (f" (+{len(w.repo_names)-4} more)" if len(w.repo_names) > 4 else "")
            lines.append(f"Wave {w.wave_index:<3} {tier_str:<10} {w.node_count:<7} {dom_str:<25} {repos_str}")
        lines.append("================================================================================")
        return "\n".join(lines)

    def render_mermaid_dag(self, plan: WaveSchedulePlan) -> str:
        """Generates a GitHub-compatible Mermaid DAG diagram of the wave schedule."""
        lines = ["flowchart TD"]
        for w in plan.waves:
            lines.append(f"    subgraph Wave_{w.wave_index} [\"Wave {w.wave_index} (Tiers {w.tier_range[0]}-{w.tier_range[1]})\"]")
            for r in w.repo_names:
                clean_id = r.replace("-", "_").replace(".", "_")
                tier = self.mapper.get_poset_tier(r)
                lines.append(f"        node_{clean_id}[\"{r} (T{tier})\"]")
            lines.append("    end")
        
        # Connect sequential waves
        for i in range(len(plan.waves) - 1):
            lines.append(f"    Wave_{i} ==> Wave_{i+1}")

        return "\n".join(lines)
