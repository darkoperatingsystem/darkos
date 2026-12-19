# Data Flow & Execution Lifecycle: Dark Software Factory OS (DarkOS)

## 1. Autonomous Factory Boot & Resilient Self-Repair Loop

```mermaid
sequenceDiagram
    participant Op as Human Operator / Intent
    participant Ingest as IntentIngestor (planning/INTENT.md)
    participant RT as FactoryRuntime & LangGraph Machinery
    participant Lead as LineLead (CodeSynthesizer)
    participant LLM as Multi-Tier Cascade & CircuitBreaker
    participant Safety as SafetyOfficer (AST & Path Filter)
    participant COW as CVMExecutor (Copy-on-Write Sandbox)
    participant Commit as GitCommitter (Standard 13 Journal)
    participant Hook as Hookback & Pre-Commit (Standard 44)

    Op->>Ingest: Confirm Intent / Go-Ahead Order
    Ingest->>RT: Ingest IntentContext (Milestone, Specs, Constraints)
    RT->>Lead: Initiate Synthesis / Repair Step
    Lead->>Lead: Capture SynthesisTransaction Snapshot Buffer
    Lead->>LLM: Request Code Patch (Cloud -> Local -> Offline Heuristic)
    LLM-->>Lead: Return Balanced JSON Code Diff
    Lead->>Safety: Send Candidate Code Diff & Target Paths
    Safety-->>Lead: Approve (Zero Path Traversal, Pure Scopes, Whitelisted Devices)
    Lead->>COW: Execute Tests in Ephemeral COW Container Sandbox
    alt Tests Pass (100% Green)
        COW-->>RT: Exit Code 0 (Test Pass Evidence)
        RT->>Commit: Trigger Atomic Git Commit
        Commit->>Hook: Execute darkos changelog verify & hookback.sh
        Hook-->>Commit: Pre-commit Verified (Grade A)
        Commit->>Commit: Append Standard 13 Journal & Execute Git Commit
    else Tests Fail / Non-Convergent
        COW-->>Lead: Failure Traceback / Stderr
        alt Iterations < Max (<= 3)
            Lead->>Lead: Re-synthesize Corrective Patch with Traceback Focus
        else Anti-Spinning Triggered (> 3 Oscillations)
            Lead->>Lead: Rollback Workspace to Pre-Mutation Snapshot
            Lead-->>RT: Halt Autonomous Run & Log Blocker in STATE.md
        end
    end
```

---

## 2. Multi-Repository Fleet Synchronization & Poset Propagation

```mermaid
sequenceDiagram
    participant CLI as darkos fleet sync
    participant Sync as FleetSynchronizer
    participant Lock as FleetLock (POSIX fcntl)
    participant Gate as Git Cleanliness Gate
    participant Tx as FleetTransaction (Rollback Buffer)
    participant Anchor as Non-Destructive Anchor Engine
    participant Target as Target Sovereign Node

    CLI->>Sync: Trigger Fleet Sync (source_root -> target nodes)
    Sync->>Gate: check_git_cleanliness(target_repo)
    alt Repository Has Uncommitted Modifications
        Gate-->>Sync: Dirty files detected
        alt skip_dirty=True (Default)
            Sync-->>CLI: Skip node with telemetry warning
        else require_clean=True
            Sync-->>CLI: Raise GitCleanlinessError (Abort)
        end
    else Repository Clean
        Gate-->>Sync: Clean working tree confirmed
        Sync->>Lock: Acquire FleetLock(target_repo)
        Lock-->>Sync: Lock acquired (exclusive access)
        Sync->>Tx: Begin FleetTransaction (record pre-mutation snapshot)
        Sync->>Anchor: Format & Inject Anchors (<!-- SEED_BRAIN_GH_START -->)
        Anchor->>Target: Write Non-Destructive Updates
        alt Sync Error or Anchor Corruption Detected
            Sync->>Tx: Trigger Transaction Rollback
            Tx->>Target: Restore original files & unlink new scripts
        else Sync Succeeded & Verified
            Tx->>Tx: Commit transaction (clear snapshots)
        end
        Sync->>Lock: Release FleetLock
        Sync-->>CLI: Report node sync status (changed=True/False)
    end
```

---

## 3. Triadic Cognitive Ecosystem Flow

```mermaid
flowchart LR
    FB["feed-brain-gh\n(Sensory Harvester)"] -->|AST Indices & Semantic Knowledge Graphs| FACTORY["factory_instructions\n(Constitutional Kernel)"]
    FACTORY -->|Standards (01-48) & DarkOS Control Kernel| CS["central_skills\n(Harmonized Swarm Vault)"]
    CS -->|128 Harmonized Skills| SB["seed-brain-gh\n(Motor Injection Effector)"]
    SB -->|<!-- SEED_BRAIN_GH_START -->\nNon-Destructive Fleet Anchors| TARGET["Sovereign Application Repositories\n(Tiers 10-70)"]
    TARGET -->|Sensory AST Telemetry Probe| FB
```
