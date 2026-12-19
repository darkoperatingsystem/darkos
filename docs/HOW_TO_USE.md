# How to Use: Software Engineering Factory Instructions

## 1. Executive Summary
This repository provides the core standards, operational manual, templates, and automation tools for DarkOS (`70` capabilities in [`capabilities.json`](./capabilities.json): `6` `OPERATIONAL`, `59` `MECHANISM_VERIFIED`, `2` `SIMULATION`, `2` `PROTOTYPE`, `1` `WITHDRAWN`).

### Operational Today vs. Target Architecture / Roadmap
- **Operational Today (`6 / 70`; OPERATIONAL requires evidence grade E2, see `docs/CAPABILITIES.md`):** `darkos boot` runs as a **test-driven repair loop MVP** (whole-file LLM patches, AST/secret gate, unmodified test verification in offline-by-default containers, token/time/call budgets, cross-process kill switch, shipping green deltas to `factory/<milestone>-<phase>` for explicit human merge via `darkos approve`). Also built and tested (E1, MECHANISM_VERIFIED): `darkos doctor`, `darkos ontology propose` / `lint` / `reasoner verify`, `darkos intent firedrill --mock`, `./scripts/verify_factory_compliance.sh .`, `./scripts/local_ci.sh`, and `darkos capabilities --verify`.
- **Target Architecture / Roadmap:** Spec -> plan decomposition, planner node, SHA-256 test-lock synthesizer, real-LLM worktree worker swarm (`darkos swarm` coordinator is `MECHANISM_VERIFIED`; `--with-ontology` invokes the operational post-build ontology hook), Borg-style assimilation (`darkos assimilate`), supply-chain signing, and IAM/personas (M76).
- **Navigation:** [Worked Examples (`examples/README.md`)](../examples/README.md) • Spec-to-Ship Plan • Borg Assimilation Plan • [Architecture Blueprint](./ARCHITECTURE.md) • [Capabilities (`CAPABILITIES.md`)](./CAPABILITIES.md)

---

## 2. The DarkOS Unified Orchestrator CLI (`darkos`)

The unified CLI `darkos` operates as the primary command center across the Dark Software Factory ecosystem:

```bash
# 0. Preflight environment diagnostics & TDD repair loop MVP + merge gate
uv run darkos doctor
uv run darkos boot . --mock --milestone M1 --phase P1 --max-iterations 2 --executor subprocess
uv run darkos approve --list --repo .
uv run darkos approve --latest --target main --repo .

# 0b. Deterministic 8-stage intent fire drill (--mock required)
uv run darkos intent firedrill "Implement health endpoint" --mock --json

# 1. Display real-time telemetry cockpit
darkos status

# 2. Bootstrap an immediately functional Dark Factory node
darkos bootstrap /path/to/new/repo --name "my_node" --desc "Operational service"

# 3. Execute closed-loop ecosystem hookback
darkos hookback --mode sync

# 4. Audit repository compliance against all 50 standards (or run full local CI)
darkos audit
./scripts/verify_factory_compliance.sh .
./scripts/local_ci.sh

# 5. List codified factory standards
darkos standards

# 6. Motor: Inject collective synergy anchors via native darkos.seed engine
darkos seed

# 7. Sensory: Index repository into knowledge graph via native darkos.feed engine
darkos feed

# 8. Manage, validate, inspect, and harvest agent skills via native darkos.skills engine
darkos skill list
darkos skill validate
darkos harvest

# 9. Resolve DarkOS URI to filesystem path or GitHub URL (Standard 27)
darkos resolve darkos://software-engineering/feed-brain-gh

# 10. Workspace Topology, Scaffolding & Periodic Drift Audit (Standard 19)
darkos workspace scaffold ~/ecosystem
darkos workspace drift --source-root ~/src --target-root ~/ecosystem
darkos workspace clone --target-root ~/ecosystem
darkos workspace sync --target-root ~/ecosystem --source-root ~/src

# 11. Unified Ecosystem Inventory & Version Check (Check-only, zero writes)
darkos inventory
# Or via alias
darkos scan --plane all
darkos scan --json

# 12. Transactional Ecosystem Refresh & Synchronization
darkos refresh --dry-run
darkos refresh --all
darkos refresh --plane capabilities

# 13. Speculative Multi-Agent Swarm Coordinator (MECHANISM_VERIFIED + --with-ontology hook)
darkos swarm run --task "Synthesize lockless ring buffer" --workers 3
darkos swarm run --task "Implement health endpoint" --workers 3 --with-ontology
darkos swarm run --task "Implement fast parser" --json
darkos swarm status
darkos swarm preempt --reason "Operator emergency stop"

# 14. Multi-Repository Fleet Management & Self-Replication (Standard 14, 42, 46, 48)
darkos fleet status
darkos fleet sync --dry-run
darkos fleet verify --strict
darkos fleet replicate /path/to/new_node --archetype node --tier 60
darkos fleet replicate /path/to/cloned_node --source /path/to/existing_node --tier 40

# 15. Dynamic Poset Wave Scheduler & Task Dispatcher (Standard 11, 19, 47, 48)
darkos dispatch plan
darkos dispatch plan --format mermaid --domain sensory
darkos dispatch run audit --command "./scripts/verify_factory_compliance.sh ."
darkos wave run test --dry-run

# 16. Enterprise Security & OWASP Top 10 Penetration Audit (Standard 05 / Standard 41)
darkos security audit
darkos security audit --output security-reports/audit.md --strict
darkos security audit --json

# 17. Quarantined External Ingestion Subsystem (Standard 50)
darkos ingest crawl bsommers --limit 50
darkos ingest score --all
darkos ingest admit --harvest-skills --index-feed
darkos ingest sweep bsommers --limit 100 --dry-run

# 18. Autonomous Quarantine Remediation Engine (Standard 50)
darkos remediate plan <target>
darkos remediate plan <target> --json
darkos remediate plan <target> --output ./remediation_plan.json
darkos remediate scaffold <target>
darkos remediate scaffold <target> --dry-run
darkos remediate scaffold <target> --json
darkos remediate testgen <target>
darkos remediate testgen <target> --dry-run
darkos remediate testgen <target> --json

# 19. Ecosystem Substrate Bridges: Multi-Agent Routing, Bounded Invariant Logic & PostOffice mTLS (Milestone 65)
darkos route status
darkos route plan "Refactor parser AST" --rate-limited
darkos route context --topic "ontology" --limit 5
darkos ontology bil status
darkos ontology bil check spec.bil
darkos ontology bil translate domain.clif -o domain.logic
# Substrate lookups never compile anything; build a provider binary explicitly (registry-trusted checkouts only)
darkos substrate status verifier          # roles: verifier, translator, context, pki, router, bus
darkos substrate build verifier           # cargo build out-of-tree into the private cache
darkos substrate build pki --json         # go build
```

---

## 3. Bootstrapping a New Repository into a Dark Factory

To initialize any project repository with Dark Factory standards, functional codebase, and context directories:

```bash
# Via DarkOS CLI:
darkos bootstrap /path/to/your/project

# Or via raw script:
./scripts/bootstrap_repo.sh /path/to/your/project
```

This delivers:
- Immediately functional package (`src/<slug>/`) and 100% passing tests (`test/test_core.py`).
- First-class directories: `planning/`, `journal/`, `artifacts/`, `security-reports/`, `ontology/`.
- Closed-loop hookback engine (`scripts/hookback.sh`) and manifest (`planning/factory.config.json`).
- Pre-commit and pre-push verification git hooks (`.git/hooks/pre-commit`, `.git/hooks/pre-push`).

---

## 4. Synchronizing Factory Principles & Skills

To synchronize principles and register skills globally:

```bash
/path/to/factory_instructions/scripts/update_factory_principles.sh
```

---

## 5. Real-Time Telemetry Cockpit

To monitor factory operations in real time:

```bash
/path/to/factory_instructions/scripts/factory_status.sh
```

---

## 6. Autonomous AI Agent Operations

When an autonomous AI agent enters the project:
1. **Assimilate Context ($< 30\text{s}$):**
   - Read `.planning/STATE.md` to identify active milestone, focus, and immediate tasks.
   - Read `.planning/PROJECT.md` for non-negotiable invariants and domain scope.
   - Read `.planning/INTENT.md` to confirm verified intent and signed Go-Ahead order.
