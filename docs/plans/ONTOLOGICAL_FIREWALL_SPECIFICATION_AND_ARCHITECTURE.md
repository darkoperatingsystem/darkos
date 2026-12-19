# Ontological Firewall Specification & Architecture 🛡️🏛️

**Document Version:** 1.0.0  
**Status:** APPROVED ARCHITECTURAL SPECIFICATION & REPOSITORY BLUEPRINT  
**Target Repository:** `ontological-firewall` (CLI / Crate: `ontofire`)  
**Ecosystem Milestone:** Milestone 48 (`CAP-ONTOLOGICAL-FIREWALL`)  
**Applicable Standards:** Standard 01 (SDD), Standard 10 (Anti-Spinning), Standard 11 (Poset Invariants), Standard 14 (Collective Intelligence), Standard 17 (Ontology & Semantic Harmony), Standard 22 (Portability), Standard 29 (CRMA Boundary Isolation), Standard 31 (Modularity), Standard 37 (Determinism & Reproducibility), Standard 41 (Toulmin Validation), Standard 43 (Capability Manifests), Standard 47 (DarkAgent Wire Mesh)

---

## 1. Executive Summary & Vision

In autonomous multi-agent swarms, distributed microservices, and AI-driven software factories, **semantic drift, category mistakes, and hallucinated schema mutations represent critical failure modes**. When independent agents, external APIs, or autonomous services communicate using ad-hoc dictionaries or unverified JSON payloads, systemic errors emerge:
- An LLM agent hallucinates non-existent attributes on core domain entities.
- An edge IoT adapter emits readings typed as continuants instead of occurrent temporal events.
- A service attempts an illegal lateral write or violates topological poset hierarchy.
- Microservices silently diverge in their conceptual models, leading to data corruption and silent pipeline breakage.

The **Ontological Firewall (`ontological-firewall`)** is an active, high-assurance semantic boundary enforcement engine. Just as a network firewall filters raw IP packets against port rules and a Web Application Firewall (WAF) inspects HTTP requests for SQLi/XSS syntax attacks, the **Ontological Firewall inspects semantic graphs, API payloads, agent messages, and configuration manifests against formal ontologies and SHACL shapes**.

```
                        ┌─────────────────────────────────────────────────────────┐
                        │                   UNTRUSTED SOURCES                     │
                        │  Agent Swarms • External APIs • Edge IoT • Files/ASTs   │
                        └───────────────────────────┬─────────────────────────────┘
                                                    │
                                                    ▼
                       ╔═══════════════════════════════════════════════════════════╗
                       ║                  ONTOLOGICAL FIREWALL                     ║
                       ║                 (Rust Engine: ontofire)                   ║
                       ║                                                           ║
                       ║  ┌─────────────────────────────────────────────────────┐  ║
                       ║  │ Wall 1: Lexical & Syntactic Formation               │  ║
                       ║  ├─────────────────────────────────────────────────────┤  ║
                       ║  │ Wall 2: Realist Subsumption & Disjointness (BFO)    │  ║
                       ║  ├─────────────────────────────────────────────────────┤  ║
                       ║  │ Wall 3: Shape & Cardinality Verification (SHACL)    │  ║
                       ║  ├─────────────────────────────────────────────────────┤  ║
                       ║  │ Wall 4: Poset Semi-Lattice & Temporal Invariants    │  ║
                       ║  └─────────────────────────────────────────────────────┘  ║
                       ╚════════════════════════════┬══════════════════════════════╝
                                                    │
                                     ┌──────────────┴──────────────┐
                                     ▼                             ▼
                            [ VERDICT: PASS ]             [ VERDICT: VIOLATION ]
                                     │                             │
                            Payload Forwarded             Blocked / Auto-Repaired
                            to DarkOS / Service           + Toulmin Diagnostic Log
```

The Ontological Firewall is architected with a **dual persona**:
1. **100% Sovereign & Standalone:** Operates with zero hard dependencies on DarkOS. Any third-party enterprise, Python project, Rust system, CI/CD pipeline, or AI agent framework (LangChain, AutoGen, CrewAI, Claude Code, Cursor) can consume it as a CLI, Python package, Rust crate, or MCP server.
2. **First-Class DarkOS Integration:** Natively binds to the Dark Software Factory's 4-Tier Realist Ontological Framework (BFO 2020 / CCO / DSF), DarkLang AST IR, Poset Wave Dispatcher, and Pre-Action Introspection Gates.

