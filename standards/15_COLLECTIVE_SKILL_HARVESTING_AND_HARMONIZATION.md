# Standard 15: Universal Skill Harvesting & Central Harmonization 🌐📦

**Status:** MANDATORY  
**Lattice Tier:** Tier 10 ($\bot$ Infimum) / Tier 50 (Agent Swarms)  
**Applicability:** All Repositories, `feed-brain-gh`, `seed-brain-gh`, `central_skills`  
**Reference Implementations:** [`scripts/harvest_collective_skills.py`](../scripts/harvest_collective_skills.py), [`skills/darkseed/SKILL.md`](../skills/darkseed/SKILL.md)

---

## 1. Principle & Objectives

As the Dark Software Factory ecosystem grows, individual repositories and engineering swarms author domain-specific skills, slash-command handlers, and agent workflows. To prevent capability silos, fragmented duplication, and stagnant toolkits, **all scanned repositories must have their skills continuously harvested and harmonized into the Central Skills Repository (`central_skills`)**.

```mermaid
flowchart TD
    subgraph Fleet ["Dispersed Repositories"]
        R1["Repo A (skills/my-skill)"]
        R2["Repo B (.gemini/skills/ai-eval)"]
        R3["Repo C (.claude/skills/db-audit)"]
    end

    subgraph Sensory ["Sensory & Harvesting"]
        FB["feed-brain-gh (Scanner)"] --> HARVEST["Skill Harvesting Engine (harvest_collective_skills.py)"]
        R1 --> HARVEST
        R2 --> HARVEST
        R3 --> HARVEST
    end

    subgraph Central ["Central Intelligence Vault (Tier 10)"]
        HARVEST --> CS["central_skills Repository"]
        CS --> INDEX["skills/INDEX.md (Master Catalog)"]
    end

    subgraph Global ["Global Agent Environment"]
        CS -->|update_factory_principles.sh| GLOBAL["~/.gemini/config/skills/ & ~/.claude/skills/"]
        GLOBAL --> SWARM["Autonomous Swarms across All Repos"]
    end
```

---

## 2. Skill Discovery & Scanning Specification

The skill harvesting engine must search target repositories for agent skills across standard locations:
1. `skills/*/SKILL.md`
2. `.gemini/skills/*/SKILL.md`
3. `.claude/skills/*/SKILL.md`
4. `.gemini/config/skills/*/SKILL.md`
5. `.gemini/antigravity-cli/builtin/skills/*/SKILL.md`

### Parsing & Metadata Invariant
Every valid skill file must define valid YAML frontmatter:
```yaml
---
name: <skill-name>
description: <concise summary of purpose and trigger conditions>
---
```

---

## 3. Harmonization & Conflict Resolution Rules

1. **Namespace Preservation & Uniqueness:**
   If two repositories define skills with identical names:
   - If contents match (MD5 hash identical), the skill is deduplicated.
   - If contents differ, the higher-stratum or more recent version is preserved, and the variant is recorded with repository origin prefix (e.g. `repo-name--skill-name`).
2. **Central Registration:**
   Every harvested skill is placed in `${CENTRAL_SKILLS_DIR}/skills/<skill-name>/` with complete assets, scripts, and references.
3. **Master Catalog Indexing:**
   The harvesting engine automatically regenerates `${CENTRAL_SKILLS_DIR}/skills/INDEX.md` categorizing skills by lattice tier and capability domain.
4. **Global Symlink Propagation:**
   `update_factory_principles.sh` symlinks all harvested skills into `~/.gemini/config/skills/`, ensuring zero-latency discovery for all active agents.

---

## 4. Verification & Monotonicity Contract

- **Automated Check:** Run `python3 scripts/harvest_collective_skills.py --verify`
- **Zero Drift Guarantee:** No skill is removed without explicit deprecation notice and superseding reference.
- **Security Check:** All harvested scripts must pass static pattern scanning (zero unescaped pipe-to-shell patterns).
