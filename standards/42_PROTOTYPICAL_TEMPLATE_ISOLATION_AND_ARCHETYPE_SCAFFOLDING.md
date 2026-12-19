# Standard 42: Prototypical Template Isolation & Archetype Scaffolding (PTIA)

## 1. Context & Motivation
Traditional software scaffolding and repository initialization scripts frequently embed multi-hundred-line source code heredocs, escaped string literals, and hardcoded test fixtures inside shell scripts (`bootstrap_repo.sh`) or procedural source files (`init.py`). 

This practice introduces severe architectural debt:
1. **Zero Syntax Highlighting & Tooling Support:** Embedded heredocs cannot be linted, type-checked, or formatted by standard language tooling.
2. **Escaping & Injection Vulnerabilities:** Shell parameter expansions within nested heredocs risk syntax corruption or command injection.
3. **Duplication & Drift:** Updates to core starter code require updating string literals across multiple procedural generators.
4. **Violation of Separation of Concerns:** Orchestration scripts must orchestrate file systems and parameters, not serve as code container repositories.

Standard 40 mandates **Prototypical Template Isolation & Archetype Scaffolding**: operational starter templates, functional baseline code, and architectural documents must reside as standalone, testable, and lintable prototype files in dedicated archetype directories. Scaffolding engines operate strictly as parameter projection and substitution transformers.

---

## 2. Foundational Invariants

### Inv-PTIA-01: Prohibition of Embedded Multi-Line Code Heredocs
Bootstrapping shell scripts, CLI commands, and procedural orchestration modules are strictly prohibited from defining operational source code (Python, Rust, C, SQL, TOML, YAML) as multi-line heredocs or raw inline strings exceeding single-line stubs.

### Inv-PTIA-02: Dedicated Archetype Template Isolation
Every factory ecosystem must maintain a dedicated, first-class template vault (`templates/archetypes/<kind>/`):
- `templates/archetypes/node/`: Standard Dark Factory operational repository archetype.
- `templates/archetypes/service/`: Microservice / agent cluster archetype.
- `templates/archetypes/cli/`: Standalone Rust/C CLI binary archetype.

Each file in the archetype repository ends with `.template` and contains pure, syntactically valid source or markdown annotated with standard declarative macro placeholders.

### Inv-PTIA-03: Deterministic Macro Substitution
Template parameterization must use explicit, deterministic double-brace macros:
- `{{PROJECT_NAME}}`: Human-readable display name of the node.
- `{{SLUG}}`: Canonical lowercase alphanumeric package identifier.
- `{{STRATUM_TIER}}`: Poset Stratum tier number (10–70).
- `{{STRATUM_NAME}}`: Poset Stratum formal display name.
- `{{PROJECT_DESC}}`: Single-sentence functional summary.
- `{{TODAY}}`: ISO 8601 UTC creation date (`YYYY-MM-DD`).
- `{{EXECUTOR}}`: Selected container sandbox execution engine (`docker`, `cvm`, `subprocess`).

Scaffolding engines must perform idempotent, deterministic substitution without executing arbitrary shell evaluation during replacement.

### Inv-PTIA-04: Standalone Archetype Verifiability
Archetype templates must be capable of being validated, linted, and tested as independent source assets before projection into downstream target repositories.

### Inv-PTIA-05: Hermetic Distribution & Fallback Resilience
When packaged for standalone CLI distribution (`darkos`), archetypes must be bundled as package assets. In offline or resource-constrained environments where template directories cannot be resolved on disk, engines may fall back to minimal single-line structural baselines while logging a diagnostic warning.

### Inv-PTIA-06: Universal Agent Agnosticism
All archetype templates, agent rules, skills, and scaffolding pipelines must remain completely agent-agnostic. Scaffolding must project universal agent instructions and configurations (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, `.gemini/`, `.claude/`, `.cursor/`, `.opencode/`, `.codex/`, `.pi/`) without hardcoding to any single proprietary agent runtime. Directives and skills must be declarative, portable, and immediately actionable across all modern agent systems (Claude Code, Google Antigravity/AGY, Pi, OpenCode, OpenAI Codex, Cursor, etc.).

### Inv-PTIA-07: Cross-Platform Adaptability & Shell Interoperability
Bootstrapping scripts, CLI tools, and archetype hooks must execute reliably across Linux, macOS (Darwin), and Windows Subsystem for Linux (WSL). Pathing, environment variables, line endings (`\n`), and file permissions must maintain strict POSIX compatibility. Scaffolding engines must include declarative PowerShell (`scripts/bootstrap_repo.ps1`) bootstrapping shims as placeholders for Windows interoperability, while legacy Windows native execution is designated as currently out-of-scope.

### Inv-PTIA-08: Replicator Playbooks & Machine-Readable Replay Traces
Every initialization, template projection, and collective seeding run must generate an immutable, machine-readable replicator trace log (`planning/replays/bootstrap_trace.json` and `docs/superpowers/REPLAY_PLAYBOOK.md`). The trace must capture exact input parameters, target paths, template source checksums, scaffolded file manifests, and deterministic CLI replay commands, enabling any factory node to be replayed, reproduced, and audited with zero ambiguity.

---

## 3. Standard Archetype Directory Topology

```
templates/archetypes/node/
├── src/
│   └── package/
│       ├── __init__.py.template
│       ├── core.py.template
│       └── cli.py.template
├── test/
│   └── test_core.py.template
├── planning/
│   ├── factory.config.json.template
│   ├── INTENT.md.template
│   ├── PROJECT.md.template
│   ├── ROADMAP.md.template
│   ├── STATE.md.template
│   ├── replays/
│   │   └── bootstrap_trace.json.template
│   └── codebase/
│       ├── ARCHITECTURE.md.template
│       ├── CONVENTIONS.md.template
│       ├── STACK.md.template
│       ├── INTEGRATIONS.md.template
│       ├── ECOSYSTEM.md.template
│       └── TESTING.md.template
├── ontology/
│   └── domain.ttl.template
├── security-reports/
│   └── initial_audit.md.template
├── journal/
│   └── genesis.md.template
├── docs/
│   └── superpowers/
│       └── REPLAY_PLAYBOOK.md.template
├── scripts/
│   ├── bootstrap_repo.sh.template
│   └── bootstrap_repo.ps1.template
├── AGENTS.md.template
├── CLAUDE.md.template
├── .cursorrules.template
├── pyproject.toml.template
├── README.md.template
├── HOW_TO_USE.md.template
└── ARCHITECTURE.md.template
```

---

## 4. Scaffolding Engine Contract

```mermaid
flowchart LR
    Archetype["templates/archetypes/node/*.template"] --> Engine["RepositoryScaffolder / darkos init"]
    Params["Parameters ({PROJECT_NAME, SLUG, TIER, PLATFORM, ...})"] --> Engine
    Engine --> Output["Target Repository (/workspace/...)"]
    
    subgraph Target ["Instantiated Sovereign Node"]
        Output --> Pkg["src/{slug}/core.py"]
        Output --> Tests["test/test_core.py"]
        Output --> Plan["planning/factory.config.json"]
        Output --> Replay["planning/replays/bootstrap_trace.json"]
        Output --> Agents["AGENTS.md & .cursorrules & CLAUDE.md"]
        Output --> Docs["README.md & ARCHITECTURE.md"]
    end
```

Any bootstrapper script (`scripts/bootstrap_repo.sh`) must delegate directly to the standardized engine (`darkos init` or `RepositoryScaffolder`) or iterate over the isolated template repository, preserving clean separation between orchestrator script and functional target code while generating a complete replicator trace.
