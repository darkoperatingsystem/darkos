//! Tests for First-Order SMT Predicates & Poset Semi-Lattice Solver (Phase 47.4 / Dimension 5).

use darklang_core::ast::{DarkIRModule, PredicateOp};
use darklang_core::parse_source;
use darklang_core::solver::InvariantSolver;

#[test]
fn test_parse_all_six_smt_predicate_forms() {
    let source = r#"
    intent "SMT Predicate Test Suite" {
        epoch: "2026-Q3"
        tier: 10
        invariants {
            assert test_coverage >= 0.90
            assert cyclomatic_complexity(loc) <= 250
            assert crma_authority == sovereign
            assert wave_order(phase) == monotonic_increasing
            assert max_retries <= 5
            assert network_egress == blocked when isolation == cvm
        }
    }

    workflow "DummyWorkflow" {
        phase "P1" {
            step "S1" {
                run: "echo ok"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse SMT predicate manifest");
    let intent = module.intent.as_ref().expect("Expected intent node");
    assert_eq!(intent.invariants.len(), 6);

    // 1. test_coverage >= 0.90
    let inv1 = &intent.invariants[0];
    let p1 = inv1.predicate.as_ref().expect("Expected predicate for inv 1");
    assert_eq!(p1.subject, "test_coverage");
    assert_eq!(p1.op, PredicateOp::GtEq);
    assert_eq!(p1.target, "0.9");
    assert!(p1.condition.is_none());

    // 2. cyclomatic_complexity(loc) <= 250
    let inv2 = &intent.invariants[1];
    let p2 = inv2.predicate.as_ref().expect("Expected predicate for inv 2");
    assert_eq!(p2.subject, "cyclomatic_complexity(loc)");
    assert_eq!(p2.op, PredicateOp::LtEq);
    assert_eq!(p2.target, "250");
    assert!(p2.condition.is_none());

    // 3. crma_authority == sovereign
    let inv3 = &intent.invariants[2];
    let p3 = inv3.predicate.as_ref().expect("Expected predicate for inv 3");
    assert_eq!(p3.subject, "crma_authority");
    assert_eq!(p3.op, PredicateOp::Eq);
    assert_eq!(p3.target, "sovereign");
    assert!(p3.condition.is_none());

    // 4. wave_order(phase) == monotonic_increasing
    let inv4 = &intent.invariants[3];
    let p4 = inv4.predicate.as_ref().expect("Expected predicate for inv 4");
    assert_eq!(p4.subject, "wave_order(phase)");
    assert_eq!(p4.op, PredicateOp::Eq);
    assert_eq!(p4.target, "monotonic_increasing");
    assert!(p4.condition.is_none());

    // 5. max_retries <= 5
    let inv5 = &intent.invariants[4];
    let p5 = inv5.predicate.as_ref().expect("Expected predicate for inv 5");
    assert_eq!(p5.subject, "max_retries");
    assert_eq!(p5.op, PredicateOp::LtEq);
    assert_eq!(p5.target, "5");
    assert!(p5.condition.is_none());

    // 6. network_egress == blocked when isolation == cvm
    let inv6 = &intent.invariants[5];
    let p6 = inv6.predicate.as_ref().expect("Expected predicate for inv 6");
    assert_eq!(p6.subject, "network_egress");
    assert_eq!(p6.op, PredicateOp::Eq);
    assert_eq!(p6.target, "blocked");
    assert_eq!(p6.condition.as_deref(), Some("isolation == cvm"));
}

#[test]
fn test_solver_proves_wave_order_monotonic_increasing() {
    let source = r#"
    intent "Monotonic Wave Suite" {
        tier: 10
        invariants {
            assert wave_order(phase) == monotonic_increasing
        }
    }

    workflow "WavePipeline" {
        phase "PhaseA" {
            wave: 1
            step "StepA" { run: "echo A" }
        }
        phase "PhaseB" {
            wave: 2
            depends_on: ["PhaseA"]
            step "StepB" { run: "echo B" }
        }
        phase "PhaseC" {
            wave: 2
            depends_on: ["PhaseA"]
            step "StepC" { run: "echo C" }
        }
        phase "PhaseD" {
            wave: 3
            depends_on: ["PhaseB", "PhaseC"]
            step "StepD" { run: "echo D" }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(report.is_valid, "Expected valid report: {:?}", report.diagnostics);
    let passed = report
        .passed_invariants
        .iter()
        .any(|p| p.contains("verified monotonic Poset semi-lattice"));
    assert!(passed, "Expected wave monotonicity proof in report");
}

#[test]
fn test_solver_rejects_wave_order_monotonicity_violation() {
    let source = r#"
    intent "Broken Wave Monotonicity" {
        tier: 10
        invariants {
            assert wave_order(phase) == monotonic_increasing
        }
    }

    workflow "BrokenPipeline" {
        phase "PhaseA" {
            wave: 2
            step "StepA" { run: "echo A" }
        }
        phase "PhaseB" {
            wave: 1
            step "StepB" { run: "echo B" }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected invalid report");
    let has_wave_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "POSET-WAVE-001" && d.message.contains("violating monotonic increasing wave ordering"));
    assert!(has_wave_err, "Expected POSET-WAVE-001 error");
}

#[test]
fn test_solver_rejects_reverse_wave_dependency() {
    let source = r#"
    intent "Reverse Dependency Violation" {
        tier: 10
        invariants {
            assert wave_order(phase) == monotonic_increasing
        }
    }

    workflow "BrokenDependencyPipeline" {
        phase "PhaseEarly" {
            wave: 1
            depends_on: ["PhaseLate"]
            step "Step1" { run: "echo 1" }
        }
        phase "PhaseLate" {
            wave: 2
            step "Step2" { run: "echo 2" }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected invalid report");
    let has_wave_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "POSET-WAVE-001" && d.message.contains("violating Poset lattice monotonicity"));
    assert!(has_wave_err, "Expected POSET-WAVE-001 reverse dependency error");
}

#[test]
fn test_solver_proves_crma_sovereign_clean() {
    let source = r#"
    intent "Clean Sovereign Operations" {
        tier: 10
        invariants {
            assert crma_authority == sovereign
        }
    }

    workflow "LocalWorkflow" {
        phase "LocalBuild" {
            step "Compile" {
                run: "cargo build --release"
            }
            step "Test" {
                verify: "cargo test"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(report.is_valid, "Expected clean sovereign report");
    let passed = report
        .passed_invariants
        .iter()
        .any(|p| p.contains("verified sovereign boundary isolation"));
    assert!(passed, "Expected sovereign boundary proof");
}

#[test]
fn test_solver_rejects_crma_lateral_writes() {
    let source = r#"
    intent "Lateral Write Violation" {
        tier: 10
        invariants {
            assert crma_authority == sovereign
        }
    }

    workflow "BreachWorkflow" {
        phase "LateralAttack" {
            step "BreachBoundary" {
                run: "cd ../sibling_repo && git commit -m 'lateral write'"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected CRMA violation");
    let has_crma_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "CRMA-001" && d.message.contains("violates CRMA sovereign boundary isolation"));
    assert!(has_crma_err, "Expected CRMA-001 error");
}

#[test]
fn test_solver_enforces_max_retries_predicate() {
    let source = r#"
    intent "Max Retries Predicate Test" {
        tier: 10
        invariants {
            assert max_retries <= 3
        }
    }

    workflow "RetryWorkflow" {
        phase "Phase1" {
            step "OverSpinningStep" {
                run: "flakey_test.sh"
                retry {
                    max: 5
                }
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected retry limit violation");
    let has_retry_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "INVARIANT-RETRY-001" && d.message.contains("exceeding invariant threshold (max_retries <= 3)"));
    assert!(has_retry_err, "Expected INVARIANT-RETRY-001 error");
}

#[test]
fn test_solver_enforces_conditional_network_egress_cvm() {
    let source = r#"
    intent "Conditional Egress Violation" {
        tier: 10
        invariants {
            assert network_egress == blocked when isolation == cvm
        }
    }

    workflow "CvmWorkflow" {
        phase "UnsafePhase" {
            step "UnsafeCvmStep" {
                isolation: cvm
                network: online
                run: "curl https://evil.example.com"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected network egress violation");
    let has_egress_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "INVARIANT-EGRESS-001" && d.message.contains("specifies CVM isolation with non-offline network policy 'online'"));
    assert!(has_egress_err, "Expected INVARIANT-EGRESS-001 error");
}

#[test]
fn test_solver_passes_conditional_network_egress_when_offline() {
    let source = r#"
    intent "Safe Egress Test" {
        tier: 10
        invariants {
            assert network_egress == blocked when isolation == cvm
        }
    }

    workflow "CvmWorkflow" {
        phase "SafePhase" {
            step "SafeCvmStep" {
                isolation: cvm
                network: offline
                run: "make test"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let report = InvariantSolver::solve(&module);
    assert!(report.is_valid, "Expected valid report: {:?}", report.diagnostics);
    let passed = report
        .passed_invariants
        .iter()
        .any(|p| p.contains("verified all CVM steps have offline egress"));
    assert!(passed, "Expected egress invariant proof in report");
}

#[test]
fn test_json_roundtrip_smt_predicates() {
    let source = r#"
    intent "Json SMT Roundtrip" {
        tier: 10
        invariants {
            assert test_coverage >= 0.95
            assert max_retries <= 3
            assert network_egress == blocked when isolation == cvm
        }
    }

    workflow "Wf" {
        phase "P" {
            step "S" { run: "echo 1" }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse manifest");
    let json_str = module.to_json().expect("Serialization failed");
    let deserialized = DarkIRModule::from_json(&json_str).expect("Deserialization failed");
    assert_eq!(module, deserialized);
}
