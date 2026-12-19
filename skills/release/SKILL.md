---
name: release
description: Executes end-to-end, high-integrity releases across Dark Software Factory repositories. Audits pre-release gates, runs comprehensive test suites, verifies factory compliance, synchronizes changelogs and capability manifests, increments semantic tags, and executes atomic git commit and push.
author: Dark Software Factory Swarm
version: 1.0.0
category: Release Packaging & Deployment
tier: Tier 50 (Autonomous Swarms & Skills)
---

# 🚀 Universal Release Engine Skill (`release`)

The `release` skill codifies the complete, deterministic release protocol for the Dark Software Factory ecosystem (enforcing Tenet 44, Standard 44, Standard 45, and Standard 49). It eliminates manual release errors by coordinating multi-tier verification gates, changelog updates, capability synchronization, semantic version bumping, git tagging, and remote distribution.

---

## 🎯 Purpose & Scope

Use this skill whenever:
1. Completing an architectural milestone, phase, or feature set.
2. Cutting a production release or semantic version bump (`major`, `minor`, `patch`).
3. Running end-to-end release packaging with automated verification gates.
4. Synchronizing changelog, capabilities manifest, and git tags across the repository and remotes.

---

## 🛠️ The 7-Step Release Protocol

```mermaid
flowchart TD
    G1["1. Local Test Suite (100% Pass)"] --> G2["2. Factory Compliance Audit (Grade A)"]
    G2 --> G3["3. Capability Manifest Sync (Standard 43)"]
    G3 --> G4["4. Pre-Commit Changelog Sync (Standard 42)"]
    G4 --> G5["5. SemVer Increment & Git Staging"]
    G5 --> G6["6. Conventional Commit & Annotated Tag"]
    G6 --> G7["7. Remote Push & Verification Telemetry"]
```

### Step 1: Pre-Release Test Verification Gate
Execute all repository test suites locally using the fast Python toolchain (`uv`):
```bash
# Full test suite execution
uv run pytest test/ -q
```
*Invariant:* Never proceed if any test fails or errors. All tests must pass 100% green.

### Step 2: Factory Compliance Audit
Execute the factory standards compliance scanner:
```bash
# Standard 40 compliance audit
./scripts/verify_factory_compliance.sh .
```
*Invariant:* Must achieve `Grade A COMPLIANT` (11/11 audit checks passing).

### Step 3: Capability Manifest Synchronization
Audit and verify the machine-readable and human-readable capability manifests:
```bash
# Verify schema validity and integrity
darkos capabilities --verify
# Or via python runner
PYTHONPATH=src uv run python3 -m darkos.cli capabilities --verify
```
*Actions:*
- If new capabilities were added or modified, update `docs/capabilities.json` and `docs/CAPABILITIES.md`.
- Maintain summary counts: `total_capabilities`, `operational`, `beta`, `planned`.
- Ensure `CapabilityRegistry.query(status="PLANNED") >= 1` invariant is preserved.

### Step 4: Pre-Commit Changelog & Documentation Synchronization
Ensure zero documentation drift per Standard 42:
```bash
# Check changelog drift status
darkos changelog status
```
*Actions:*
- Append structured reverse-chronological entry to `docs/CHANGELOG.md` following [Keep a Changelog](https://keepachangelog.com/en/1.0.0/) format.
- Document added capabilities, changes, security mitigations, and verifiable test telemetry.
- Verify synchronization:
  ```bash
  darkos changelog verify
  ```

### Step 5: Semantic Version Increment
Determine the next semantic version based on changes:
- **Major (`v(X+1).0.0`):** Breaking architectural changes or ecosystem paradigm shifts.
- **Minor (`vX.(Y+1).0`):** Milestone completions, new capabilities, or backward-compatible feature additions.
- **Patch (`vX.Y.(Z+1)`):** Bug fixes, tooling modernizations, skill installations, or documentation syncs.

Verify current tag:
```bash
git describe --tags --abbrev=0
```

### Step 6: Atomic Git Staging & Conventional Commit
Stage modified files and commit with evidence:
```bash
git add -A
git commit -m "<type>(<scope>): <concise description of release> (<version>)"
```
*Allowed Types:* `feat`, `fix`, `refactor`, `chore`, `docs`, `perf`, `test`.

### Step 7: Annotated Tagging & Push
Create an annotated tag and push to remote:
```bash
# Create annotated tag
git tag -a <version> -m "Release <version>: <summary of release>"

# Push commit and tags atomically
git push origin <branch> --tags
```

---

## 🔒 Foundational Invariants

- **Inv-REL-01 (Pre-Release Test Gate):** All test suites must be executed and confirmed 100% green locally before staging or tagging.
- **Inv-REL-02 (Compliance Primacy):** Factory compliance audit (`./scripts/verify_factory_compliance.sh .`) must return Grade A.
- **Inv-REL-03 (Changelog Monotonicity):** Every release must have a corresponding entry in `docs/CHANGELOG.md` with verifiable test logs.
- **Inv-REL-04 (Manifest Synchronization):** `docs/capabilities.json` and `docs/CAPABILITIES.md` must accurately reflect all operational and planned capabilities.
- **Inv-REL-05 (Fast Toolchain Priority):** All test runners and CLI executions must prioritize Astral `uv` per Tenet 48 and Standard 49.
- **Inv-REL-06 (Global Distribution):** The `release` skill is maintained in `skills/release/SKILL.md` and synchronized to `~/.gemini/config/skills/release/`, `~/.agents/skills/release/`, and `~/.claude/skills/release/`.
