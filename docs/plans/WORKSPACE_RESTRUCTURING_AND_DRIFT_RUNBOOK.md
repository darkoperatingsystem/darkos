# Operational Runbook: Pristine Workspace Restructuring & Periodic Drift Reconciliation 🚀🛠️

**Milestone:** v1.34.0 (Synchronized & Hardened)  
**Status:** PLAN RATIFIED & VALIDATED — **DEFERRED EXECUTION ONLY (DO NOT EXECUTE AUTOMATICALLY)**  
**Component:** `darkos.workspace.WorkspaceManager` & `darkos workspace` CLI  
**Related Standards:** [Standard 19 (Workspace Topology)](../../standards/19_WORKSPACE_TOPOLOGY_AND_ROUTING.md), [Standard 22 (Strict Relative Pathing)](../../standards/22_STRICT_RELATIVE_PATHING_AND_PORTABILITY.md), [Standard 28 (Sovereign Node Independence)](../../standards/28_SOVEREIGN_NODE_INDEPENDENCE_AND_AMBIENT_DARKOS_AWARENESS.md), [Standard 31 (CRMA)](../../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md), [Standard 44 (Pre-Commit Changelog)](../../standards/44_PRE_COMMIT_CHANGELOG_AND_DOCS_SYNCHRONIZATION.md), [Standard 45 (Capability Manifests)](../../standards/45_CONTINUOUS_CAPABILITY_MANIFEST_AND_MACHINE_PROCESSABLE_REGISTRY.md)

> [!IMPORTANT]
> **GOVERNANCE DIRECTIVE — DO NOT EXECUTE DIRECTORY REORGANIZATION AUTOMATICALLY:**
> This runbook is a fully evaluated, verified, and hardened architectural plan. It MUST NOT be executed autonomously or in the background. Execution of this restructuring requires explicit, interactive human operator review, scheduling, and approval.

---

## 1. Executive Summary & Strategy

Attempting in-place file moves (`mv`) within active developer environments like `~/src` introduces critical operational risks:
- Invalidation of active IDE workspaces, terminal sessions, and running background daemon processes.
- Invalidation of virtual environments (`.venv`) containing hardcoded absolute shebangs (`#!/home/<user>/src/...`).
- Copying gigabytes of stale build caches, abandoned scratch files, node_modules, and broken dependencies.
- Potential mid-flight script interruptions leaving the filesystem in a fragmented, corrupted state.

To solve this deterministically, DarkOS provisions a **clean, isolated ecosystem root** (e.g., `~/ecosystem`) populated directly from pristine remote git clones. The legacy directory (`~/src`) remains **completely untouched and intact**. Furthermore, a built-in drift detection engine enables periodic or ad-hoc audits to identify out-of-sync commits, uncommitted edits, and untracked environment secrets.

---

## 2. The 9 Canonical Semantic Domains

All 64+ ecosystem repositories map onto 9 semantic domains:

```mermaid
flowchart TD
    ECO["~/ecosystem/ (Root)"]
    ECO --> D1["data-science/ (4 Repos)"]
    ECO --> D2["cybersecurity/ (6 Repos)"]
    ECO --> D3["autonomous-ai/ (14 Repos)"]
    ECO --> D4["software-engineering/ (14 Repos)"]
    ECO --> D5["infrastructure-devops/ (9 Repos)"]
    ECO --> D6["hardware-iot/ (8 Repos)"]
    ECO --> D7["ontologies-semantics/ (5 Repos)"]
    ECO --> D8["systems-programming/ (2 Repos)"]
    ECO --> D9["media-rendering/ (2 Repos)"]
```

---

## 3. Step-by-Step Operator Runbook

### Step 1: Pre-Flight Drift & Git Cleanliness Audit
Before executing any provisioning, audit the current state of `~/src` against the target `~/ecosystem`:
```bash
# Terminal table view with git cleanliness check
darkos workspace drift --source-root ~/src --target-root ~/ecosystem

# Machine-readable JSON output for automated inspection
darkos workspace drift --source-root ~/src --target-root ~/ecosystem --json
```

**Pre-Flight Verification Checklist:**
- **Uncommitted Modifications (`⚠️ dirty files`):** Must be reviewed, stashed, or committed in `~/src` prior to migration.
- **Unpushed Commits (`⬆️ unpushed`):** Push commits to remote origins so remote cloning captures latest commits.
- **Environment Secrets (`🔑 env:`):** Note untracked `.env` or local configuration files to be ported.
- **Nested Repositories:** Ensure sub-nested repositories (e.g. `~/src/meta-meta/...` or `~/src/grok/...`) are correctly mapped via `WorkspaceManager.find_repo_in_source()`.

### Step 2: Provision Semantic Directory Hierarchy
Scaffold the 9 domain root folders non-destructively:
```bash
darkos workspace scaffold ~/ecosystem
```
*Guarantees: Pure directory creation (`mkdir -p`); touches zero existing files.*

### Step 3: Pristine Remote Cloning with Concurrency Protection
Clone pristine copies from GitHub remotes into their assigned domain folders, shielded by `FleetLock` advisory mutual exclusion:
```bash
# 1. Dry run simulation without disk mutations
darkos workspace clone --target-root ~/ecosystem --dry-run

# 2. Execute pristine remote cloning
darkos workspace clone --target-root ~/ecosystem
```
*Note: If a repository is not yet published to GitHub or is a private local prototype, the engine automatically falls back to cloning locally from `~/src`.*

### Step 4: Secret & Local File Porting
Using the drift report from Step 1, port required `.env` secrets into the target repositories:
```bash
# Example
cp ~/src/airflow/.env.example ~/ecosystem/infrastructure-devops/airflow/.env
```

### Step 5: Verification & Compliance Gate
Run compliance audits, capability verifications, and test passes inside the newly provisioned ecosystem:
```bash
# Verify factory compliance across key nodes
darkos audit ~/ecosystem/autonomous-ai/factory_instructions
darkos audit ~/ecosystem/autonomous-ai/central_skills
darkos audit ~/ecosystem/autonomous-ai/seed-brain-gh

# Verify capability manifests
darkos capabilities --verify

# Run full test suites
pytest ~/ecosystem/autonomous-ai/factory_instructions/test/
```

### Step 6: Periodic & Ad-Hoc Drift Monitoring
To ensure the ecosystem does not drift over time as development proceeds:
```bash
# Add to periodic cron or run on-demand
darkos workspace drift --source-root ~/src --target-root ~/ecosystem
```

---

## 4. Rollback & Fail-Safe Guarantees

Because `~/src` is never modified, renamed, or moved during this procedure:
- **Instant Rollback:** If any workflow in `~/ecosystem` fails, simply continue working in `~/src`. Zero downtime.
- **Zero Data Loss:** Uncommitted files, experimental stashes, and historical virtual environments in `~/src` remain completely preserved.
- **Decommissioning:** Only after days or weeks of verified success in `~/ecosystem` should `~/src` be archived or moved to `~/src_legacy_backup`.