---

## 2. Problem Space & Threat Model

The Ontological Firewall defends against five major classes of semantic vulnerability:

| Threat Class | Description | Real-World Failure Scenario | Firewall Defense Mechanism |
| :--- | :--- | :--- | :--- |
| **Category Mistakes** | Attributing properties of Occurrents (processes) to Continuants (objects) or vice versa. | An agent assigns an `execution_duration` property to a git repository node instead of a build process. | **Wall 2 (Subsumption):** Enforces BFO 2020 continuant/occurrent disjointness axioms ($Continuant \sqcap Occurrent = \bot$). |
| **Hallucinated Attributes** | Generative AI swarms invent plausible-sounding keys not in the domain schema. | An LLM-generated manifest adds `auto_retry_delay_hours: 4` to a step node expecting `retry { max, backoff }`. | **Wall 3 (SHACL):** Enforces closed shapes (`sh:closed true`), rejecting unmapped properties with explicit shape diffs. |
| **Boundary & Domain Violations** | Entities link across forbidden boundaries or breach relation domain/range constraints. | An edge IoT device node asserts direct control ownership over a core factory compiler service. | **Wall 3 & 4 (Relation Domain/Range):** Enforces $rdfs:domain$ / $rdfs:range$ and CRMA sovereign boundary constraints. |
| **Multiplicity & Cardinality Drift** | Required properties omitted or scalar fields multi-valued without authorization. | An intent manifest declares zero Poset tiers or multiple conflicting temporal horizons. | **Wall 3 (Cardinality):** Enforces `sh:minCount 1`, `sh:maxCount 1`, and strict scalar typing. |
| **Poset Cyclic Inversions** | Circular dependencies or backward references across topological strata. | Wave 1 task declares dependency on Wave 2 output, creating an unbreakable deadlock. | **Wall 4 (Poset Invariants):** Validates acyclicity and strict partial order monotonicity ($\forall u \to v, \text{Tier}(u) \le \text{Tier}(v)$). |

---

## 3. Four Concrete Operational Modes

The Ontological Firewall must satisfy four distinct execution modalities:

```mermaid
flowchart LR
    subgraph Modalities ["Four Operational Modalities"]
        direction TB
        M1["Mode 1: Standalone CLI\n(ontofire check)"]
        M2["Mode 2: Inline API / Proxy\n(Rust Crate / Python Wheel / Sidecar)"]
        M3["Mode 3: Agent Skill\n(Pre-Action Introspection Gate)"]
        M4["Mode 4: MCP Server\n(ontofire-mcp JSON-RPC)"]
    end

    subgraph CoreEngine ["Unified Core Engine (ontofire-core)"]
        Lexer["Fast Parser & Ingestion"]
        Lifting["Semantic Graph Lifting"]
        SHACL["SHACL / OWL Reasoner"]
        Toulmin["Toulmin Diagnostic Generator"]
    end

    M1 --> CoreEngine
    M2 --> CoreEngine
    M3 --> CoreEngine
    M4 --> CoreEngine
```

### Mode 1: Standalone CLI (`ontofire check`)
- **Use Case:** Local developer ergonomics, pre-commit git hooks, and CI/CD pipelines (GitHub Actions, GitLab CI).
- **Execution Profile:** Compiled native Rust binary, cold-boot startup `< 5ms`, memory footprint `< 15MB`.
- **Command Syntax:**
  ```bash
  # Check a JSON, YAML, or DarkLang manifest against an ontology
  ontofire check manifest.json --ontology schemas/factory_domain.ttl --shapes shapes/intent.shacl

  # Directory recursive audit with SARIF CI output
  ontofire check src/payloads/ --ontology ontology/domain_schema.ttl --format sarif -o report.sarif

  # Explain and repair a violating payload
  ontofire repair invalid_intent.json --ontology ontology/tier3_factory_domain.ttl -o fixed_intent.json
  ```
- **Exit Codes:**
  - `0`: All entities and triples strictly conform.
  - `1`: Ontological violations detected (diagnostics printed).
  - `2`: Syntax, parse, or I/O error.

