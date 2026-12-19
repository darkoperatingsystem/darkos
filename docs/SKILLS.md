# Factory Agent Skills 🤖

Dark Software Factory provides specialized agent skills located in `skills/` and registered globally under `~/.gemini/config/skills/` and `~/.claude/skills/`.

---

## 1. Core Skill Directory

| Skill | Path | Description |
| :--- | :--- | :--- |
| **Dark Software Factory Orchestrator** | [`skills/dark-software-factory/SKILL.md`](../skills/dark-software-factory/SKILL.md) | Master autonomous orchestrator driving intent $\to$ TDD swarm $\to$ verification $\to$ hardening $\to$ release. |
| **Repository Fast Assimilation** | [`skills/repo-assimilation/SKILL.md`](../skills/repo-assimilation/SKILL.md) | Ingests `.planning/` context directory to assimilate repository state and invariants in $< 30$ seconds. |
| **Update Factory Principles** | `skills/update-factory-principles/SKILL.md` | Synchronizes updated tenets, standards, templates, and runtime skills across repositories and global paths. |
| **DarkSeed Collective Intelligence** | [`skills/darkseed/SKILL.md`](../skills/darkseed/SKILL.md) | Queries the multi-repo knowledge graph and injects collective wisdom, indexes, and passive directives. |
| **Changelog & Living Docs Sync** | [`skills/changelog-sync/SKILL.md`](../skills/changelog-sync/SKILL.md) | Inspects workspace changes, synchronizes living documentation across the repository, and updates `docs/CHANGELOG.md` before commits. |
| **Factory Report Generator** | [`skills/factory-report/SKILL.md`](../skills/factory-report/SKILL.md) | Introspects Dark Software Factory repositories, synthesizes exhaustive technical reports in Markdown/LaTeX, and compiles PDF documents. |
| **Universal Release Engine** | [`skills/release/SKILL.md`](../skills/release/SKILL.md) | Executes end-to-end, high-integrity releases across Dark Software Factory repositories with compliance assertions and semantic tagging. |

---

## 2. Using Agent Skills

Skills are auto-discovered by AI coding agents when working within factory repositories. To manually invoke or inspect a skill:

```bash
# Verify global skill registration
darkos scan --plane skills

# Harvest and synchronize skills across ecosystems
darkos harvest
```
