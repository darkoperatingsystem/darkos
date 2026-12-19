# Universal DarkLang Specification (DarkLang 2.0) 📜⚡

**The Universal Domain Language & Execution Substrate for Autonomous Dark Software Factories**

**Specification Version:** 2.0.0-final  
**Status:** RATIFIED CONSTITUTIONAL INFRASTRUCTURE SPECIFICATION  
**Author:** Dark Software Factory Swarm / Antigravity Lead  
**Related Standards:** [Standard 30 (DarkLang & Execution IR)](../../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md), [Standard 17 (Ontology)](../../standards/17_ONTOLOGY_AND_SEMANTIC_HARMONY.md), [Standard 23 (Pre-Flight Harmony)](../../standards/25_PRE_FLIGHT_COGNITIVE_ARCHITECTURE_HARMONY.md), [Standard 28 (Variable-Gear Autonomy)](../../standards/30_VARIABLE_GEAR_AUTONOMY_AND_CONTINUOUS_OBSERVABILITY.md), [Standard 31 (Modularity)](../../standards/33_MODULARITY_COMPOSABILITY_AND_ORTHOGONAL_ASSEMBLY.md), [Standard 35 (Proactive Creativity)](../../standards/37_PROACTIVE_CREATIVITY_TOOL_SYNTHESIS_AND_ADRS.md), [Standard 36 (Continuous Introspection)](../../standards/38_CONTINUOUS_INTROSPECTION_AND_ENTROPY_MITIGATION.md)

---

## 1. Architectural Philosophy & Scope

DarkLang is the universal domain-specific language (DSL) engineered to model, execute, observe, and govern the **entire lifecycle of a Dark Software Factory**—from initial human intent and Socratic clarification, to multi-agent swarm federation, 4-tier verification pyramids, cybernetic self-introspection, and lights-out release delivery.

### 1.1 Core Design Pillars
1. **Total System Isomorphism:** Every concept, invariant, capability stratum, governance gate, and operational procedure defined in the Dark Software Factory master directives has a first-class syntactic representation in DarkLang.
2. **Dual-Paradigm Unification:** Unifies **declarative target state modeling** (axioms, invariants, capability lattices, quality budgets) with **imperative execution pipelines** (swarms, step DAGs, repair loops, atomic test cycles).
3. **Multi-Scale Temporal Nesting:** Native support for 4 nested time horizons:
   - **Level 4 MACRO (Epochs & Strategic Intents):** Months to quarters.
   - **Level 3 MESO (Milestones & Release Phases):** Days to weeks.
   - **Level 2 MICRO (Workflows & Swarm Waves):** Hours to minutes.
   - **Level 1 NANO (Atomic Steps, Cycles & Assertions):** Seconds to milliseconds.
4. **Intermediate Representation (DarkIR v2):** Strongly typed abstract syntax tree (AST) serializable to JSON/YAML, decoupling high-level human/AI intent from low-level execution engines (POSIX shell, Python runtimes, Docker containers, GitHub Actions).
5. **Continuous Cybernetic Self-Introspection:** First-class syntax for complexity budgets, entropy alarms, and autonomous refactoring triggers.

---

## 2. The 8 Structural Strata of DarkLang

```
┌─────────────────────────────────────────────────────────────────────────────┐
│ 1. CONSTITUTIONAL STRATUM (Tenets, Principles, Standards, Invariants, CRMA) │
├─────────────────────────────────────────────────────────────────────────────┤
│ 2. TOPOLOGY & LATTICE STRATUM (7-Tier Poset Lattice, 9 Domains, URI/URNs)   │
├─────────────────────────────────────────────────────────────────────────────┤
│ 3. INTENT & SOCRATIC GO-AHEAD STRATUM (Sparks, Human Approval, Non-Goals)   │
├─────────────────────────────────────────────────────────────────────────────┤
│ 4. SWARM & FEDERATION STRATUM (Agents, Roles, Worktrees, Arbitration)       │
├─────────────────────────────────────────────────────────────────────────────┤
│ 5. MULTI-SCALE WORKFLOW STRATUM (Macro Epochs -> Meso Phases -> Nano Steps)  │
├─────────────────────────────────────────────────────────────────────────────┤
│ 6. VERIFICATION & QUALITY STRATUM (4-Tier Pyramid, Mind Stack Harmony Gate) │
├─────────────────────────────────────────────────────────────────────────────┤
│ 7. INTROSPECTION & CYBERNETIC STRATUM (Complexity Budgets, Entropy Alarms)  │
├─────────────────────────────────────────────────────────────────────────────┤
│ 8. GOVERNANCE & GEAR TRANSMISSION (Gear 1 Clocked <-> Gear 3 Lights-Out)    │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 3. Formal EBNF Grammar Specification

```ebnf
(* ========================================================================= *)
(* DarkLang Universal Grammar Specification (EBNF)                           *)
(* ========================================================================= *)

