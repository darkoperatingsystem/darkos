//! Tests for DarkLang Dimension 6: Ontological SHACL Shape Invariants.

use darklang_core::lexer::Lexer;
use darklang_core::parser::Parser;
use darklang_core::solver::{DiagnosticSeverity, InvariantSolver};

#[test]
fn test_solver_passes_resolvable_ontological_shape() {
    let source = r#"
        intent "onto_test" {
            tier: 40
            horizon: meso

            invariants {
                assert conforms_to == "shapes/intent.shacl.ttl"
                assert shape == "dsf:FactoryIntentShape"
            }
        }

        workflow "verify_wf" {
            timeout: 60
            phase "p1" {
                step "s1" {
                    exec "cargo check"
                }
            }
        }
    "#;

    let shapes_dir = std::path::Path::new(env!("CARGO_TARGET_TMPDIR")).join("darklang-shapes");
    std::fs::create_dir_all(&shapes_dir).expect("create shapes dir");
    std::fs::write(shapes_dir.join("intent.shacl.ttl"), "@prefix sh: <http://www.w3.org/ns/shacl#> .\n")
        .expect("write shape");
    std::env::set_var("DARKLANG_SHAPES_DIR", &shapes_dir);

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(report.is_valid, "Expected solver to pass for resolvable shape, got: {:?}", report.diagnostics);
    assert_eq!(report.errors_count, 0);
    assert!(
        report
            .passed_invariants
            .iter()
            .any(|p| p.contains("verified ontological SHACL shape contract")),
        "Expected passed_invariants to contain verified shape invariant"
    );
}

#[test]
fn test_solver_rejects_unresolvable_ontological_shape() {
    let source = r#"
        intent "unresolvable_shape" {
            tier: 48
            horizon: meso

            invariants {
                assert conforms_to == "shapes/missing_nonexistent_shape_file.ttl"
            }
        }

        workflow "verify_wf" {
            timeout: 60
            phase "p1" {
                step "s1" {
                    exec "true"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid, "Expected solver to reject unresolvable shape file");
    assert!(report.has_errors());
    let shape_diag = report
        .diagnostics
        .iter()
        .find(|d| d.code == "INVARIANT-SHAPE-001" && d.severity == DiagnosticSeverity::Fatal);
    assert!(shape_diag.is_some(), "Expected INVARIANT-SHAPE-001 diagnostic");
}

#[test]
fn test_solver_passes_valid_subsumption() {
    let source = r#"
        intent "valid_subsumption" {
            tier: 32
            horizon: micro

            invariants {
                assert "dsfo:SwarmWorker" subclass_of "bfo:Continuant"
                assert "cco:AutonomousSoftwareAgent" subclass_of "bfo:MaterialEntity"
                assert "dsfo:SoftwareCompilationProcess" subclass_of "bfo:Process"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(report.is_valid, "Expected valid subsumption to pass: {:?}", report.diagnostics);
    assert_eq!(report.errors_count, 0);
    assert_eq!(report.passed_invariants.len(), 3);
}

#[test]
fn test_solver_rejects_invalid_subsumption() {
    let source = r#"
        intent "invalid_subsumption" {
            tier: 32
            horizon: micro

            invariants {
                assert "dsfo:CodeRepository" subclass_of "cco:AutonomousSoftwareAgent"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    let diag = report.diagnostics.iter().find(|d| d.code == "INVARIANT-SUBSUMPTION-001");
    assert!(diag.is_some(), "Expected INVARIANT-SUBSUMPTION-001 diagnostic");
}

#[test]
fn test_solver_rejects_unknown_concept() {
    let source = r#"
        intent "unknown_concept" {
            tier: 32
            horizon: micro

            invariants {
                assert "dsfo:NonExistentConcept" subclass_of "bfo:Continuant"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    let diag = report.diagnostics.iter().find(|d| d.code == "INVARIANT-ONTO-001");
    assert!(diag.is_some(), "Expected INVARIANT-ONTO-001 diagnostic");
}

#[test]
fn test_solver_rejects_disjoint_classification() {
    let source = r#"
        intent "disjoint_violation" {
            tier: 32
            horizon: micro

            invariants {
                assert "dsfo:SwarmWorker" subclass_of "cco:AutomatedProcess"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    let diag = report.diagnostics.iter().find(|d| d.code == "INVARIANT-DISJOINT-001");
    assert!(diag.is_some(), "Expected INVARIANT-DISJOINT-001 diagnostic");
}

#[test]
fn test_solver_passes_and_rejects_explicit_disjointness() {
    let valid_source = r#"
        intent "explicit_disjoint_pass" {
            tier: 32
            horizon: micro

            invariants {
                assert "bfo:Continuant" disjoint_with "bfo:Occurrent"
                assert "bfo:MaterialEntity" disjoint_with "bfo:ImmaterialEntity"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens = Lexer::tokenize(valid_source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);
    assert!(report.is_valid, "Expected disjointness assertions to pass: {:?}", report.diagnostics);

    let invalid_source = r#"
        intent "explicit_disjoint_fail" {
            tier: 32
            horizon: micro

            invariants {
                assert "bfo:MaterialEntity" disjoint_with "bfo:Continuant"
            }
        }

        workflow "w" {
            phase "p" {
                step "s" {
                    exec "cargo build"
                }
            }
        }
    "#;

    let tokens2 = Lexer::tokenize(invalid_source).expect("Lexer failed");
    let module2 = Parser::parse(&tokens2).expect("Parser failed");
    let report2 = InvariantSolver::solve(&module2);
    assert!(!report2.is_valid);
    let diag2 = report2.diagnostics.iter().find(|d| d.code == "INVARIANT-DISJOINT-001");
    assert!(diag2.is_some(), "Expected INVARIANT-DISJOINT-001 for non-disjoint concepts");
}