2. **Execute Workstream:**
   - Follow [Standard 01: Spec-Driven Development](../standards/01_SPEC_DRIVEN_DEVELOPMENT.md).
   - Follow [Standard 04: Testing & Verification Bar](../standards/04_TESTING_AND_VERIFICATION_BAR.md).
   - Follow [Standard 05: Security Hardening](../standards/05_SECURITY_SCANNING_AND_HARDENING.md).
   - Follow [Standard 10: Capability Lattice Poset](../standards/10_CENTRAL_SKILLS_AND_UTILITY_LAYER.md).
   - Follow [Standard 12: Incidental Tooling Preservation](../standards/12_INCIDENTAL_TOOLING_AND_PROCESS_ARCHAEOLOGY.md).
   - Follow [Standard 39: Continuous Self-Introspection & Dual-Gate Verification](../standards/39_DETERMINISM_REPRODUCIBILITY_AND_DUAL_GATE_INTROSPECTION.md) (`darkos introspect --gate planning` before planning, and `darkos introspect --gate action` before modifying files).
3. **Synchronously Update Context:**
   - Record completed work and updated next actions in `.planning/STATE.md`.
   - Preserve all incidental scripts in `scripts/incidental/` or `tools/` with archaeology headers.
   - Update `docs/REPLAY_PLAYBOOK.md`.

---

## 7. Unified Ecosystem Inventory & Refresh Workflows

DarkOS provides decoupled **Check-Only Inspection (`darkos inventory`)** and **Transactional Dependent Refresh (`darkos refresh`)** across the five core operational planes:

```mermaid
flowchart TD
    subgraph Inspection ["Phase 1: Zero-Write Multi-Plane Audit"]
        I1["darkos inventory / darkos scan"] --> F["Plane 1: Fleet Poset & Anchors"]
        I1 --> C["Plane 2: Capabilities AST & Drift"]
        I1 --> S["Plane 3: Agent Skills Vault"]
        I1 --> H["Plane 4: Ecosystem Hookback & Nodes"]
        I1 --> O["Plane 5: 4-Tier Realist Ontology"]
    end

    subgraph Refresh ["Phase 2: Orchestrated Dependent Refresh"]
        R1["darkos refresh --dry-run"] --> G["Pre-flight Cleanliness & Lock Gate"]
        G --> R2["darkos refresh (Live Transactional Execution)"]
        R2 --> S1["1. Fleet Synchronization"]
        R2 --> S2["2. Capabilities AST Reconciliation"]
        R2 --> S3["3. Agent Skills Harvesting"]
        R2 --> S4["4. Closed-Loop Hookback & Principles"]
    end

    Inspection -->|Review Findings| Refresh
```

### 7.1 Check-Only Inventory & Version Check
Audits assets, version drift, and integrity without writing or updating any files:
```bash
# Full 5-plane ecosystem scan (formatted dashboard)
darkos inventory

# Equivalent alias
darkos scan

# Filter audit to a specific operational plane
darkos scan --plane fleet
darkos scan --plane capabilities
darkos scan --plane skills
darkos scan --plane hookback
darkos scan --plane ontology

# CI/CD strict mode (fails with exit code 1 on any drift, corruption, or missing compliance)
darkos scan --strict

# Machine-readable JSON telemetry output
darkos scan --json
```

### 7.2 Subsequent Dependent Refresh & Synchronization
Coordinates two-phase transactional reconciliation across the ecosystem:
```bash
# 1. Preview changes without writing (Pre-flight dry-run audit)
darkos refresh --dry-run

# 2. Execute full live ecosystem refresh
darkos refresh

# 3. Synchronize a specific operational plane
darkos refresh --plane capabilities
darkos refresh --plane fleet

# 4. Strict cleanliness control (abort if any repository has uncommitted changes)
darkos refresh --require-clean
```

---

## 8. Auditing Compliance & Local CI

To audit whether a repository complies with all 51 factory standards:

```bash
./scripts/verify_factory_compliance.sh .
# Or target another repository:
./scripts/verify_factory_compliance.sh /path/to/your/project
```

To run the full local CI sequence (`uv run pytest -q`, `./scripts/verify_factory_compliance.sh .`, `uv run darkos capabilities --verify`, `uv run darkos changelog verify` and `uv run darkos docs verify`) before pushing:

```bash
./scripts/local_ci.sh
```

Counts that the docs state (version, tenets, standards, capabilities) are derived from their sources, not typed by hand. After adding a tenet, standard or capability, regenerate the README facts block and check the docs:

```bash
uv run darkos docs facts      # print the derived counts
uv run darkos docs generate   # rewrite the README facts block
uv run darkos docs verify     # fail on a stale block, a wrong count in a live doc, or a broken relative link
```

A line that must keep an old count (for example a historical note) can carry the marker `<!-- darkos-docs: historical -->`.

### 8.1 Empirical Compliance Rubric (Standard 38 / Tenet 38)
"Factory Compliance" is evaluated against **11 deterministic binary gates** verifying structural memory, living documentation, zero pipe-to-shell patterns, relative pathing (Standard 22), hookback automation, constitutional tenets ($\ge 48$ active), GSD independence, PTIA archetype vaults, changelog synchronization, machine-readable capability manifests, and 50 monotonic standards with zero collisions.

- **Grade A (Fully Compliant):** 11/11 gates passed (100% pass rate, 0 defects). Required for releases.
- **Grade B (Conditionally Compliant):** 9–10/11 gates passed (non-security warnings only). Release blocked.
- **Grade F (Non-Compliant):** < 9 gates passed or any security defect. All mutations halted.

---

## 9. Speculative Swarm Coordination, Diagnostics & TDD Repair Loop (`darkos boot`, `approve`, `doctor`, `swarm`, `intent`)

### 9.1 Environment Diagnostics (`darkos doctor`)
```bash
uv run darkos doctor
uv run darkos doctor --json
uv run darkos doctor --strict
```

### 9.2 TDD Repair Loop MVP & Human Merge Gate (`darkos boot` / `darkos approve`)
`darkos boot` is a bounded test-driven repair loop MVP (not yet a full spec-to-plan-to-ship factory; see the Spec-to-Ship Implementation Plan and [Worked Example 01](../examples/01_tdd_repair_loop.md)):
```bash
# Deterministic offline dry run (--mock returns empty patches; exits non-zero if tests fail)
uv run darkos boot . --mock --milestone M1 --phase P1 --max-iterations 2 --executor subprocess

# Bounded LLM run (also configurable via DARKOS_MAX_TOKENS, DARKOS_MAX_LLM_CALLS, DARKOS_MAX_SECONDS)
uv run darkos boot /path/to/repo --milestone M1 --phase P1 --max-tokens 8000 --max-llm-calls 4 --max-seconds 120

# Inspect and merge shipped factory/* branches via explicit human gate
uv run darkos approve --list --repo .
uv run darkos approve --latest --target main --repo .
```

### 9.3 Deterministic Intent Fire Drill (`darkos intent firedrill`)
Exercises the 8-stage synthetic pipeline using the deterministic mock driver (`--mock` is required):
```bash
uv run darkos intent firedrill "Implement health endpoint" --mock --json
```

### 9.4 Racing Speculative Workers (`darkos swarm` — `MECHANISM_VERIFIED`)
Coordinator, race, and preemption are deterministically verified (`MECHANISM_VERIFIED`); a swarm of real LLM workers is `PLANNED`. Passing `--with-ontology` invokes `run_post_build_ontology_hook` on success to write and lint `ontology/product_domain.{ttl,logic}`:
```bash
# Race speculative workers concurrently on a task description
darkos swarm run --task "Implement lockless ring buffer" --workers 3

# Run speculative race and invoke the post-build product ontology hook on success
darkos swarm run --task "Implement health endpoint" --workers 3 --with-ontology

# Race with custom timeout and machine-readable JSON telemetry
darkos swarm run --task "Synthesize AST validator" --timeout 15.0 --json
```

### 9.5 Inspecting Coordinator Status & Worker Archetypes
```bash
# Query active coordinator status and supported isolation layers
darkos swarm status
darkos swarm status --json
```

### 9.6 Out-of-Band Emergency Preemption
```bash
# Broadcast emergency preemption on event bus to abort all active speculative workers
darkos swarm preempt --reason "Operator manual abort"
darkos swarm preempt --causality-token "cau-1234" --reason "Task superseded"
```

---

## 10. Fleet Self-Replication & Autonomous Bootstrap Engine (Standard 14, 42, 46, 48)

DarkOS provides autonomous fleet node self-replication, archetype projection, and live repository cloning (`darkos fleet replicate`):