Manifest          ::= ( ConstitutionalDecl
                      | TopologyDecl
                      | IntentDecl
                      | SwarmDecl
                      | IntrospectionDecl
                      | WorkflowDecl
                      | PolicyDecl )*

(* --- 1. Constitutional & Governance Stratum --- *)
ConstitutionalDecl::= "constitution" Identifier "{" ConstitutionBody "}"
ConstitutionBody  ::= ( TenetDecl | StandardDecl | CrmaAuthorityDecl )*

TenetDecl         ::= "tenet" Integer String "{" ( "rule" ":" String )* "}"
StandardDecl      ::= "standard" Integer String "{" "tier" ":" TierExpr InvariantBlock* "}"
CrmaAuthorityDecl ::= "crma_authority" Identifier "{" "mode" ":" ("read_only" | "additive_anchors" | "sovereign_isolated") "}"

(* --- 2. Topology & Capability Poset Stratum --- *)
TopologyDecl      ::= "topology" Identifier "{" TopologyBody "}"
TopologyBody      ::= ( StratumDef | DomainDef | NodeDef )*

StratumDef        ::= "stratum" ("Tier10" | "Tier20" | "Tier30" | "Tier40" | "Tier50" | "Tier60" | "Tier70") "{" 
                        "role" ":" String 
                        ( "depends_on" ":" StratumList )? 
                      "}"
StratumList       ::= "[" ( Identifier ("," Identifier)* )? "]"

DomainDef         ::= "domain" ("core" | "meta" | "grok" | "apps" | "tools" | "infra" | "ui" | "data" | "experiments") "{"
                        "path" ":" String
                      "}"

NodeDef           ::= "node" Identifier "{"
                        "uri" ":" DarkUri
                        "stratum" ":" Identifier
                        "domain" ":" Identifier
                      "}"
DarkUri           ::= "darkos://" Identifier "/" Identifier ("/" PathString)? ("#" Identifier)?

(* --- 3. Intent & Socratic Go-Ahead Stratum --- *)
IntentDecl        ::= "intent" String "{" IntentBody "}"
IntentBody        ::= ( "epoch" ":" String
                      | "horizon" ":" ("macro" | "meso" | "micro" | "nano")
                      | "tier" ":" Integer
                      | "author" ":" String
                      | "spark" ":" String
                      | "non_goals" "{" StringList "}"
                      | ApprovalOrder
                      | InvariantBlock
                      | TargetBlock )*

ApprovalOrder     ::= "approval" ":" ("APPROVED_FOR_AUTONOMOUS_EXECUTION" | "AWAITING_HUMAN_GO_AHEAD" | "REJECTED")
InvariantBlock    ::= "invariants" "{" ( "assert" Expression ( "severity" ":" ("FATAL" | "HIGH" | "WARN") )? )* "}"
TargetBlock       ::= "target" "{" ( Identifier ":" Expression )* "}"

(* --- 4. Swarm & Federation Stratum --- *)
SwarmDecl         ::= "swarm" String "{" SwarmBody "}"
SwarmBody         ::= ( "lead" ":" Identifier
                      | "arbitration" ":" ("hierarchical" | "consensus")
                      | "isolation" ":" ("worktree" | "container" | "process")
                      | AgentDef* )*

AgentDef          ::= "agent" Identifier "{"
                        "role" ":" String
                        "model" ":" String
                        "skills" ":" "[" StringList "]"
                        "tier" ":" Integer
                      "}"

(* --- 5. Introspection & Cybernetic Stratum --- *)
IntrospectionDecl ::= "introspection" Identifier "{" IntrospectionBody "}"
IntrospectionBody ::= ( BudgetDef | EntropyAlarmDef | AutoRefactorDef )*

BudgetDef         ::= "budget" "{"
                        ( "max_file_loc" ":" Integer
                        | "max_function_count" ":" Integer
                        | "max_class_count" ":" Integer
                        | "max_indent_depth" ":" Integer
                        | "max_import_count" ":" Integer
                        | "max_complexity_score" ":" Float )*
                      "}"

