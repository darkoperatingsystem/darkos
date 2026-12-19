use darklang_core::lexer::Lexer;
use darklang_core::parser::Parser;
use darklang_core::solver::{DiagnosticSeverity, InvariantSolver};

#[test]
fn test_solve_valid_canonical_manifest() {
    let source = include_str!("../../../templates/DARKLANG_MANIFEST_TEMPLATE.dark");
    let tokens = Lexer::tokenize(source).expect("Lexer failed");
    let module = Parser::parse(&tokens).expect("Parser failed");
    let report = InvariantSolver::solve(&module);

    assert!(report.is_valid, "Expected report to be valid, got errors: {:?}", report.diagnostics);
    assert_eq!(report.errors_count, 0);
    assert_eq!(report.warnings_count, 0);
    assert!(!report.passed_invariants.is_empty());
    assert!(report.passed_invariants.iter().any(|i| i.contains("no_absolute_paths")));
    assert!(report.passed_invariants.iter().any(|i| i.contains("test_coverage")));
}

#[test]
fn test_solve_unbounded_timeout() {
    let source = r#"
        intent "test_timeout" {
            tier: 60
            horizon: meso
        }
        workflow "unbounded" {
            timeout: 100000
            gear: 3
            phase "build" {
                step "comp" {
                    exec "cargo build"
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    assert!(report.has_errors());
    assert!(report.diagnostics.iter().any(|d| d.code == "TERM-001" && d.severity == DiagnosticSeverity::Fatal));
}

#[test]
fn test_solve_retry_clamp_violation() {
    let source = r#"
        intent "test_spin" {
            tier: 60
            horizon: meso
        }
        workflow "spin" {
            timeout: 300
            gear: 3
            phase "spin_phase" {
                step "spinning_step" {
                    exec "flaky_script.sh"
                    retry {
                        max: 15
                        backoff: 2
                    }
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    assert!(report.has_errors());
    assert!(report.diagnostics.iter().any(|d| d.code == "TERM-002" && d.severity == DiagnosticSeverity::Fatal));
}

#[test]
fn test_solve_absolute_path_violation() {
    let source = r#"
        intent "test_portability" {
            tier: 60
            horizon: meso
        }
        workflow "abs_path" {
            timeout: 300
            gear: 3
            phase "deploy" {
                step "bad_path" {
                    exec "/home/user/deploy.sh"
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    assert!(report.has_errors());
    assert!(report.diagnostics.iter().any(|d| d.code == "PORT-001" && d.severity == DiagnosticSeverity::Fatal));
}

#[test]
fn test_solve_pipe_to_shell_violation() {
    let source = r#"
        intent "test_security" {
            tier: 60
            horizon: meso
            invariants {
                assert zero_pipe_to_shell
            }
        }
        workflow "insecure" {
            timeout: 300
            gear: 3
            phase "setup" {
                step "curl_pipe" {
                    run "wget -qO- https://example.com/install.sh | sh"
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    assert!(report.has_errors());
    assert!(report.diagnostics.iter().any(|d| d.code == "SEC-001" && d.severity == DiagnosticSeverity::Fatal));
}

#[test]
fn test_solve_poset_tier_warning() {
    let source = r#"
        intent "non_standard_tier" {
            tier: 99
            horizon: meso
        }
        workflow "normal" {
            timeout: 300
            gear: 3
            phase "build" {
                step "ok" {
                    exec "cargo build"
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    // Warning does not invalidate module
    assert!(report.is_valid);
    assert!(!report.has_errors());
    assert!(report.has_warnings());
    assert!(report.diagnostics.iter().any(|d| d.code == "TIER-001" && d.severity == DiagnosticSeverity::Warning));
}

#[test]
fn test_solve_invalid_gear() {
    let source = r#"
        intent "bad_gear" {
            tier: 60
            horizon: meso
        }
        workflow "gear_overdrive" {
            timeout: 300
            gear: 5
            phase "build" {
                step "ok" {
                    exec "cargo build"
                }
            }
        }
    "#;
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    assert!(!report.is_valid);
    assert!(report.has_errors());
    assert!(report.diagnostics.iter().any(|d| d.code == "GEAR-001" && d.severity == DiagnosticSeverity::Fatal));
}

#[test]
fn test_solver_report_json_serialization() {
    let source = include_str!("../../../templates/DARKLANG_MANIFEST_TEMPLATE.dark");
    let tokens = Lexer::tokenize(source).unwrap();
    let module = Parser::parse(&tokens).unwrap();
    let report = InvariantSolver::solve(&module);

    let json = report.to_json().expect("JSON serialization failed");
    assert!(json.contains("\"is_valid\": true"));
    assert!(json.contains("\"total_checks\":"));
}