### 10.1 Minting a New Node from Archetype Template
```bash
# Mint a new node from the default 'node' archetype at Poset Tier 60
darkos fleet replicate /path/to/my_service --archetype node --name "my_service" --tier 60

# Preview node replication without writing files
darkos fleet replicate /path/to/my_service --archetype node --dry-run
```

### 10.2 Cloning an Existing Fleet Repository
```bash
# Clone a live repository with ephemeral file exclusion and fresh genesis journal
darkos fleet replicate /path/to/cloned_repo --source /path/to/existing_repo --tier 50

# Overwrite non-empty target directory
darkos fleet replicate /path/to/cloned_repo --source /path/to/existing_repo --force
```

### 10.3 Machine-Readable Telemetry
```bash
# Emit structured JSON telemetry for programmatic fleet automation
darkos fleet replicate /path/to/my_node --json
```

---

## 11. DarkLang DSL & Multi-Scale Execution IR (Standard 32)

DarkOS provides first-class syntax validation, AST compilation, and multi-scale temporal tracking for DarkLang manifests:

### 11.1 Validating and Inspecting Manifests
```bash
# Validate manifest syntax and invariant integrity
darkos lang validate manifest.dark

# Inspect compiled DarkIR intermediate representation in JSON
darkos lang inspect manifest.dark
```

### 11.2 Compiling to Target Runtimes
```bash
# Compile DarkLang into an executable POSIX shell script
darkos lang compile manifest.dark --target bash

# Compile DarkLang into structured JSON wire format
darkos lang compile manifest.dark --target json
```

### 11.3 Real-Time Multi-Scale Temporal Status
```bash
# Display multi-scale temporal horizon status table (Macro -> Meso -> Micro -> Nano)
darkos lang status manifest.dark
```

