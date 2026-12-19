"""Indexer and intelligence synthesizer for collective ecosystem knowledge."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from .models import CollectiveRepoRecord

TIER_NAMES: Dict[int, str] = {
    10: "Tier 10: Foundational Infrastructure & Base Utility (⊥ Infimum)",
    20: "Tier 20: Core Compilers, Type Systems & Formal Logic",
    30: "Tier 30: Knowledge Graphs & Data Architecture",
    40: "Tier 40: Governance, Security & FinOps",
    50: "Tier 50: Autonomous AI Agent Swarms & Skills",
    60: "Tier 60: Developer Tooling & CLI Drivers",
    70: "Tier 70: User Interfaces & Presentation Layer (⊤ Supremum)",
    80: "Tier 80: Other / Unclassified",
}


class CollectiveIndexer:
    """Extracts ecosystem knowledge from sensory graphs and formats injectable documents."""

    @classmethod
    def load_from_feed(
        cls,
        feed_path: Optional[Path] = None,
        db_path: Optional[Path | str] = None,
    ) -> Dict[str, CollectiveRepoRecord]:
        """Loads repository intelligence records from SQLite database or directory."""
        records: Dict[str, CollectiveRepoRecord] = {}

        # 1. Try specified or default SQLite database
        target_db = Path(db_path) if db_path else None
        if not target_db and feed_path:
            cand = Path(feed_path) / "graphs" / "ecosystem_graph.db"
            if cand.exists():
                target_db = cand

        if target_db and target_db.exists():
            try:
                conn = sqlite3.connect(str(target_db))
                cursor = conn.cursor()
                # Check if table is repos or nodes
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                tables = {r[0] for r in cursor.fetchall()}
                if "repos" in tables:
                    cursor.execute("SELECT repo_name, capability_types, summary FROM repos")
                    for name, caps_str, summary in cursor.fetchall():
                        caps = [c.strip() for c in (caps_str or "").split(",") if c.strip()]
                        records[name] = CollectiveRepoRecord(repo_name=name, capabilities=caps, summary=summary or "")
                elif "nodes" in tables:
                    cursor.execute("SELECT id, properties_json FROM nodes WHERE label = 'Repository'")
                    for r_id, p_json in cursor.fetchall():
                        props = json.loads(p_json)
                        name = props.get("name", r_id.split(":")[-1])
                        records[name] = CollectiveRepoRecord(repo_name=name, summary=props.get("tagline", ""))
                conn.close()
            except Exception:
                pass

        return records

    @classmethod
    def render_repo_ecosystem_block(
        cls,
        repo_name: str,
        records: Dict[str, CollectiveRepoRecord],
    ) -> str:
        """Renders passive ECOSYSTEM markdown for a target repository."""
        rec = records.get(repo_name, CollectiveRepoRecord(repo_name=repo_name))
        tier_title = TIER_NAMES.get(rec.stratum_tier, f"Tier {rec.stratum_tier}: Unclassified")

        lines = [
            f"### 🌐 Ecosystem Capability & Poset Role: `{repo_name}`",
            "",
            f"- **Lattice Stratum:** **{tier_title}**",
            f"- **Capabilities:** `{', '.join(rec.capabilities) if rec.capabilities else 'AUTONOMOUS_FACTORY_SERVICE'}`",
            "",
            "#### 🔗 Monotonic Ecosystem Links (Poset Semi-Lattice L, ⊑)",
        ]

        upstream = [r for r in records.values() if r.stratum_tier < rec.stratum_tier]
        downstream = [r for r in records.values() if r.stratum_tier > rec.stratum_tier]

        if upstream:
            lines.append("- **Upstream Foundations (Lower Stratum):**")
            for u in sorted(upstream, key=lambda x: x.stratum_tier)[:4]:
                u_tier = TIER_NAMES.get(u.stratum_tier, f"Tier {u.stratum_tier}").split(":")[0]
                lines.append(f"  - `{u.repo_name}` ({u_tier}) — {u.summary[:70] if u.summary else 'Core Foundation'}")

        if downstream:
            lines.append("- **Downstream Consumers (Higher Stratum):**")
            for d in sorted(downstream, key=lambda x: x.stratum_tier)[:4]:
                d_tier = TIER_NAMES.get(d.stratum_tier, f"Tier {d.stratum_tier}").split(":")[0]
                lines.append(f"  - `{d.repo_name}` ({d_tier}) — {d.summary[:70] if d.summary else 'Downstream Client'}")

        lines.append("")
        lines.append("> [!TIP]")
        lines.append("> Query the collective knowledge graph using `darkos feed` or `darkos status`.")

        return "\n".join(lines)

    @classmethod
    def render_collective_index_document(cls, records: Dict[str, CollectiveRepoRecord]) -> str:
        """Renders full master collective index markdown document."""
        lines = [
            "# Collective Intelligence & Ecosystem Index",
            "",
            "> Auto-generated by `darkos seed` from the multi-repository knowledge graph.",
            "",
            "---",
            "",
            "## 🏛️ Stratified Capability Hierarchy (Poset Semi-Lattice)",
            "",
        ]

        grouped: Dict[int, List[CollectiveRepoRecord]] = {}
        for r in records.values():
            grouped.setdefault(r.stratum_tier, []).append(r)

        for tier in sorted(grouped.keys()):
            tier_title = TIER_NAMES.get(tier, f"Tier {tier}: Specialized Domain")
            lines.append(f"### {tier_title}")
            lines.append("")
            lines.append("| Repository | Capabilities | Summary |")
            lines.append("| :--- | :--- | :--- |")
            for repo in sorted(grouped[tier], key=lambda x: x.repo_name):
                caps = ", ".join(f"`{c}`" for c in repo.capabilities) if repo.capabilities else "`SERVICE`"
                sum_text = repo.summary[:90] + ("..." if len(repo.summary) > 90 else "") if repo.summary else "Active Repository"
                lines.append(f"| **`{repo.repo_name}`** | {caps} | {sum_text} |")
            lines.append("")

        return "\n".join(lines)