EntropyAlarmDef   ::= "on_entropy_risk" ("HIGH" | "CRITICAL") "{"
                        "action" ":" ("draft_adr" | "halt_and_alert" | "propose_refactor")
                      "}"

AutoRefactorDef   ::= "refactor_rule" String "{"
                        "when" Expression "{" "suggest" String "}"
                      "}"

(* --- 6. Multi-Scale Workflow & Execution Stratum --- *)
WorkflowDecl      ::= "workflow" String "{" WorkflowBody "}"
WorkflowBody      ::= ( "gear" ":" ("1" | "2" | "3")
                      | "timeout" ":" Duration
                      | "telemetry" ":" ("live" | "quiet")
                      | PhaseDecl* )*

PhaseDecl         ::= "phase" String "{" PhaseBody "}"
PhaseBody         ::= ( "horizon" ":" ("meso" | "micro")
                      | "concurrency" ":" Integer
                      | "assigned_swarm" ":" Identifier
                      | StepDecl*
                      | ParallelBlock*
                      | VerificationGate* )*

StepDecl          ::= "step" String "{" StepBody "}"
StepBody          ::= ( "horizon" ":" ("micro" | "nano")
                      | "when" Expression "{" StepBody "}"
                      | "exec" String
                      | "run" String
                      | "git" String
                      | "verify" String
                      | "assert" Expression
                      | "retry" ":" Integer
                      | "on_failure" ":" ("halt" | "rollback" | "repair_loop") )*

ParallelBlock     ::= "parallel" "for" Identifier "in" Expression "{" StepDecl* "}"

(* --- 7. Verification & Quality Stratum --- *)
VerificationGate  ::= "verify_gate" String "{"
                        ( "pyramid" "{" ( "unit" | "integration" | "functional" | "security" )* "}"
                        | "coverage" ">=" Float
                        | "compiler_warnings" "==" 0
                        | "security_score" ">=" Integer
                        | "harmony_audit" ":" ("PASS" | "FAIL") )*
                      "}"

