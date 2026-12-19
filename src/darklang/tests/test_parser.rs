use darklang_core::ast::{StepOp, TemporalHorizon};
use darklang_core::parse_source;

#[test]
fn test_parse_minimal_intent() {
    let source = r#"
    intent "Foundational Architecture" {
        epoch: "2026-Q3"
        horizon: macro
        tier: 10
        author: "Dark Factory Architect"
    }
    "#;

    let module = parse_source(source).expect("Failed to parse minimal intent");
    let intent = module.intent.expect("Expected intent node to be present");

    assert_eq!(intent.name, "Foundational Architecture");
    assert_eq!(intent.epoch, "2026-Q3");
    assert_eq!(intent.horizon, TemporalHorizon::Macro);
    assert_eq!(intent.tier, 10);
    assert_eq!(intent.author, "Dark Factory Architect");
    assert!(intent.invariants.is_empty());
    assert!(intent.target.is_none());
}

#[test]
fn test_parse_target_and_invariants() {
    let source = r#"
    intent "Poset Wave Engine" {
        target {
            repository: "darkos://software-engineering/factory_instructions"
            branch: "main"
            domain: "software-engineering"
        }
        invariants {
            assert "complexity <= 250"
            assert "test_coverage >= 0.90"
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse intent with target/invariants");
    let intent = module.intent.unwrap();

    let target = intent.target.expect("Target block missing");
    assert_eq!(
        target.repository.as_deref(),
        Some("darkos://software-engineering/factory_instructions")
    );
    assert_eq!(target.branch.as_deref(), Some("main"));
    assert_eq!(target.properties.get("domain").map(|s| s.as_str()), Some("software-engineering"));

    assert_eq!(intent.invariants.len(), 2);
    assert_eq!(intent.invariants[0].expression, "complexity <= 250");
    assert_eq!(intent.invariants[1].expression, "test_coverage >= 0.90");
}

#[test]
fn test_parse_workflow_and_phases() {
    let source = r#"
    workflow "Autonomous Feature Construction" {
        gear: 3
        timeout: 7200
        phase "Test Writing" {
            horizon: micro
            concurrency: 4
            step "Synthesize Unit Tests" {
                horizon: nano
                run "pytest test/ -q"
            }
        }
        phase "Verification" {
            horizon: micro
            concurrency: 1
            step "Verify Compliance" {
                exec "./scripts/verify_factory_compliance.sh ."
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse workflow");
    assert_eq!(module.workflows.len(), 1);

    let wf = &module.workflows[0];
    assert_eq!(wf.name, "Autonomous Feature Construction");
    assert_eq!(wf.gear, 3);
    assert_eq!(wf.timeout_seconds, 7200);
    assert_eq!(wf.phases.len(), 2);

    assert_eq!(wf.phases[0].name, "Test Writing");
    assert_eq!(wf.phases[0].horizon, TemporalHorizon::Micro);
    assert_eq!(wf.phases[0].concurrency, 4);
    assert_eq!(wf.phases[0].steps.len(), 1);

    assert_eq!(wf.phases[1].name, "Verification");
    assert_eq!(wf.phases[1].concurrency, 1);
}

#[test]
fn test_parse_all_step_operations() {
    let source = r#"
    workflow "Op Matrix" {
        phase "Ops" {
            step "Complex Step" {
                exec "cargo build --release"
                run "darkos dispatch run audit"
                git "git status --porcelain"
                verify "exit_code == 0"
                assert "memory_leak == false"
                rollback "git reset --hard HEAD"
                retry {
                    max: 5
                    backoff: 10
                }
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse ops");
    let step = &module.workflows[0].phases[0].steps[0];
    assert_eq!(step.name, "Complex Step");
    assert_eq!(step.operations.len(), 7);

    assert_eq!(step.operations[0], StepOp::Exec("cargo build --release".to_string()));
    assert_eq!(step.operations[1], StepOp::Run("darkos dispatch run audit".to_string()));
    assert_eq!(step.operations[2], StepOp::Git("git status --porcelain".to_string()));
    assert_eq!(step.operations[3], StepOp::Verify("exit_code == 0".to_string()));
    assert_eq!(step.operations[4], StepOp::Assert("memory_leak == false".to_string()));
    assert_eq!(step.operations[5], StepOp::Rollback("git reset --hard HEAD".to_string()));
    assert_eq!(step.operations[6], StepOp::Retry { max: 5, backoff_seconds: Some(10) });
}

#[test]
fn test_parse_realistic_manifest_and_json_roundtrip() {
    let source = r#"
    intent "Dynamic Poset Semi-Lattice Task Dispatcher & Topological Wave Engine" {
        epoch: "2026-Q3"
        horizon: meso
        tier: 50
        author: "Dark Software Factory Swarm"
        target {
            repository: "darkos://software-engineering/factory_instructions"
            branch: "main"
        }
        invariants {
            assert "complexity <= 250"
            assert "test_coverage >= 0.90"
            assert "zero_pipe_to_shell == true"
        }
    }

    workflow "Wave Dispatch Execution" {
        gear: 3
        timeout: 3600
        phase "Wave Scheduling" {
            horizon: micro
            concurrency: 1
            step "Calculate Waves" {
                horizon: nano
                run "darkos dispatch plan --format json"
                verify "exit_code == 0"
            }
        }
        phase "Wave Run" {
            horizon: micro
            concurrency: 8
            step "Execute Tasks" {
                horizon: nano
                run "darkos dispatch run test_audit --concurrency 8"
                verify "exit_code == 0"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse realistic manifest");
    assert!(module.intent.is_some());
    assert_eq!(module.workflows.len(), 1);
    assert_eq!(module.workflows[0].phases.len(), 2);

    // Test JSON Serialization and Deserialization roundtrip
    let json_output = module.to_json().expect("Serialization failed");
    assert!(json_output.contains("Dynamic Poset Semi-Lattice Task Dispatcher"));
    assert!(json_output.contains("Wave Dispatch Execution"));

    let roundtripped = darklang_core::DarkIRModule::from_json(&json_output).expect("Deserialization failed");
    assert_eq!(module, roundtripped);
}

#[test]
fn test_syntax_errors() {
    // Missing closing brace
    let err = parse_source("intent \"Missing Brace\" { tier: 10").unwrap_err();
    assert!(format!("{}", err).contains("Unexpected end of file"));

    // Unexpected keyword
    let err = parse_source("invalid_keyword \"test\" {}").unwrap_err();
    assert!(format!("{}", err).contains("Expected 'intent' or 'workflow'"));
}
