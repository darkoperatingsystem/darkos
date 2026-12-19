"""Discovery Report and Catalog Generators for DarkOS."""

import json
from typing import Any, Dict, List

from .models import AssimilationAction, DiscoveryReport, RepoHealth, StratumTier


class DiscoveryReporter:
    """Renders human-readable markdown reports and machine-ingestible JSON catalogs."""

    @staticmethod
    def to_json(report: DiscoveryReport, indent: int = 2) -> str:
        """Render JSON catalog formatted for feed-brain-gh and seed-brain-gh ingestion."""
        catalog: Dict[str, Any] = {
            "$schema": "darkos://schemas/discovery-catalog-v1.json",
            "version": "1.0.0",
            "metadata": {
                "scanned_root": report.scanned_root,
                "timestamp": report.timestamp,
                "hostname": report.hostname,
                "platform": report.platform,
                "summary": {
                    "total_items": report.total_items,
                    "git_repos": report.git_repos_count,
                    "clean_repos": report.clean_repos_count,
                    "dirty_repos": report.dirty_repos_count,
                    "non_git_projects": report.non_git_projects_count,
                    "dark_factory_aware": report.dark_factory_aware_count,
                    "total_disk_mb": round(report.total_disk_bytes / (1024 * 1024), 2),
                    "reclaimable_bloat_mb": round(report.total_bloat_bytes / (1024 * 1024), 2),
                },
                "language_distribution": report.language_counts,
                "tier_distribution": report.tier_counts,
                "domain_distribution": report.domain_counts,
            },
            "nodes": [item.to_dict() for item in report.items],
            "assimilation_plan": {
                "ready_for_direct_ingest": [
                    item.name for item in report.items if item.assimilation_action == AssimilationAction.DIRECT_INGEST
                ],
                "requires_cleanup_before_ingest": [
                    item.name for item in report.items if item.assimilation_action == AssimilationAction.CLEANUP_FIRST
                ],
                "requires_git_init": [
                    item.name for item in report.items if item.assimilation_action == AssimilationAction.GIT_INIT_REQUIRED
                ],
                "needs_dark_factory_structure": [
                    item.name for item in report.items if item.assimilation_action == AssimilationAction.NEEDS_STRUCTURE
                ],
            },
        }
        return json.dumps(catalog, indent=indent)

    @staticmethod
    def to_markdown(report: DiscoveryReport) -> str:
        """Render executive Markdown report with assimilation roadmap."""
        total_mb = round(report.total_disk_bytes / (1024 * 1024), 1)
        bloat_mb = round(report.total_bloat_bytes / (1024 * 1024), 1)

        lines: List[str] = [
            "# 🧭 DarkOS System Discovery & Assimilation Pre-Flight Report",
            "",
            f"**Scanned Root:** `{report.scanned_root}`  ",
            f"**Scan Timestamp:** `{report.timestamp}`  ",
            f"**Host Machine:** `{report.hostname}` (`{report.platform}`)  ",
            "",
            "---",
            "",
            "## 📊 Executive Inventory Summary",
            "",
            "| Metric | Count / Volume | Description |",
            "| :--- | :--- | :--- |",
            f"| **Total Entities Discovered** | `{report.total_items}` | Total software projects and repositories identified |",
            f"| **Git Repositories** | `{report.git_repos_count}` | Total version-controlled repositories |",
            f"| **Clean Repositories** | `{report.clean_repos_count}` | Clean working tree; ready for immediate ingest |",
            f"| **Dirty Repositories** | `{report.dirty_repos_count}` | Uncommitted deltas or untracked changes present |",
            f"| **Non-Git Projects** | `{report.non_git_projects_count}` | Code trees lacking `.git` version control |",
            f"| **Dark Factory Aware** | `{report.dark_factory_aware_count}` | Already wired with `.planning/` or factory config |",
            f"| **Total Disk Footprint** | `{total_mb} MB` | Approximate combined size of all projects |",
            f"| **Reclaimable Bloat** | `{bloat_mb} MB` | `node_modules`, `.venv`, and build caches |",
            "",
            "---",
            "",
            "## 🏛️ Capability Poset Lattice Breakdown (Strata Tiers)",
            "",
            "| Stratum Tier | Discovered Projects | Proportion |",
            "| :--- | :---: | :--- |",
        ]

        for tier_name, count in sorted(report.tier_counts.items(), key=lambda x: x[1], reverse=True):
            pct = round((count / max(report.total_items, 1)) * 100, 1)
            bar = "█" * int(pct // 5)
            lines.append(f"| {tier_name} | `{count}` | `{bar}` {pct}% |")

        lines.extend([
            "",
            "---",
            "",
            "## 📂 Recommended Domain Mapping (Taxonomy)",
            "",
            "| Domain | Count | Primary Types / Technologies |",
            "| :--- | :---: | :--- |",
        ])

        for dom, count in sorted(report.domain_counts.items(), key=lambda x: x[1], reverse=True):
            langs = [i.primary_language for i in report.items if i.recommended_domain == dom]
            unique_langs = sorted(list(set(langs)))[:4]
            lines.append(f"| `~/ecosystem/{dom}/` | `{count}` | {', '.join(unique_langs) or 'N/A'} |")

        lines.extend([
            "",
            "---",
            "",
            "## ⚠️ Immediate Action Items Prior to Ingestion",
            "",
        ])

        dirty_items = [i for i in report.items if i.git_health == RepoHealth.DIRTY]
        if dirty_items:
            lines.append("### 1. Repositories Requiring Commit / Stash Cleanup")
            lines.append("")
            lines.append("| Repository | Path | Uncommitted | Untracked | Stashes |")
            lines.append("| :--- | :--- | :---: | :---: | :---: |")
            for item in dirty_items:
                lines.append(
                    f"| **{item.name}** | `{item.path}` | `{item.git_uncommitted_count}` | `{item.git_untracked_count}` | `{item.git_stash_count}` |"
                )
            lines.append("")
        else:
            lines.append("✅ **All git repositories have clean working trees.** Zero uncommitted changes detected.\n")

        non_git = [i for i in report.items if not i.has_git]
        if non_git:
            lines.append("### 2. Standalone Projects Requiring Git Initialization")
            lines.append("")
            lines.append("| Project | Path | Primary Language | Recommended Action |")
            lines.append("| :--- | :--- | :--- | :--- |")
            for item in non_git:
                lines.append(f"| **{item.name}** | `{item.path}` | {item.primary_language} | Run `git init` or bundle |")
            lines.append("")

        lines.extend([
            "---",
            "",
            "## 📜 Complete Discovered Inventory Catalog",
            "",
            "| Name | Type | Language | Branch | Health | DF Aware | Action |",
            "| :--- | :--- | :--- | :--- | :---: | :---: | :--- |",
        ])

        for item in sorted(report.items, key=lambda x: x.name.lower()):
            health_badge = "🟢 CLEAN" if item.git_health == RepoHealth.CLEAN else ("🟡 DIRTY" if item.git_health == RepoHealth.DIRTY else "⚪ N/A")
            df_badge = "✅ YES" if item.is_dark_factory_aware else "❌ NO"
            lines.append(
                f"| **{item.name}** | {item.item_type.value} | {item.primary_language} | `{item.git_branch or 'N/A'}` | {health_badge} | {df_badge} | `{item.assimilation_action.value}` |"
            )

        lines.append("")
        return "\n".join(lines)