(* --- Primitives & Expressions --- *)
Expression        ::= Identifier | String | Number | Boolean | BinaryExpr | FunctionCall
BinaryExpr        ::= Expression ("==" | "!=" | ">" | "<" | ">=" | "<=" | "&&" | "||") Expression
FunctionCall      ::= Identifier "(" (Expression ("," Expression)*)? ")"
StringList        ::= ( String ("," String)* )?
Duration          ::= Integer ("s" | "m" | "h" | "d")
Identifier        ::= [a-zA-Z_][a-zA-Z0-9_]*
String            ::= '"' [^"]* '"'
Number            ::= Integer | Float
Integer           ::= [0-9]+
Float             ::= [0-9]+ "." [0-9]+
Boolean           ::= "true" | "false"
```

---

## 4. Universal DarkIR v2 AST Schema

When compiled, DarkLang produces the strongly typed `DarkIRModule` containing:
1. `ConstitutionalManifest`: Tenets, Standards, CRMA policies.
2. `TopologyManifest`: 7 strata posets, 9 domains, registered `darkos://` nodes.
3. `IntentManifest`: Sparks, invariants, signed approvals, non-goals.
4. `SwarmManifest`: Agent teams, worktree allocations, arbitration rules.
5. `IntrospectionManifest`: Complexity budgets, entropy alarms, refactoring rules.
6. `WorkflowManifest`: Multi-scale temporal DAGs with step operations, parallel waves, and verification pyramids.

---

## 5. Canonical End-to-End Concrete Example

Below is a complete, real-world `.dark` specification modeling the entire lifecycle of a Dark Software Factory subsystem:

```darklang
// ==============================================================================
// DarkSoftwareFactory.dark
// Universal System Specification for DarkOS Autonomous Factory
// ==============================================================================

constitution DarkOSConstitution {
  tenet 1 "Lights-Out Autonomous Operation" {
    rule: "Systems and repositories are engineered for autonomous, deterministic execution."
  }
  tenet 24 "Modularity for Composability" {
    rule: "Tools, features, and structures must be broadly reusable and composable."
  }
  tenet 28 "Tool Selection Freedom" {
    rule: "Agents are free to choose the optimal tool, subject to operator override."
  }
  tenet 30 "Proactive Creativity & ADR Trajectory" {
    rule: "Propose new ideas proactively and codify decisions in ADRs."
  }
  tenet 31 "Continuous Introspection" {
    rule: "Measure internal metrics and forecast complexity creep before monolith formation."
  }

  crma_authority SensoryLayer {
    mode: read_only
  }
  crma_authority MotorLayer {
    mode: additive_anchors
  }
}

topology FactoryLattice {
  stratum Tier10 {
    role: "Foundational Infrastructure & Base Utility"
  }
  stratum Tier20 {
    role: "Compilers, AST & Domain Types"
    depends_on: [Tier10]
  }
  stratum Tier30 {
    role: "Knowledge Graphs & Data Architecture"
    depends_on: [Tier10, Tier20]
  }
  stratum Tier50 {
    role: "Autonomous Swarms & Agent Skills"
    depends_on: [Tier10, Tier20, Tier30]
  }
  stratum Tier60 {
    role: "Developer Tooling & CLI Utilities"
    depends_on: [Tier10, Tier20, Tier50]
  }

  domain core { path: "ecosystem/core" }
  domain meta { path: "ecosystem/meta" }
  domain tools { path: "ecosystem/tools" }

  node FactoryInstructions {
    uri: "darkos://grok/factory_instructions"
    stratum: Tier10
    domain: core
  }
}

introspection CodeHealthGuard {
  budget {
    max_file_loc: 250
    max_function_count: 15
    max_class_count: 5
    max_indent_depth: 4
    max_import_count: 20
    max_complexity_score: 50.0
  }

  on_entropy_risk CRITICAL {
    action: draft_adr
  }

  refactor_rule "CommandRegistryDispatch" {
    when func_count > 10 && branch_count > 15 {
      suggest: "Extract subcommands into modular Command Registry pattern."
    }
  }
}

intent "UniversalFactoryOrchestration" {
  epoch: "2026-Q3-AutonomousLattice"
  horizon: macro
  tier: 0
  author: "Antigravity Swarm Commander"
  spark: "Engineer a deterministic, self-introspecting dark software factory."
  
  non_goals {
    "No external cloud vendor lock-in",
    "No destruction of uncommitted human work"
  }

  approval: APPROVED_FOR_AUTONOMOUS_EXECUTION

  invariants {
    assert "no_absolute_paths" severity: FATAL
    assert "compiler_warnings == 0" severity: FATAL
    assert "test_coverage >= 0.90" severity: HIGH
    assert "code_loc <= 250" severity: WARN
  }
}

swarm FactorySwarm {
  lead: OrchestratorAgent
  arbitration: hierarchical
  isolation: worktree

  agent OrchestratorAgent {
    role: "Swarm Commander"
    model: "pro"
    skills: ["dark-software-factory", "repo-assimilation"]
    tier: 50
  }
  agent QualityEngineer {
    role: "Test & Verification Lead"
    model: "inherit"
    skills: ["test-driven-development", "test-engineer"]
    tier: 50
  }
}

workflow AutonomousLifecyclePipeline {
  gear: 3
  timeout: 3600s
  telemetry: live

  phase "PreFlightHarmonyAndIntrospection" {
    horizon: micro
    concurrency: 1
    assigned_swarm: FactorySwarm

    step "AuditEcosystemCompliance" {
      horizon: nano
      exec: "./scripts/darkos audit"
      assert "exit_code == 0"
    }

    step "IntrospectComplexityEntropy" {
      horizon: nano
      exec: "./scripts/darkos introspect src/ --max-loc 250"
      assert "overall_risk != 'CRITICAL'"
      on_failure: repair_loop
    }

    verify_gate "CognitiveHarmonyGate" {
      harmony_audit: PASS
      compiler_warnings == 0
    }
  }

  phase "TestDrivenVerificationPyramid" {
    horizon: micro
    concurrency: 4
    assigned_swarm: FactorySwarm

    step "ExecuteUnitAndIntegrationSuites" {
      horizon: nano
      exec: "pytest test/"
      assert "passed == 39 && failed == 0"
      retry: 2
    }

    verify_gate "FullVerificationGate" {
      pyramid { unit, integration, functional, security }
      coverage >= 0.90
      security_score >= 95
    }
  }

  phase "ReleasePackagingAndFleetSync" {
    horizon: meso
    concurrency: 1
    assigned_swarm: FactorySwarm

    step "SynchronizeFleetRepositories" {
      horizon: micro
      exec: "./scripts/sync_principles.sh ../principles-repo"
      assert "exit_code == 0"
    }

    step "TagAndPublishRelease" {
      horizon: nano
      git: "tag -a v1.24.0 -m 'Release v1.24.0: Universal DarkLang & Introspection'"
      git: "push origin main --tags"
    }
  }
}
```