### Mode 2: Inline API & Library
- **Rust Crate (`ontofire-core` / `ontofire`):**
  - Ultra-low latency zero-copy in-memory validation engine (`< 1ms` per payload).
  - Suitable for embedding into microservice proxies (Envoy filters, Tower/Axum middleware, NATS/MQTT broker plugins).
  ```rust
  use ontofire::{OntologicalFirewall, ValidationMode};

  let firewall = OntologicalFirewall::builder()
      .load_ontology_ttl(include_str!("bfo_2020.ttl"))?
      .load_shapes_ttl(include_str!("domain_shapes.ttl"))?
      .mode(ValidationMode::Strict)
      .build()?;

  let verdict = firewall.validate_json(raw_json_str)?;
  if !verdict.is_conformant() {
      eprintln!("Rejected: {}", verdict.toulmin_explanation());
      return Err(verdict.into_error());
  }
  ```
- **Python Wheel (`ontological-firewall` via PyO3):**
  - First-class Python ergonomics with high-performance Rust backing:
  ```python
  from ontological_firewall import OntologicalFirewall, FirewallPolicy

  firewall = OntologicalFirewall.from_files(
      ontologies=["ontology/tier1_bfo_2020.ttl", "ontology/tier3_factory_domain.ttl"],
      shapes=["ontology/shapes.shacl"],
      policy=FirewallPolicy.BLOCK_ON_VIOLATION
  )

  # Validate in-memory dictionary or Pydantic model
  verdict = firewall.inspect(agent_output_dict)
  if not verdict.conforms:
      for v in verdict.violations:
          print(f"Violation: {v.claim} | Warrant: {v.warrant} | Fix: {v.remediation}")
  ```
- **HTTP / gRPC Sidecar Container (`ontofire-sidecar`):**
  - Standalone daemon running on `localhost:8484`.
  - Exposes `POST /v1/inspect`, `POST /v1/filter`, and `GET /healthz`.

### Mode 3: Agent Invocation & Introspection Skill
- **Agent Skill (`ontological-firewall`):**
  - Injected into AI coding agents (Antigravity, Claude Code, Cursor, AutoGen).
  - Automatically bound to DarkOS **Pre-Action Introspection Gates** (Standard 01 & AGENTS.md Tenet 7):
    1. **Pre-Action Check:** Before modifying files or calling tools, the agent invokes the firewall on its proposed change set or plan.
    2. **Violation Interception:** If the plan introduces non-conforming entities (e.g. invalid capability IDs, orphan classes), the firewall intercepts the action with a structured Toulmin rejection.
    3. **Autonomous Self-Healing:** The agent ingests the remediation advice and corrects its output before touching the filesystem.

### Mode 4: Model Context Protocol (MCP) Server (`ontofire-mcp`)
- **Protocol:** Standard JSON-RPC 2.0 over STDIO and SSE transports.
- **Tools Exposed:**
  | Tool Name | Parameters | Purpose |
  | :--- | :--- | :--- |
  | `ontofire_validate` | `payload: string`, `ontology_uri?: string`, `shapes_uri?: string` | Evaluates arbitrary JSON/YAML/text against an active ontology. |
  | `ontofire_inspect_schema` | `class_iri?: string`, `domain?: string` | Queries allowable properties, expected types, and range constraints for a class. |
  | `ontofire_diff_ontology` | `source_payload: string`, `target_schema: string` | Returns a structural diff highlighting missing and surplus attributes. |
  | `ontofire_explain_violation` | `violation_id: string` | Returns full Toulmin argumentation for why a specific rule was breached. |
  | `ontofire_suggest_repair` | `payload: string`, `target_class: string` | Generates a minimal JSON Patch (RFC 6902) to make the payload conform. |
- **Resources Exposed:**
  - `ontology://catalog`: Enumerates all loaded ontologies and shapes.
  - `ontology://class/{name}`: Machine-readable schema documentation for a specific class.
  - `firewall://violations/recent`: Ring buffer of recent inspection events and audit telemetry.

---

## 4. Architectural Blueprint & Standalone Repository Layout

The repository will be structured as a modern, high-performance polyglot workspace anchored in Rust with Python and MCP bindings:

```
ontological-firewall/
├── .github/
│   └── workflows/
│       ├── ci.yml                 # Local CI: cargo test, pytest, clippy
│       └── release.yml            # Cross-compiled binaries & PyPI wheels
├── Cargo.toml                     # Cargo workspace definition
├── pyproject.toml                 # Maturin / PyO3 build configuration
├── README.md                      # Comprehensive standalone documentation
├── LICENSE                        # Apache-2.0 / MIT Dual License
├── crates/
│   ├── ontofire-core/             # Core reasoning & SHACL verification engine
│   │   ├── Cargo.toml
│   │   └── src/
│   │       ├── ast.rs             # Semantic graph AST & Triple store
│   │       ├── bfo.rs             # Hardcoded BFO 2020 Upper axioms (fast path)
│   │       ├── shacl.rs           # Fast SHACL shapes evaluator
│   │       ├── poset.rs           # Partial order acyclicity & invariant solver
│   │       ├── lifting.rs         # JSON / YAML / Dict -> RDF graph lifter
│   │       ├── toulmin.rs         # Toulmin argument synthesis & formatter
│   │       ├── repair.rs          # Semantic auto-repair & mutation generator
│   │       └── lib.rs
│   ├── ontofire-cli/              # Standalone CLI binary (ontofire)
│   │   ├── Cargo.toml
│   │   └── src/
│   │       ├── main.rs            # CLI argument parsing (clap v4)
│   │       ├── commands/          # check, inspect, repair, diff
│   │       └── reporters/         # text, json, sarif
│   └── ontofire-mcp/              # Standalone MCP Server binary
│       ├── Cargo.toml
│       └── src/
│           ├── main.rs            # MCP JSON-RPC protocol loop
│           └── tools/             # ontofire_* tool handlers
├── python/
│   └── ontological_firewall/      # PyO3 Python package wrapper
│       ├── __init__.py
│       ├── py.typed
│       └── client.py              # Ergonomic Pydantic / Dict interfaces
├── ontologies/                    # Bundled standard upper & domain ontologies
│   ├── bfo_2020.ttl               # ISO/IEC 21838-2 Upper Ontology
│   ├── cco_midlevel.ttl           # Common Core Ontologies
│   └── darkos_domain.ttl          # DarkOS Factory Domain schema
├── shapes/                        # Standard SHACL constraint shapes
│   ├── agent.shacl.ttl
│   ├── capability.shacl.ttl
│   ├── intent.shacl.ttl
│   └── poset_task.shacl.ttl
└── tests/                         # Comprehensive integration test suites
    ├── fixtures/                  # Conforming & non-conforming payloads
    ├── test_cli.rs
    ├── test_engine.rs
    ├── test_shacl.rs
    └── test_python_bindings.py
```

---

## 5. Technology Stack & Decision Matrix

| Dimension | Chosen Solution | Rationale & Tradeoffs |
| :--- | :--- | :--- |
| **Core Language** | **Rust 2021 Edition** | Ultra-fast execution (`< 1ms`), zero garbage collection pauses for inline microservice filtering, single static binary distribution, and seamless PyO3/WASM integration. |
| **RDF / Triple Storage** | **Oxigraph / Lightweight In-Memory Arena** | Oxigraph is the leading Rust W3C RDF store; an in-memory arena handles small single-payload graphs with zero heap allocation overhead. |
| **Constraint Engine** | **Custom Fast SHACL Sub-Engine** | Evaluates 95% of common SHACL constraints (cardinality, class, datatype, closed, in, pattern) in microsecond bursts without spinning up a heavy Java/Jena VM. |
| **Python Bindings** | **PyO3 + Maturin** | Industry standard for zero-overhead Python-Rust interoperability. Exports native C extension wheels for Linux, macOS, and Windows. |
| **MCP Implementation** | **Rust native STDIO/SSE parser** | Lightweight, crash-resilient MCP server with zero dependency on Node.js. |
| **Diagnostic Model** | **Toulmin Argumentation Scheme** | Translates raw SHACL errors into structured scientific arguments (Claim, Datum, Warrant, Backing) that LLMs can reason over to self-repair. |

---

## 6. Structured Toulmin Diagnostic Schema

