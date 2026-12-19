# 🌌 Dark Software Factory Operating System (DarkOS)

**The Universal Autonomous Operating System, Constitutional Kernel & Appliance Engine for High-Assurance Software Engineering**

```
   ██████╗  █████╗ ██████╗ ██╗  ██╗ ██████╗ ███████╗
   ██╔══██╗██╔══██╗██╔══██╗██║ ██╔╝██╔═══██╗██╔════╝
   ██║  ██║███████║██████╔╝█████═╝ ██║   ██║███████╗
   ██║  ██║██╔══██║██╔══██╗██╔═██╗ ██║   ██║╚════██║
   ██████╔╝██║  ██║██║  ██║██║ ╚██╗╚██████╔╝███████║
   ╚═════╝ ╚═╝  ╚═╝╚═╝  ╚═╝╚═╝  ╚═╝ ╚═════╝ ╚══════╝
```

---

## Overview: High-Assurance Autonomous Software Engineering

> **What ships today:** `darkos boot` is a test-driven repair loop MVP. Given a git repo with a failing test command it asks an LLM for whole-file patches, verifies with unmodified tests, and commits on green. Real now: offline-by-default container isolation, AST/secret scanner gate, cross-process kill switch (sentinel file), pytest-count verification, Anthropic/OpenAI-compatible clients, budgets, `--mock`. **Planned (not implemented):** spec -> plan decomposition, planner node, swarm of real LLM workers, supply-chain signing, IAM/personas (M76). Descriptions of full SDD lifecycles and Gear 3 swarms below are the design target.

The **Dark Software Factory** is a deterministic software engineering system where humans govern and, by default, approve every merge, and autonomous AI coding swarms operate with strict verification gates, formal specifications, and automated testing loops.

**DarkOS** provides the constitutional directives, multi-agent control runtime, and appliance packaging engine for high-assurance development. It enforces strict type safety, zero compiler warnings (`-Wall -Werror`), $\ge 90\%$ test coverage, continuous security hardening (Grade A), and hermetic virtualization.

---

## Foundational Architectural Pillars

```mermaid
flowchart TD
    Kernel["Constitutional Kernel (Tier 10: factory_instructions)"] --> Control["DarkOS Control Layer (Machinery, Roles, Runtime)"]
    Control --> Sandboxes["Hermetic CVM Containers & Bootable Live ISOs"]
    Control --> Swarms["Autonomous AI Swarms (AGY, Claude, Cursor, Pi, Codex)"]
    Control --> Knowledge["Sensory Ingestion (feed-brain-gh) & Anchor Seeder (seed-brain-gh)"]
    
    subgraph Execution_Loop ["Closed-Loop Autonomous Self-Repair"]
        Swarms --> TDD["Red-Green-Refactor Loop"]
        TDD --> Lint["AST Diff & Safety Officer"]
        Lint --> Commit["Auto-Journaling & Git Committer"]
    end
```

### 1. 🤖 Variable-Gear Autonomy (Clocked to Lights-Out)
Adjust autonomy dynamically between two extremes:
- **Gear 1 (Clocked Collaboration):** Interactive step-by-step pair programming with human sign-offs.
- **Gear 3 (Lights-Out Autonomous, Planned beyond the repair loop):** Hands-off autonomous swarms executing full SDD lifecycles, TDD synthesis, and self-healing error repair. Halts safely if $>3$ non-convergent iterations occur.

### 2. ⚡ Sub-30-Second Context Assimilation
Every DarkOS project maintains a standardized living memory topology (`.planning/` / `planning/`):
- `INTENT.md` — Confirmed user intent & signed go-ahead registers.
- `PROJECT.md` — Domain invariants, scope, and target personas.
- `ROADMAP.md` — High-level milestone tracks and phase progress.
- `STATE.md` — Real-time operational blockers and next immediate actions.
- `codebase/` — AST architecture, data flow, conventions, and test maps.
Any human engineer or AI coding agent assimilates complete project state in $< 30$ seconds.

### 3. 🛡️ Multi-Tier Verification & Toulmin Argumentation
Blind assertions and hallucinated progress are mathematically prohibited:
- **Self-Checking:** Executor agents self-verify code against strict unit contracts.
- **Peer Review:** Specialized subagents cross-check logic, security, and performance.
- **Toulmin Validation:** All assertions regarding state, progress, or performance must be substantiated by direct terminal execution logs (Claims, Evidence, Warrants, Backing, Qualifiers).

### 4. 📐 7-Stratum Bounded Poset Lattice $(L, \subseteq)$
Eliminates architectural circularity and deadlock across multi-repo ecosystems:
- **Tier 10:** Constitutional Kernel & Utilities (`factory_instructions`, `central_skills`)
- **Tier 20:** Compilers, Formal Logic & Domain Engines
- **Tier 30:** Knowledge Graphs, AST Harvesters & Data Storage
- **Tier 40:** Governance, Security Scanning & FinOps
- **Tier 50:** Autonomous AI Agent Swarms & Coordination
- **Tier 60:** Developer Tooling & CLI Utilities (`darkos`)
- **Tier 70:** User Interfaces, Visualizations & Web Presentation