### 11.4 DarkLang Documentation Suite
- [DarkLang Language Specification](./DARKLANG_SPECIFICATION.md)
- [Why and What Do We Use This Language For?](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [When and in What Circumstances Do We Use This DSL?](./DARKLANG_WHEN_TO_USE.md)
- [Practical DarkLang Manifest Examples](./DARKLANG_EXAMPLES.md)

---

## 12. Dynamic Poset Semi-Lattice Task Dispatcher & Topological Wave Engine (`darkos dispatch` / `darkos wave`)

DarkOS provides mathematical topological wave scheduling and multi-repo task dispatching across the 9 canonical Poset semi-lattice domains (`darkos dispatch` or alias `darkos wave`):

### 12.1 Visualizing Topological Wave Schedules
```bash
# Display wave schedule in ASCII table format
darkos dispatch plan

# Export wave schedule as a Mermaid flowchart diagram
darkos dispatch plan --format mermaid

# Filter schedule to specific semantic domains or repositories
darkos dispatch plan --domain foundations sensory
darkos dispatch plan --repos darkos-core feed-brain-gh --format json
```

### 12.2 Executing Dispatched Tasks Across Waves
```bash
# Run task across all Poset waves concurrently per wave
darkos dispatch run test_audit --command "uv run pytest test/ -q"

# Preview dispatch execution plan with dry-run mode
darkos dispatch run compliance --dry-run

# Run with custom concurrency and fail-fast guarantees
darkos dispatch run build --concurrency 8 --timeout 300.0 --fail-fast

# Emit structured JSON execution telemetry
darkos dispatch run audit --dry-run --json
```

### 12.3 Dispatching Declarative DarkLang v3 Manifests (`darkos dispatch manifest`)
```bash
# Compile, statically verify SMT invariants, and dispatch a DarkLang v3 workflow
darkos dispatch manifest workflow.dark

# Simulate execution with pre-flight SMT verification (dry-run)
darkos dispatch manifest workflow.dark --dry-run

# Run with fail-fast circuit breaking disabled
darkos dispatch manifest workflow.dark --continue-on-error

# Output machine-readable JSON execution telemetry
darkos dispatch manifest workflow.dark --dry-run --json

# Alternative run invocation via --lang flag
darkos dispatch run --lang workflow.dark --dry-run
```

---

## 13. 4-Tier Realist Ontological Framework & Semantic Firewall (Standard 17, 30, 37)

### 13.1 Inspecting, Proposing & Linting Product Ontologies
```bash
# Check presence and readiness of 4-tier ontologies (BFO, CCO, DSF) and ontofire engine
darkos ontology status

# Propose product domain ontology (dry run without writing files)
darkos ontology propose --dry-run --json

# Write ontology/product_domain.ttl and ontology/product_domain.logic in target repo
darkos ontology propose --target-dir .

# Lint .logic axioms and verify DL consistency + SMT invariants
darkos ontology lint
darkos ontology reasoner verify

# Verify completeness of all canonical ontology files and OntoLogic SMT validity
darkos ontology verify

# Output machine-readable status
darkos ontology status --json
```

### 13.2 Spidering Fleet Ontologies
```bash
# Spider component repositories across fleet roots and seed Tier 4 schemas
darkos ontology spider --dry-run

# Spider specific root with maximum traversal depth
darkos ontology spider --root ~/ecosystem --max-depth 3
```

### 13.3 Ontological Firewall Verification & Auto-Repair (`darkos ontology firewall`)
```bash
# Validate target payload against default BFO/DSF ontologies and SHACL shapes
darkos ontology firewall planning/factory.config.json

# Validate against a custom SHACL shape
darkos ontology firewall /tmp/intent.json --shape shapes/intent.shacl.ttl

# Output structured Toulmin diagnostics in JSON
darkos ontology firewall /tmp/payload.json --shape shapes/poset_task.shacl.ttl --json

# Preview proposed RFC 6902 JSON Patch repairs without modifying file
darkos ontology firewall /tmp/bad_payload.json --shape shapes/intent.shacl.ttl --repair

# Apply RFC 6902 JSON Patch repairs in-place
darkos ontology firewall /tmp/bad_payload.json --shape shapes/intent.shacl.ttl --repair --in-place
```

### 13.4 DarkLang SHACL Invariant Solver Integration
In DarkLang manifests (`.dark`), declare formal SHACL shape invariants within the `intent` block:
```darklang
intent "FeatureIntent" {
    tier: 40
    horizon: meso

    invariants {
        assert conforms_to == "shapes/intent.shacl.ttl"
        assert shape == "dsf:FactoryIntentShape"
    }
}
```
The native DarkLang compiler verifies shape resolution during static analysis (`darklang check` or `darkos dispatch manifest`).

---

## 14. Embedded OCI Distribution Registry & Artifact Management (`darkos registry` / `darkos oci`)

DarkOS includes a zero-daemon, pure Python embedded OCI Distribution Specification (v1.0/v1.1) registry and content-addressable storage (CAS) engine.

### 14.1 Running the Embedded OCI HTTP Server
```bash
# Run embedded registry daemon on default port 5000
darkos registry serve

# Run on custom port and storage directory
darkos registry serve --port 5050 --dir /path/to/registry

# Run in background daemon mode
darkos registry serve --port 5000 --daemon
```

### 14.2 Pushing Artifacts and Images
```bash
# Push file or directory layer to local storage
darkos registry push /path/to/artifact.tar myapp/core:v1.0

# Push against remote or loopback HTTP registry
darkos registry push /path/to/app.tar myapp/core:v1.0 --registry-url http://127.0.0.1:5000
```

### 14.3 Listing Repositories & Tags
```bash
# List repositories and tags in human-readable table
darkos registry list

# List in JSON format
darkos registry list --json
```

### 14.4 Inspecting Manifests & Layers
```bash
# Inspect image manifest, config, and layer descriptors
darkos registry inspect myapp/core:v1.0

# Inspect manifest as JSON
darkos registry inspect myapp/core:v1.0 --json
```

### 14.5 Pulling Artifacts
```bash
# Pull layers from registry to destination path
darkos registry pull myapp/core:v1.0 /path/to/dest/
```

---

## 15. Cryptographic Artifact Signing & Pre-Execution Verification (`darkos sign` / `darkos verify-image`)

DarkOS provides automated supply-chain security using Sigstore Cosign-compatible detached signatures and Component PKI.

### 15.1 Signing an OCI Image Manifest
```bash
# Sign using default KeyStore Ed25519 identity
darkos sign myapp/core:v1.0

# Sign using custom private key and explicit creator metadata
darkos sign myapp/core:v1.0 --key /path/to/ed25519.key --creator "ReleaseEngineering"

# Sign against remote HTTP registry
darkos sign myapp/core:v1.0 --registry-url http://127.0.0.1:5000
```

### 15.2 Verifying an Artifact Signature
```bash
# Verify signature against trusted KeyStore anchor
darkos verify-image myapp/core:v1.0

# Verify using an explicit trusted public key file
darkos verify-image myapp/core:v1.0 --key /path/to/trusted.pub

# Output structured verification report as JSON
darkos verify-image myapp/core:v1.0 --json
```

### 15.3 Enforcing Signatures in DarkOS Boot
```bash
# Boot autonomous factory loop with fail-closed container signature enforcement
darkos boot --enforce-signatures --image darkos/cvm:latest
```

---

## 16. Software Bill of Materials (SBOM) Pipeline (`darkos sbom`)

DarkOS provides automated multi-substrate dependency extraction and SBOM generation adhering to CycloneDX 1.5 and SPDX 2.3 standards.

### 16.1 Generating an SBOM from Repository Lockfiles
```bash
# Generate CycloneDX 1.5 SBOM from current repository (uv.lock / Cargo.lock)
darkos sbom generate

# Generate SPDX 2.3 SBOM and save to file
darkos sbom generate --format spdx --output sbom.spdx.json

# Generate both CycloneDX and SPDX documents in JSON
darkos sbom generate --format both --json
```

### 16.2 Attaching an SBOM to an OCI Image
```bash
# Generate and attach CycloneDX SBOM to image manifest in registry
darkos sbom attach myapp/core:v1.0

# Attach SPDX SBOM against remote registry
darkos sbom attach myapp/core:v1.0 --format spdx --registry-url http://127.0.0.1:5000
```

### 16.3 Inspecting an Attached SBOM
```bash
# Inspect attached SBOM components summary
darkos sbom inspect myapp/core:v1.0

# Retrieve raw attached CycloneDX SBOM document as JSON
darkos sbom inspect myapp/core:v1.0 --json
```

---

## 17. SLSA Level 3 Build Provenance (`darkos provenance`)

DarkOS supports in-toto Statement v1 and SLSA Provenance v1.0 specifications with Ed25519 DSSE signed envelopes attached directly to OCI image manifests.

### 17.1 Generating & Attaching Build Provenance
```bash
# Attest active build state (captures git commit, tree hash, toolchain) and attach to image
darkos provenance attest myapp/core:v1.0

# Attest using a specific builder private key and custom build type
darkos provenance attest myapp/core:v1.0 --builder-key ~/.darkos/identities/builder.priv --build-type https://darkos.factory/buildtypes/appliance/v1
```

### 17.2 Verifying Build Provenance
```bash
# Verify attestation signature and manifest digest binding
darkos provenance verify myapp/core:v1.0

# Verify against specific builder public key and approved release git commit
darkos provenance verify myapp/core:v1.0 --builder-pub ~/.darkos/identities/builder.pub --commit 32a1b4c

# Output verified in-toto statement JSON
darkos provenance verify myapp/core:v1.0 --json
```

### 17.3 Inspecting Build Provenance Details
```bash
# Inspect builder identity, source commit, and toolchain metadata
darkos provenance inspect myapp/core:v1.0

# Dump raw DSSE envelope JSON
darkos provenance inspect myapp/core:v1.0 --json
```

---

## 18. Distributed Raft Consensus (`darkos raft`)

DarkOS provides an embedded, zero-dependency Raft consensus engine (Ongaro-Ousterhout 2014) for multi-node state machine replication, wave task execution barriers, and distributed locking.

### 18.1 Inspecting Local Raft Node Status
```bash
# Inspect current term, role, leader ID, and snapshot index
darkos raft status

# Output status as machine-readable JSON
darkos raft status --json
```

### 18.2 Inspecting Raft Log Entries & Snapshots
```bash
# View recent committed log entries and active snapshot watermark
darkos raft log --limit 20

# Output log entries as JSON
darkos raft log --json
```

### 18.3 Inspecting Cluster Peer Topology
```bash
# View configured cluster peers and required majority quorum
darkos raft cluster
```

### 18.4 Distributed Wave Barrier Locks & Poset Replication

DarkOS coordinates wave task stages and prevents split-brain execution across multi-node swarms via distributed wave barrier locks:

```python
from darkos.consensus.raft_client import RaftClient
from darkos.consensus.raft_wave_lock import DistributedWaveLock

# Acquire distributed wave lock backed by Raft quorum
lock = DistributedWaveLock("wave-1", "worker-node-1", raft_client, lease_ttl_ms=500)
ok, token = lock.acquire()
if ok:
    try:
        # Execute wave barrier tasks safely
        execute_wave_tasks("wave-1")
    finally:
        lock.release()
```

---

## 19. In-Process Core Platform Engines (`darkos feed`, `darkos seed`, `darkos skill`)

As of Milestone 58 (`v2.2.0`), DarkOS unifies sensory extraction, motor actuation, and agent skill harvesting into native in-process engines, eliminating multi-process subprocess overhead while preserving CRMA isolation and providing backward-compatibility shims.

### 19.1 In-Process Sensory Knowledge Graph Extraction (`darkos feed`)

Indexes repository AST structures, multi-build configurations (`pyproject.toml`, `Cargo.toml`, `package.json`, `Makefile`, `Dockerfile`), and synthesizes markdown/JSON dossiers without external subprocesses:

```bash
# Index current repository and display summary
darkos feed

# Index specific repository and output structured JSON
darkos feed /path/to/repo --json

# Export architecture dossier and SQLite graph database
darkos feed /path/to/repo --output-dir ./dossiers --db ./sensory_graph.db

# Bulk-index admitted fleet repositories into unified knowledge graph (Milestone 61)
darkos feed ingest-fleet --manifest ~/.cache/darkos/quarantine/admitted/admitted_fleet.json --db ~/.cache/darkos/feed/sensory_graph.db
```

**Python API:**
```python
from darkos.feed import SensoryGraphEngine, BulkSensoryIngester

# Single repository indexing
engine = SensoryGraphEngine()
digest = engine.index_repository(Path("/path/to/repo"), output_dir=Path("./dossiers"))
print(f"Indexed {digest.repo_name} ({digest.primary_language}) with {len(digest.exported_symbols)} symbols")

# Bulk fleet knowledge graph ingestion
ingester = BulkSensoryIngester(db_path=Path("~/.cache/darkos/feed/sensory_graph.db").expanduser())
summary = ingester.ingest_from_manifest(Path("~/.cache/darkos/quarantine/admitted/admitted_fleet.json").expanduser())
print(f"Ingested {summary.ingested_repos}/{summary.total_repos} repositories ({summary.total_symbols} symbols)")
```

### 19.2 Non-Destructive Motor Block Anchor Injection (`darkos seed`)

Injects collective synergy anchors non-destructively into markdown files (`.planning/codebase/ECOSYSTEM.md`) with code-fence (```) immunity, Poset lattice order preservation, and strict idempotency:

```bash
# Inject ecosystem synergy anchors into target repository
darkos seed /path/to/repo

# Verify anchor marker integrity and balance across all repository markdown files
darkos seed /path/to/repo --verify

# Seed collective index into docs/COLLECTIVE_INDEX.md
darkos seed /path/to/repo --index

# Output injection results as JSON
darkos seed /path/to/repo --json
```

**Python API:**
```python
from darkos.seed import CollectiveSyncEngine, AnchorParser

engine = CollectiveSyncEngine()
results = engine.inject_repository(Path("/path/to/repo"), block_id="ecosystem-synergy")
for r in results:
    print(f"[{r.action.value}] {r.block_id} -> {r.target_file}")
```

### 19.3 Canonical Agent Skill Management & Harvesting (`darkos skill`)

Provides catalog search, YAML frontmatter schema validation (Standard 15 / Standard 22 relative links), and deduplicated harvesting across ecosystem roots:

```bash
# List all registered skills in the catalog
darkos skill list

# Filter skills by category or keyword query
darkos skill list --category testing
darkos skill list --query security --json

# Inspect detailed schema and metadata for a specific skill
darkos skill show release

# Validate skill frontmatter and Standard 22 link rules
darkos skill validate ./skills/my-skill
darkos skill validate --strict

# Harvest and harmonize skills from ecosystem repositories into central_skills
darkos skill harvest --target-dir ./central_skills/skills --dry-run
darkos harvest

# Harvest and deduplicate skills across admitted fleet repositories (Milestone 61)
darkos skills harvest-fleet --manifest ~/.cache/darkos/quarantine/admitted/admitted_fleet.json --dry-run
```

```python
from darkos.skills import SkillCatalog, SkillHarvester, SkillValidator, FleetSkillHarvester

catalog = SkillCatalog()
skills = catalog.list(category="security")

# Harmonize skills across scan roots
report = SkillHarvester.harvest(target_dir=Path("./central_skills/skills"))

# Harvest and deduplicate skills from admitted fleet
fleet_harvester = FleetSkillHarvester()
summary = fleet_harvester.harvest_from_manifest(Path("~/.cache/darkos/quarantine/admitted/admitted_fleet.json").expanduser())
print(f"Scanned {summary.total_repos_scanned} repos, harmonized {summary.harmonized_count} skills")
```

---

## 20. Quarantined External Ingestion Subsystem (`darkos ingest`)

As part of Milestone 59 (Standard 50 / Tenet 49), DarkOS provides an isolated, read-only quarantine staging area and shallow-clone crawler for sweeping external GitHub user accounts or organizations before evaluation:

### 20.1 Crawling External Repositories into Quarantine
```bash
# Preview candidate repositories for an owner without cloning
darkos ingest crawl bsommers --dry-run

# Crawl up to 50 repositories into isolated quarantine workspace
darkos ingest crawl bsommers --limit 50

# Filter by primary language and include forks
darkos ingest crawl bsommers --language Python --include-forks

# Output crawl summary in structured JSON format
darkos ingest crawl bsommers --json
```

### 20.2 Inspecting Quarantine Workspace Status
```bash
# List all staged repositories, sanitization status, and active grades
darkos ingest status

# Query status formatted as JSON
darkos ingest status --json
```

**Python API:**
```python
from darkos.ingest import CrawlRequest, GitHubCrawler, QuarantineWorkspace

quarantine = QuarantineWorkspace()
crawler = GitHubCrawler(quarantine=quarantine)
summary = crawler.crawl(CrawlRequest(target="bsommers", limit=20))
print(f"Staged {summary.total_cloned} repositories safely inside {quarantine.root}")
```

### 20.3 6-Pillar Quality Scoring & Security Audit (`darkos ingest score`)
Evaluates quarantined repositories against the 100-point 6-pillar matrix (AST & Health, Testing Rigor, Documentation, Buildability, Security Hygiene, Taxonomy Relevance) and updates the quarantine manifest:

```bash
# Score a specific quarantined repository or directory
darkos ingest score ~/.cache/darkos/quarantine/my-repo

# Sweep and score all repositories staged in the quarantine workspace
darkos ingest score --all

# Output detailed scorecards as structured JSON
darkos ingest score ~/.cache/darkos/quarantine/my-repo --json

# Persist scorecards to a custom output file
darkos ingest score --all --output ./quarantine_scorecards.json
```

**Python API:**
```python
from darkos.ingest import QualityScorer, SecurityScanner

# Scan repository for secrets and insecure patterns
sec_score, verdict, findings = SecurityScanner.scan_repository(repo_path)

# Run full 6-pillar quality scoring engine
scorecard = QualityScorer.score_repository(repo_path)
print(f"Repo {scorecard.repo_name}: Grade {scorecard.grade} ({scorecard.total_score}/100 pts) - Admitted: {scorecard.admitted}")
```

### 20.4 Admission Threshold Gate & Selective Ingestion (`darkos ingest admit`)
Applies configurable quality thresholds (default: Grade B / $\ge 70.0$ pts), classifies candidate repositories into the 9 factory taxonomy domains, and selectively harvests agent skills and sensory knowledge graphs:

```bash
# Evaluate admission for a specific staged repository
darkos ingest admit ~/.cache/darkos/quarantine/my-repo

# Admit with custom quality grade threshold and selective skill harvesting
darkos ingest admit ~/.cache/darkos/quarantine/my-repo --min-grade B --harvest-skills

# Index sensory knowledge graph into darkos.feed upon admission
darkos ingest admit ~/.cache/darkos/quarantine/my-repo --index-feed

# Sweep and admit all qualifying quarantine repositories with JSON output
darkos ingest admit --harvest-skills --index-feed --json

# Dry-run preview of admission decisions without modifying files
darkos ingest admit --dry-run
```

**Python API:**
```python
from darkos.ingest import AdmissionGate, QuarantineWorkspace, TaxonomyClassifier

quarantine = QuarantineWorkspace()
gate = AdmissionGate(quarantine=quarantine, min_grade="B")

# Classify repository into 9 canonical taxonomy domains
classification = TaxonomyClassifier.classify(repo_path)
print(f"Primary Domain: {classification.primary_domain} (Confidence: {classification.confidence:.2f})")

# Evaluate admission and execute selective ingestion
decision = gate.admit_repository(
    target=repo_path,
    harvest_skills=True,
    index_feed=True,
)
print(f"Status: {decision.status.value} | Grade: {decision.grade} ({decision.score:.1f} pts)")
```

### 20.5 End-to-End Fleet Qualification Sweep (`darkos ingest sweep`)
Executes the full pipeline (`crawl` $\to$ `quarantine` $\to$ `score` $\to$ `gate` $\to$ `classify` $\to$ `admit` $\to$ `report`) across an entire developer account or organization in a single command:

```bash
# Execute safe dry-run sweep across an entire account and generate audit dossier
darkos ingest sweep <account> --limit 100 --dry-run --report docs/reports/FLEET_INGESTION_REPORT.md

# Run live fleet sweep with selective skill harvesting and sensory feed indexing
darkos ingest sweep bsommers --min-grade B --harvest-skills --index-feed

# Output fleet qualification metrics as structured JSON
darkos ingest sweep bsommers --limit 50 --json
```

**Python API:**
```python
from darkos.ingest import FleetPipeline

pipeline = FleetPipeline()
report = pipeline.run_sweep(
    target="bsommers",
    limit=100,
    dry_run=True,
)
print(f"Evaluated: {report.total_evaluated} repos | Admitted: {report.admitted_count} | Avg: {report.average_score:.1f}")

# Generate and persist Markdown audit dossier
dossier_markdown = report.generate_dossier()
```

### 20.6 Fleet Admission Exporter & Manifest Synchronizer (`darkos ingest export`)

Discovers, verifies, and exports qualified candidate repositories from quarantine staging into domain partitions, generating a machine-readable `admitted_fleet.json` manifest:

```bash
# Export all qualified repositories in quarantine to domain partitions
darkos ingest export --source ~/.cache/darkos/quarantine/bsommers --target-dir ~/.cache/darkos/quarantine/admitted

# Simulate export in dry-run mode (zero filesystem copies)
darkos ingest export --source ~/.cache/darkos/quarantine/bsommers --dry-run

# Output export manifest as structured JSON
darkos ingest export --source ~/.cache/darkos/quarantine/bsommers --json
```

**Python API:**
```python
from pathlib import Path
from darkos.ingest import AdmissionExporter

exporter = AdmissionExporter(min_grade="B", min_score=70.0)
manifest = exporter.export_fleet(
    source_root=Path("~/.cache/darkos/quarantine/bsommers"),
    target_dir=Path("~/.cache/darkos/quarantine/admitted"),
    dry_run=False,
)
print(f"Exported {manifest.total_exported} repositories across {len(manifest.domain_distribution)} domains:")
for domain, count in manifest.domain_distribution.items():
    print(f"  • {domain}: {count}")
```

---

## 21. Autonomous Quarantine Remediation Engine (`darkos remediate`)

Standard 50 mandates that quarantined repositories held in staging (e.g., Grade C assets) must not be discarded or left unmaintained. The Remediation Engine performs automated gap diagnosis across the 6 quality pillars (Testing, Docs, Lint, Architecture, Taxonomy, Security) and generates deterministic, point-elevating remediation recipes.

### 21.1 Deficit Diagnosis & Recipe Planning (`darkos remediate plan`)

Diagnoses point deficits and synthesizes targeted code generation and repair tasks to elevate repositories from Grade C/D to Grade B or Grade A:

```bash
# Diagnose deficits and generate remediation recipe plan for a repository
darkos remediate plan /path/to/quarantined-repo

# Generate plan and export structured recipe manifest to JSON
darkos remediate plan /path/to/quarantined-repo --json
darkos remediate plan /path/to/quarantined-repo --output ./remediation_plan.json

# Diagnose directly from quarantine staging by entry ID
darkos remediate plan candidate-repo-id --quarantine-dir ~/.cache/darkos/quarantine
```

**Python API:**
```python
from pathlib import Path
from darkos.remediate import RemediationPlanner

planner = RemediationPlanner()
plan = planner.analyze(Path("/path/to/quarantined-repo"))

print(f"Initial: {plan.initial_grade} ({plan.initial_score:.1f} pts)")
print(f"Projected: {plan.projected_grade} ({plan.projected_score:.1f} pts)")
for task in plan.tasks:
    print(f"Recipe [{task.task_type.value}]: +{task.expected_point_gain} pts -> {task.description}")
```

### 21.2 Autonomous Manifest, Packaging & Doc Synthesizer (`darkos remediate scaffold`)

Automatically resolves Pillar 4 (Buildability & Packaging) and Pillar 3 (Documentation) deficits by generating PEP 517/621 `pyproject.toml` manifests, `pytest.ini`, structured documentation (`README.md` $\ge 500$ chars, `docs/ARCHITECTURE.md`), and permissive `LICENSE` anchors without mutating functional source code:

```bash
# Execute scaffolding on a quarantined repository
darkos remediate scaffold /path/to/quarantined-repo

# Simulate scaffolding in dry-run mode (zero filesystem mutations)
darkos remediate scaffold /path/to/quarantined-repo --dry-run

# Output scaffold telemetry and detected dependencies as JSON
darkos remediate scaffold /path/to/quarantined-repo --json
```

**Python API:**
```python
from pathlib import Path
from darkos.remediate import RemediationScaffolder

scaffolder = RemediationScaffolder()
result = scaffolder.scaffold(Path("/path/to/quarantined-repo"), dry_run=False)

print(f"Generated {len(result.files_created)} files:")
for f in result.files_created:
    print(f"  • {f}")
print(f"Detected external dependencies: {result.dependencies_detected}")
```

### 21.3 AST-Driven Autonomous Test Suite Synthesizer (`darkos remediate testgen`)

Automatically resolves Pillar 2 (Testing & Verification Rigor) deficits by walking Python AST module exports (functions, classes, methods) to generate hermetic, runnable pytest test suites with `sys.path` isolation without mutating functional domain logic:

```bash
# Synthesize hermetic pytest suites for a quarantined repository
darkos remediate testgen /path/to/quarantined-repo

# Simulate test suite generation in dry-run mode
darkos remediate testgen /path/to/quarantined-repo --dry-run

# Output test generation telemetry as JSON
darkos remediate testgen /path/to/quarantined-repo --json
```

**Python API:**
```python
from pathlib import Path
from darkos.remediate import RemediationTestGen

testgen = RemediationTestGen()
result = testgen.generate(Path("/path/to/quarantined-repo"), dry_run=False)

print(f"Generated {len(result.test_files_created)} test files:")
for f in result.test_files_created:
    print(f"  • {f}")
print(f"Symbols covered: {len(result.symbols_tested)}")
```

### 21.4 Closed-Loop Remediation Runner & Fleet Sweep (`darkos remediate run` / `sweep`)

Executes the unified closed-loop remediation pipeline (`diagnose` $\to$ `scaffold` $\to$ `testgen` $\to$ `verify` $\to$ `rescore` $\to$ `admit`):

```bash
# Execute closed-loop remediation on a candidate repository
darkos remediate run /path/to/quarantined-repo

# Simulate closed-loop remediation without writing artifacts
darkos remediate run /path/to/quarantined-repo --dry-run

# Output remediation record as JSON
darkos remediate run /path/to/quarantined-repo --json

# Run fleet sweep across all quarantined staging repositories and export dossier
darkos remediate sweep --target-root ~/.cache/darkos/quarantine/bsommers --report docs/reports/REMEDIATION_REPORT.md

# Simulate fleet sweep in dry-run mode
darkos remediate sweep --target-root ~/.cache/darkos/quarantine/bsommers --dry-run
```

**Python API:**
```python
from pathlib import Path
from darkos.remediate import RemediationRunner

runner = RemediationRunner()

# Remediate single repository
record = runner.remediate_repo(Path("/path/to/quarantined-repo"), min_admit_score=70.0)
print(f"Initial: {record.initial_grade} ({record.initial_score:.1f}) -> Final: {record.final_grade} ({record.final_score:.1f})")
print(f"Status: {'ADMITTED' if record.admitted else 'HELD'} | Verified: {record.verified}")

# Fleet sweep
report = runner.run_sweep(target_root=Path("~/.cache/darkos/quarantine/bsommers"), dry_run=False)
print(f"Elevated {report.total_elevated}/{report.total_evaluated} repositories (Gain: +{report.average_score_gain:.1f} pts)")
dossier_markdown = report.generate_dossier()
```

---

## 22. Admitted Fleet Ingestion & Knowledge Graph Hookback (`darkos feed ingest-fleet`, `darkos skills harvest-fleet`, `darkos fleet converge`)

Milestone 61 bridges the quarantined fleet admission lifecycle into the live factory platform engines: `darkos.feed` (sensory knowledge graph) and `darkos.skills` (canonical agent skills vault), completing closed-loop fleet convergence.

### 22.1 Sensory Graph Fleet Ingestion (`darkos feed ingest-fleet`)

Bulk-indexes admitted repositories from an admission manifest or directory directly into the SQLite sensory graph:

```bash
# Ingest admitted fleet from manifest into sensory graph
darkos feed ingest-fleet --manifest ~/.cache/darkos/quarantine/admitted/admitted_fleet.json --db ~/.cache/darkos/feed/sensory_graph.db

# Ingest admitted fleet from directory tree
darkos feed ingest-fleet --admitted-dir ~/.cache/darkos/quarantine/admitted

# Simulate ingestion in dry-run mode
darkos feed ingest-fleet --manifest ~/.cache/darkos/quarantine/admitted/admitted_fleet.json --dry-run
```

### 22.2 Fleet Canonical Skill Harvesting (`darkos skills harvest-fleet`)

Discovers and harmonizes canonical skill definitions across admitted repositories into the centralized skills vault with SHA-256 deduplication:

```bash
# Harvest canonical skills from admitted fleet into vault
darkos skills harvest-fleet --admitted-dir ~/.cache/darkos/quarantine/admitted --vault-dir ../central_skills/skills

# Simulate harvesting in dry-run mode
darkos skills harvest-fleet --admitted-dir ~/.cache/darkos/quarantine/admitted --dry-run
```

### 22.3 Unified Fleet Knowledge Convergence Runner (`darkos fleet converge`)

Executes the complete closed-loop convergence pipeline: `export` $\to$ `feed ingest-fleet` $\to$ `skills harvest-fleet` $\to$ `dossier synthesis`:

```bash
# Execute full live fleet convergence and compile markdown dossier
darkos fleet converge \
  --source ~/.cache/darkos/quarantine/bsommers \
  --admitted-dir ~/.cache/darkos/quarantine/admitted \
  --manifest ~/.cache/darkos/quarantine/admitted/admitted_fleet.json \
  --db ~/.cache/darkos/feed/sensory_graph.db \
  --vault-dir ../central_skills/skills \
  --report docs/reports/FLEET_CONVERGENCE_REPORT.md

# Simulate fleet convergence in dry-run mode
darkos fleet converge --source ~/.cache/darkos/quarantine/bsommers --dry-run
```

**Python API:**
```python
from pathlib import Path
from darkos.fleet import FleetConvergenceRunner, FleetConvergenceConfig

config = FleetConvergenceConfig(
    source_root=Path("~/.cache/darkos/quarantine/bsommers"),
    admitted_dir=Path("~/.cache/darkos/quarantine/admitted"),
    manifest_path=Path("~/.cache/darkos/quarantine/admitted/admitted_fleet.json"),
    db_path=Path("~/.cache/darkos/feed/sensory_graph.db"),
    vault_dir=Path("../central_skills/skills"),
    report_path=Path("docs/reports/FLEET_CONVERGENCE_REPORT.md"),
    dry_run=False,
)

runner = FleetConvergenceRunner(config)
report = runner.run()

print(f"Convergence status: {report.status}")
print(f"Admitted repos: {report.total_repos_admitted} across {len(report.domain_breakdown)} domains")
print(f"Graph nodes: {report.graph_nodes_total} | Graph edges: {report.graph_edges_total}")
print(f"Skills vaulted: {report.skills_vaulted_total}")
dossier_text = report.generate_dossier()
```

---

## 23. Quarantine Storage Lifecycle, Disk Quotas & Retention (`darkos quarantine` / `darkos ingest quota`)

Milestone 62 introduces storage budgeting, quota tracking, eviction policies, and compaction archives for the quarantine staging cache (`~/.cache/darkos/quarantine/`) under Standard 50.

### 23.1 Real-Time Quarantine Storage Quota Tracking (`darkos quarantine quota`)

Inspects the quarantine staging tree, breaks down storage consumption by category (`admitted`, `archives`, `raw_crawls`, `scratch`, `other`), and evaluates usage against configurable size and entry budgets:

```bash
# Measure quarantine storage and evaluate default quota limits (10GB / 500 entries)
darkos quarantine quota

# Custom storage limit and warning threshold
darkos quarantine quota --max-size 5GB --max-entries 200 --warning-ratio 0.75

# Output structured telemetry in JSON format
darkos quarantine quota --json

# Direct alias through darkos ingest
darkos ingest quota
```

**Python API:**
```python
from pathlib import Path
from darkos.quarantine import QuarantineStorageTracker, QuarantineBudgetConfig

tracker = QuarantineStorageTracker()
metrics = tracker.measure()

print(f"Total quarantine size: {metrics.human_total_size} ({metrics.total_files} files, {metrics.total_entries} entries)")
for cat, m in metrics.category_metrics.items():
    print(f"  • {cat}: {m.human_size} ({m.entry_count} entries)")

# Evaluate against custom budget
config = QuarantineBudgetConfig(max_bytes=5 * 1024**3, max_entries=300)
report = tracker.evaluate_quota(metrics, config)
print(f"Quota status: {report.status} (Usage: {report.usage_bytes_percent:.1f}%)")
```

### 23.2 Policy-Driven Candidate Pruning & Eviction (`darkos quarantine prune`)

Safely cleans up rejected candidates (Grade D/F), expired crawls (`--older-than`), unindexed orphan workspaces, and temporary remediation scratch directories:

```bash
# Preview pruning of rejected Grade D and F candidates in dry-run mode (default)
darkos quarantine prune --evict-grades D,F

# Evict candidates older than 14 days and clean remediation scratch directories
darkos quarantine prune --older-than 14 --scratch --apply

# Prune unindexed orphan workspaces not present in manifests
darkos quarantine prune --orphans --apply

# Output structured pruning telemetry in JSON format
darkos quarantine prune --evict-grades D,F --json

# Direct alias through darkos ingest
darkos ingest prune --older-than 30
```

**Python API:**
```python
from darkos.quarantine import QuarantinePruner, PrunePolicy

pruner = QuarantinePruner()
policy = PrunePolicy(
    older_than_days=14,
    evict_grades=["D", "F"],
    prune_orphans=True,
    prune_scratch=True,
    dry_run=True,  # Set to False to execute deletion
)

summary = pruner.prune(policy)
print(f"Evaluated {summary.total_candidates} candidates -> Pruned: {summary.total_pruned} workspaces")
print(f"Space reclaimed: {summary.human_bytes_reclaimed} ({summary.total_files_removed} files)")
```

### 23.3 Cold Archive Compression & Restoration (`darkos quarantine archive` / `unpack`)

Compresses admitted and retained repositories into cold `.tar.gz` archives with SHA-256 integrity verification (`Inv-Archive-Integrity-62`) before source deletion, and safely restores archives with Tar Slip traversal protection (`Inv-Archive-Traversal-62`):

```bash
# Preview cold archiving of all admitted repositories (dry-run simulation)
darkos quarantine archive --all-admitted

# Compress admitted repositories in a specific domain partition and reclaim source space
darkos quarantine archive --all-admitted --domain fast_python --apply

# Compress a specific repository while retaining the uncompressed source
darkos quarantine archive --repo /path/to/quarantine/admitted/reasoning_engine/my_repo --keep-source --apply

# Output structured archive telemetry in JSON format
darkos quarantine archive --all-admitted --json

# Restore a cold archive into the default or target restoration directory
darkos quarantine unpack ~/.cache/darkos/quarantine/archives/fast_python/my_repo.tar.gz --target-dir /tmp/restored
```

**Python API:**
```python
from darkos.quarantine import QuarantineArchiver

archiver = QuarantineArchiver()

# Batch compress all admitted repos with SHA-256 verification and source removal
summary = archiver.archive_admitted(remove_source=True, dry_run=False)
print(f"Archived {summary.total_archives} repos, reclaimed {summary.human_space_saved} (ratio: {summary.average_compression_ratio:.1%})")

# Unpack archive safely with path traversal protection
restored_path = archiver.unpack_repo(
    archive_path=summary.records[0].archive_path,
    target_dir="/tmp/restored"
)
print(f"Restored repository to: {restored_path}")
```

### 23.4 End-to-End Quarantine Lifecycle Manager (`darkos quarantine clean`)

Coordinates the complete retention maintenance pipeline in a single unified command (`measure` $\to$ `prune` $\to$ `archive` $\to$ `post-measure` $\to$ `report`):

```bash
# Preview complete maintenance run in dry-run simulation mode (default)
darkos quarantine clean --evict-grades D,F --scratch --archive-admitted

# Execute maintenance with candidate eviction, scratch cleaning, and admitted cold archiving
darkos quarantine clean --evict-grades D,F --scratch --archive-admitted --apply

# Execute maintenance driven by a declarative JSON policy manifest
darkos quarantine clean --policy planning/quarantine_policy.json --apply

# Output complete before/after lifecycle telemetry in JSON format
darkos quarantine clean --policy planning/quarantine_policy.json --json
```

**Python API:**
```python
from darkos.quarantine import QuarantineLifecycleManager, LifecyclePolicy, PrunePolicy

manager = QuarantineLifecycleManager()

# Define declarative maintenance policy
policy = LifecyclePolicy(
    prune=PrunePolicy(older_than_days=14, evict_grades=["D", "F"], prune_scratch=True),
    archive_admitted=True,
    dry_run=False,
)

report = manager.run(policy)
print(report.human_summary())
print(f"Total storage reclaimed: {report.human_total_reclaimed}")
```

---

## 24. Cognitive Code Repair & Generative Refactoring Bridge (`darkos repair`)

Bridges quality scoring and remediation with autonomous cognitive LLM loops to perform semantic bug repair, type annotations, and AST syntax repairs on remaining Grade D/F repositories.

### 24.1 Deficit AST Diagnostics & Prompt Synthesis (`darkos repair plan`)

Inspects candidate source code with Python `ast.parse` and semantic visitors to localize syntax errors, import anomalies, and type annotation deficits, synthesizing token-budgeted repair prompt payloads:

```bash
# Diagnose deficits and generate a cognitive repair plan
darkos repair plan /path/to/quarantine/candidate_repo

# Output repair plan with prompt payloads in JSON format
darkos repair plan /path/to/quarantine/candidate_repo --json

# Save repair plan payload to a JSON file for downstream cognitive runners
darkos repair plan /path/to/quarantine/candidate_repo --output repair_plan.json
```

**Python API:**
```python
from darkos.repair import ASTDeficitDiagnoser, RepairPromptSynthesizer

# Diagnose deficits in repository
diagnoser = ASTDeficitDiagnoser("/path/to/repo")
deficits = diagnoser.diagnose_all()
for d in deficits:
    print(f"[{d.deficit_type.value}] {d.file_path}:{d.line_number} -> {d.message}")

# Synthesize prompt payloads
synthesizer = RepairPromptSynthesizer("/path/to/repo")
plan = synthesizer.synthesize_plan()
print(plan.human_summary())
```

### 24.2 Sandboxed Cognitive Code Repair Loop (`darkos repair run`)

Executes the iterative compiler/test repair loop within an ephemeral Copy-on-Write (COW) sandbox (`Inv-Repair-Sandbox-63`) using pluggable LLM inference engines (local Ollama or deterministic mock fallback):

```bash
# Preview code repair in simulation/dry-run mode (default)
darkos repair run /path/to/quarantine/candidate_repo

# Apply verified code repairs directly to repository
darkos repair run /path/to/quarantine/candidate_repo --apply

# Run repair loop using a local Ollama model with custom retry limits
darkos repair run /path/to/quarantine/candidate_repo --provider ollama --model qwen2.5-coder:7b --max-retries 3 --apply

# Output execution summary in JSON format
darkos repair run /path/to/quarantine/candidate_repo --json
```

**Python API:**
```python
from darkos.repair import CognitiveRepairEngine, MockRepairDriver, OllamaDriver

# Run sandboxed repair with deterministic mock driver or local Ollama
engine = CognitiveRepairEngine("/path/to/repo", driver=MockRepairDriver(), max_retries=3)
summary = engine.repair_repository(apply=True, dry_run=False)

print(summary.human_summary())
for rec in summary.records:
    print(f"[{rec.status}] {rec.file_path}: {rec.attempts} attempts")
```

### 24.3 Dual-Gate AST & Adversarial Verification Gate (`darkos repair verify`)

Adversarially validates candidate workspaces across four strict gates (AST syntax compilation, Standard 05 security hygiene against dynamic execution and shell injection, type consistency, and optional regression test suites):

```bash
# Verify workspace across structural, security, and type consistency gates
darkos repair verify /path/to/quarantine/candidate_repo

# Run verification in strict mode (fails on warnings such as missing return annotations)
darkos repair verify /path/to/quarantine/candidate_repo --strict

# Run verification including pytest test execution
darkos repair verify /path/to/quarantine/candidate_repo --run-tests

# Output structured gate results in JSON format
darkos repair verify /path/to/quarantine/candidate_repo --json
```

**Python API:**
```python
from darkos.repair import RepairVerifier

# Adversarially verify repository or module
verifier = RepairVerifier("/path/to/repo", strict=False)
report = verifier.verify(run_tests=True)

print(report.human_summary())
if report.verdict != "PASS":
    for name, gate in report.gates.items():
        if gate.issues:
            print(f"Gate {name} issues: {gate.issues}")
```

### 24.4 Autonomous Fleet Code Repair Sweep (`darkos repair sweep`)

Orchestrates end-to-end cognitive code repair across multi-repo quarantine roots, integrating deficit diagnosis, COW-sandboxed LLM iterative synthesis, and adversarial verification gates:

```bash
# Preview fleet-wide repair sweep in dry-run simulation mode
darkos repair sweep ~/.cache/darkos/quarantine/raw_crawls

# Apply repairs and write markdown report
darkos repair sweep ~/.cache/darkos/quarantine/raw_crawls --apply --report docs/reports/COGNITIVE_REPAIR_REPORT.md

# Run sweep with local Ollama model in strict verification mode
darkos repair sweep /path/to/quarantine --provider ollama --model qwen2.5-coder:7b --strict --apply

# Output sweep summary in JSON format
darkos repair sweep /path/to/quarantine --json
```

**Python API:**
```python
from darkos.repair import FleetRepairPipeline, OllamaDriver, MockRepairDriver

# Initialize pipeline
pipeline = FleetRepairPipeline("/path/to/quarantine/raw_crawls", driver=MockRepairDriver(), strict=False)

# Discover candidate repositories
candidates = pipeline.discover_candidates()
print(f"Discovered {len(candidates)} candidate repositories")

# Execute repair sweep
summary = pipeline.sweep(apply=True, dry_run=False, run_tests=True)
print(summary.human_summary())
```

## Running the Test Suite

- `uv run pytest -q` runs the default suite. Tests marked `live` are deselected by default (`addopts = "-m 'not live'"` in `pyproject.toml`).
- `uv run pytest -m live -q` runs the live substrate tests (for example `test_live_wire_ecosystem_substrates_execution`). They need sibling ecosystem checkouts under `DARKOS_ECOSYSTEM_ROOT` (default `~/ecosystem`), including `ontologies-semantics/bil/examples/mutex_protocol.bil`. A missing checkout skips the test rather than failing.
- The default suite is hermetic: each test gets empty DarkOS state, cache and ecosystem roots (`DARKOS_HOME`, `DARKOS_CACHE_DIR`, `DARKOS_ECOSYSTEM_ROOT` under a per-test temp dir), and the native binaries (`darklang`, `ontofire`, `ontologic`) are hidden. On a clean checkout with no native binaries it gives 0 failures.
- Tests that need a binary carry `@pytest.mark.native("darklang")` (or `"ontofire"`, `"ontologic"`) and skip with a reason when it is missing. Set `DARKOS_REQUIRE_NATIVE=darklang` (comma-separated, or `all`) to make a missing binary fail instead; `./scripts/local_ci.sh` builds darklang and sets it. Run only that tier with `uv run pytest -m native -q`.
- Fire-drill end-to-end tests also carry `drill` (`uv run pytest -m drill -q`).
- `DARKOS_TEST_SHUFFLE_SEED=<n> uv run pytest -q` runs the suite in a seeded random order; `local_ci.sh` runs one randomized pass in report-only mode.

## Security Defaults & Environment Variables

### Execution isolation fails closed

When no sandbox (Docker or CVM) is available, `ExecutorFactory.get_executor("auto")` raises `IsolationUnavailable` instead of silently running commands on host `/bin/sh`. `CVMExecutor` and `get_executor` default to `fallback_on_error=False`, and role execution (`roles.py`) with no executor injected fails the same way.

To run on the host, the operator must opt in explicitly, either with the environment variable or with `allow_host=True` passed to `get_executor`:

```bash
DARKOS_ALLOW_HOST_EXEC=1 darkos boot --executor auto
```

`SubprocessExecutor` runs argv lists without a shell. Plain strings are parsed to argv, and only strings wrapped in `TrustedHostCommand` run through `/bin/sh`. Executor types live in `src/darkos/isolation/executor_types.py` and are re-exported from `executor.py`.

### PostOffice envelopes: signing, replay and plaintext

Tier 4 PostOffice envelopes are signed with HMAC-SHA256 by `src/darkos/mesh/postoffice_signing.py` using the secret from `$DARKOS_POSTOFFICE_SECRET` (at least 32 characters) or the per-install keystore file. Every envelope carries a `ts` and `nonce` inside the signed body; receivers reject envelopes older or newer than 300 seconds and any nonce they have already seen, so peers need synchronized clocks and the same secret.

Sending over the network without mutual TLS is refused. To allow it (for example on an isolated test network), opt in explicitly:

```bash
DARKOS_ALLOW_PLAINTEXT_POSTOFFICE=1 darkos ...
```

### Untrusted command execution

DarkOS never passes repository- or cluster-supplied command strings to a shell. They are split with `shlex` and must start with an allowlisted program (default: `pytest` only).

| Component | Default | Opt in |
| :--- | :--- | :--- |
| `ExternalLifecycleRunner.execute_waves` | Refuses to run steps unless given an isolated `executor=` (e.g. `CVMExecutor`) | `ExternalLifecycleRunner(allow_host_execution=True)` for trusted repos; `allowed_programs={"pytest", "cargo"}` to widen the allowlist |
| `darkos-operator` / `darkos operator run` | Does not run `DarkOSWaveTask` commands; tasks finish `FAILED` with `exitCode: 126` | `--enable-exec --allow-program pytest [--allow-program NAME ...]` |

### Filesystem locations

| Variable | Default | Holds |
| :--- | :--- | :--- |
| `DARKOS_CACHE_DIR` | `~/.cache/darkos` | Quarantine (`quarantine/`), admitted fleet manifest, feed database |
| `DARKOS_HOME` | `~/.darkos` | OCI registry, Raft log, identity keystore, telemetry spool |
| `DARKOS_ECOSYSTEM_ROOT` | `~/ecosystem` | Root of the sibling repository fleet; `ontofire` and `ontologic` are also looked up here |
| `DARKOS_KEYSTORE_DIR` | `$DARKOS_HOME/identities` | Overrides the keystore location only |
| `ONTOFIRE_BIN` | `ontofire` on `PATH`, else `$DARKOS_ECOSYSTEM_ROOT/ontologies-semantics/ontological-firewall/target/{release,debug}/ontofire` | The ontological firewall binary |
| `ONTOLOGIC_BIN` | `ontologic` on `PATH`, else the newest `$DARKOS_ECOSYSTEM_ROOT/ontologies-semantics/OntoLogic/dist/ontologic-v*-linux-x86_64/bin/ontologic` | The OntoLogic compiler |
| `MAD_BIN` | `mad` on `PATH`, else `$DARKOS_ECOSYSTEM_ROOT/autonomous-ai/mad` (`target/{release,debug}/mad` or `bin/mad`) | The `mad` multi-agent intelligent router binary |
| `BIL_BIN` / `BILZ_BIN` | `bil`/`bilz` on `PATH`, else `$DARKOS_ECOSYSTEM_ROOT/ontologies-semantics/bil` | The Tier 20 Bounded Invariant Logic (`bil`/`bilz`) verifier |
| `CLIF2ONTOLOGIC_BIN` | `clif2OntoLogic` on `PATH`, else `$DARKOS_ECOSYSTEM_ROOT/ontologies-semantics/clif2OntoLogic` | The Common Logic (`.clif`) to OntoLogic (`.logic`) translator |

Empty values are treated as unset.

### Releasing

The package version lives only in `src/darkos/__init__.py` (`__version__`). When cutting a release, bump it in the same commit that adds the `## [vX.Y.Z]` heading to `docs/CHANGELOG.md`; `test_darkos_metadata` enforces that they match.