When the firewall detects a violation, it emits a structured Toulmin diagnostic JSON object:

```json
{
  "verdict": "NON_CONFORMANT",
  "violations_count": 1,
  "violations": [
    {
      "id": "VIO-SHACL-CLOSED-0042",
      "target_entity": "urn:darkos:intent:CrossDomainFirmware",
      "failed_shape": "urn:darkos:shapes:IntentShape",
      "toulmin": {
        "claim": "Property 'auto_retry_timeout' is not permitted on class 'dsf:FactoryIntent'.",
        "datum": {
          "subject": "urn:darkos:intent:CrossDomainFirmware",
          "predicate": "http://darkos.org/ontology#auto_retry_timeout",
          "value": 3600
        },
        "warrant": "Shape 'IntentShape' is marked sh:closed=true and does not enumerate 'auto_retry_timeout' in its allowable property paths.",
        "backing": "BFO 2020 Realist Principle: Directive Information Content Entities must strictly bound their parameter space to ratified specifications (Standard 17).",
        "remediation": {
          "action": "MUTATE_PROPERTY",
          "expected_property": "dsf:timeout_seconds",
          "suggested_patch": {
            "op": "replace",
            "path": "/workflows/0/timeout_seconds",
            "value": 3600
          }
        }
      }
    }
  ]
}
```

---

## 7. 5-Phase Implementation Roadmap (Milestone 48)

To construct this sovereign repository end-to-end, work will proceed across five sequential phases:

```
Phase 48.1: Core Verification Engine & Rust AST/SHACL Parser (ontofire-core)
     │
     ▼
Phase 48.2: Standalone CLI, SARIF Reporter & CI/CD Gates (ontofire CLI)
     │
     ▼
Phase 48.3: Inline API, Python Wheel (PyO3) & HTTP/gRPC Sidecar (ontological-firewall)
     │
     ▼
Phase 48.4: Model Context Protocol (MCP) Server & Agent Skill Integration
     │
     ▼
Phase 48.5: DarkOS 4-Tier Realist Integration, DarkLang AST Invariant Bridge & Fleet Verification
```

### Phase 48.1: Core Verification Engine & Rust AST/SHACL Parser (`ontofire-core`)
- Implement graph lifting from JSON, YAML, and RDF Turtle.
- Build the 4-wall verification pipeline (Lexical, BFO Subsumption, SHACL Shapes, Poset Invariants).
- Implement Toulmin argument synthesizer and JSON Patch auto-repair generator.
- 100% unit test coverage on synthetic valid/invalid fixtures.

### Phase 48.2: Standalone CLI, SARIF Reporter & CI/CD Gates (`ontofire` CLI)
- Implement `ontofire` CLI with subcommands: `check`, `inspect`, `repair`, `diff`.
- Implement colored terminal diagnostics, JSON output, and GitHub-compatible SARIF output.
- Support pre-commit hooks and standalone CI/CD pipeline integration.

### Phase 48.3: Inline API, Python Wheel (PyO3) & HTTP/gRPC Sidecar (`ontological-firewall`)
- Build PyO3 bindings providing `from ontological_firewall import OntologicalFirewall`.
- Package and test Python wheel via `maturin`.
- Implement lightweight HTTP/gRPC daemon (`ontofire-sidecar`) for zero-dependency containerized deployments.

### Phase 48.4: Model Context Protocol (MCP) Server & Agent Skill Integration
- Build standalone `ontofire-mcp` binary running over STDIO/SSE.
- Implement tools: `ontofire_validate`, `ontofire_inspect_schema`, `ontofire_explain_violation`, `ontofire_suggest_repair`.
- Author Antigravity / Claude Code agent skill (`skills/ontological-firewall/SKILL.md`) enabling autonomous introspection.

### Phase 48.5: DarkOS 4-Tier Realist Integration, DarkLang AST Invariant Bridge & Fleet Verification
- Integrate with DarkOS `ontology/tier1_bfo_2020.ttl`, `tier2_cco_midlevel.ttl`, `tier3_factory_domain.ttl`.
- Build bridge from DarkLang AST (`src/darklang`) to Ontological Firewall, checking manifests at compile time.
- Expose `darkos firewall check` in DarkOS CLI.
- Run end-to-end verification across the 64+ repository fleet.