### 5. 📦 Standard 42 PTIA (Prototypical Template Isolation)
Zero multi-line heredocs in shell scripts. Starter code, test suites, and configurations reside as first-class, lintable `.template` files in the Canonical Archetype Vault (`templates/archetypes/`). Scaffolding engines operate purely as declarative macro projectors (`{{PROJECT_NAME}}`, `{{SLUG}}`, `{{STRATUM_TIER}}`).

### 6. 💿 Standard 43 Appliance Engine & CVM Sandboxing
Package and deploy DarkOS anywhere:
- **Hermetic CVM Containers:** `darkos image build` packages `darkos/cvm:latest` and `darkos/appliance:latest` with pre-seeded factory DNA.
- **Bootable Live ISO Appliances:** `darkos iso build` generates bare-metal and hypervisor bootable operating system appliances (`darkos-cvm.iso`) with automated GRUB kickstart.
- **Zero-Touch Birth Lifecycle:** `darkos birth` detects workspace state on first boot, auto-scaffolds missing topology, audits compliance, and records replay traces.
- **Post-Birth Update Acquisition:** `darkos update` polls upstream remotes for updated standards and archetype templates, applying them non-destructively.

### 7. 🌐 Universal Agent Agnosticism & Cross-Platform Adaptability
DarkOS is completely agent-agnostic and platform-neutral:
- **Supported AI Agent Ecosystems:** Google Antigravity (AGY), Claude Code, Cursor, Pi, OpenCode, OpenAI Codex.
- **Cross-Platform OS Interoperability:** First-class POSIX execution across Linux, macOS (Darwin), and Windows Subsystem for Linux (WSL), with declarative PowerShell (`.ps1`) placeholders.

### 8. 🛡️ Enterprise GA: Automated OWASP Top 10 Auditing & Realist Ontologies
DarkOS v2.0.0 delivers mission-critical enterprise qualification:
- **Automated Security Probes:** Built-in 10-axis OWASP Top 10 penetration tester (`darkos security audit`) generating formal Toulmin reports.
- **Realist Ontologies & Semantic Triplestore:** Authoritative ISO/IEC 21838-2 BFO 2020 & 11 CCO modules with in-process Description Logic reasoner and native SPARQL 1.1 query engine.
- **Production Substrates:** Embedded Raft consensus for wave barrier execution and W3C OpenTelemetry distributed tracing.

---

## 🎮 Unified Command Cockpit (`darkos`)

DarkOS provides an intuitive, modular CLI suite for orchestrating factories, swarms, and appliances:

```bash
# 1. Real-Time Factory Telemetry & Triadic Status
darkos status

# 2. Autonomous Repository Initialization (PTIA Scaffolding)
darkos init /path/to/repo --name "New Engine" --tier 60 --executor docker

# 3. Test-Driven Repair Loop MVP (failing tests -> LLM patch -> verify -> Git Commit)
darkos boot --milestone 32 --executor docker

# 4. Cross-Repository Fleet Synchronization & Anchor Ingestion
darkos fleet sync --all --strict

# 5. Dual-Gate Self-Introspection & Complexity Forecasting
darkos introspect --gate pre-action

# 6. Container Image & Live ISO Appliance Packaging
darkos image build --tag darkos/cvm:latest
darkos iso build --output darkos-cvm-1.32.0.iso

# 7. First-Boot Birth Lifecycle & Upstream Update Sync
darkos birth --workspace /workspace --auto-update
darkos update --check-only

# 8. Mandatory Pre-Commit Changelog & Documentation Verification
darkos changelog verify
```

---

## 📊 Comparison Matrix: Traditional Development vs. Dark Factory OS

| Feature / Dimension | Traditional Human / AI Coding | Dark Software Factory OS (DarkOS) |
| :--- | :--- | :--- |
| **Autonomy Level** | Fractional / Chat Turn Prompts | Full Lights-Out (Gear 3) or Clocked (Gear 1) |
| **Context Retention** | Ephemeral chat logs / Context loss | Living `.planning/` memory ($< 30$s assimilation) |
| **Quality Gate** | Manual code reviews | Mandatory 4-tier verification & warnings ratchet |
| **Architecture Decay** | Unchecked entropy | Continuous self-introspection & automated ADR generation |
| **Multi-Repo Sync** | Manual copy-pasting / Breaking PRs | Non-destructive block anchors & monotonic lattice DAGs |
| **Agent Portability** | Locked to proprietary assistant | Universal Agent Agnostic (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`) |
| **Packaging & Initialization** | Manual setup scripts | Hermetic Docker image, bootable live ISO & automated first-boot initialization |
| **Evidence Standard** | Subjective text assertions | Toulmin empirical execution evidence & immutable replay logs |

---

## Getting Started & Deployment

Deploy a self-driving Dark Software Factory node in seconds:

```bash
# Clone the constitutional kernel
git clone https://github.com/darkoperatingsystem/darkos.git
cd factory_instructions

# Install DarkOS CLI in development mode (prioritizing Astral uv)
uv pip install -e .

# Verify 100% factory compliance
./scripts/verify_factory_compliance.sh .

# Bootstrap a new sovereign node
darkos init ./my_project --name "Quantum Bridge" --tier 20 --executor docker
```
