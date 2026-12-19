use darklang_core::diagnostics::DiagnosticFormatter;
use darklang_core::parser::ParseError;
use darklang_core::solver::{DiagnosticSeverity, SolverDiagnostic};
use darklang_core::token::Span;
use std::process::Command;

#[test]
fn test_diagnostic_formatter_solver() {
    let source = "intent \"test\" {\n    tier: 99\n}";
    let diag = SolverDiagnostic::new(
        "TIER-001",
        DiagnosticSeverity::Warning,
        "Non-standard Poset tier 99",
        Span::new(2, 11, 25, 2),
        Some("Align tier with canonical Poset semi-lattice strata"),
    );

    let formatted = DiagnosticFormatter::format_solver_diagnostic(source, "test.dark", &diag);
    assert!(formatted.contains("[TIER-001]"));
    assert!(formatted.contains("warning"));
    assert!(formatted.contains("Non-standard Poset tier 99"));
    assert!(formatted.contains("--> test.dark:2:11"));
    assert!(formatted.contains("tier: 99"));
    assert!(formatted.contains("^^"));
    assert!(formatted.contains("help: Align tier with canonical Poset semi-lattice strata"));
}

#[test]
fn test_diagnostic_formatter_parse_error() {
    let source = "workflow \"broken\" {\n    timeout: invalid\n}";
    let err = ParseError::UnexpectedToken {
        expected: "integer literal".to_string(),
        found: "invalid".to_string(),
        span: Span::new(2, 14, 33, 7),
    };

    let formatted = DiagnosticFormatter::format_parse_error(source, "broken.dark", &err);
    assert!(formatted.contains("error[SYNTAX]"));
    assert!(formatted.contains("--> broken.dark:2:14"));
    assert!(formatted.contains("timeout: invalid"));
    assert!(formatted.contains("^^^^^^^"));
}

#[test]
fn test_cli_version_and_help() {
    let bin_path = env!("CARGO_BIN_EXE_darklang");

    let version_out = Command::new(bin_path)
        .arg("version")
        .output()
        .expect("Failed to run darklang version");
    assert!(version_out.status.success());
    let v_str = String::from_utf8_lossy(&version_out.stdout);
    assert!(v_str.contains("darklang v2.0.0"));

    let help_out = Command::new(bin_path)
        .arg("help")
        .output()
        .expect("Failed to run darklang help");
    assert!(help_out.status.success());
    let h_str = String::from_utf8_lossy(&help_out.stdout);
    assert!(h_str.contains("USAGE:"));
    assert!(h_str.contains("COMMANDS:"));
}

#[test]
fn test_cli_check_canonical_template() {
    let bin_path = env!("CARGO_BIN_EXE_darklang");
    let template_path = "../../templates/DARKLANG_MANIFEST_TEMPLATE.dark";

    let check_out = Command::new(bin_path)
        .args(["check", template_path])
        .output()
        .expect("Failed to run darklang check");
    assert!(check_out.status.success());
    let stdout = String::from_utf8_lossy(&check_out.stdout);
    assert!(stdout.contains("Manifest is VALID"));
    assert!(stdout.contains("Invariants Passed: 4"));

    let json_out = Command::new(bin_path)
        .args(["check", template_path, "--json"])
        .output()
        .expect("Failed to run darklang check --json");
    assert!(json_out.status.success());
    let json_str = String::from_utf8_lossy(&json_out.stdout);
    assert!(json_str.contains("\"is_valid\": true"));
}

#[test]
fn test_cli_inspect_canonical_template() {
    let bin_path = env!("CARGO_BIN_EXE_darklang");
    let template_path = "../../templates/DARKLANG_MANIFEST_TEMPLATE.dark";

    let inspect_out = Command::new(bin_path)
        .args(["inspect", template_path])
        .output()
        .expect("Failed to run darklang inspect");
    assert!(inspect_out.status.success());
    let stdout = String::from_utf8_lossy(&inspect_out.stdout);
    assert!(stdout.contains("Strata 01: Intent"));
    assert!(stdout.contains("AutonomousFeatureConstruction"));
    assert!(stdout.contains("Strata 04: Workflows"));

    let json_out = Command::new(bin_path)
        .args(["inspect", template_path, "--json"])
        .output()
        .expect("Failed to run darklang inspect --json");
    assert!(json_out.status.success());
    let json_str = String::from_utf8_lossy(&json_out.stdout);
    assert!(json_str.contains("\"name\": \"AutonomousFeatureConstruction\""));
}

#[test]
fn test_cli_compile_and_output_file() {
    let bin_path = env!("CARGO_BIN_EXE_darklang");
    let template_path = "../../templates/DARKLANG_MANIFEST_TEMPLATE.dark";
    let tmp_out = "/tmp/test_darklang_compile_output.json";

    let compile_out = Command::new(bin_path)
        .args(["compile", template_path, "-o", tmp_out])
        .output()
        .expect("Failed to run darklang compile");
    assert!(compile_out.status.success());
    let stdout = String::from_utf8_lossy(&compile_out.stdout);
    assert!(stdout.contains("Compiled"));

    let read_json = std::fs::read_to_string(tmp_out).expect("Failed to read compiled file");
    assert!(read_json.contains("\"version\": \"1.0.0\""));
    let _ = std::fs::remove_file(tmp_out);
}

#[test]
fn test_cli_check_failure_exit_code() {
    let bin_path = env!("CARGO_BIN_EXE_darklang");
    let bad_file = "/tmp/bad_manifest_test.dark";
    std::fs::write(
        bad_file,
        r#"
        intent "bad_term" {
            tier: 60
            horizon: meso
        }
        workflow "spin" {
            timeout: 999999
            gear: 3
            phase "p" {
                step "s" {
                    exec "bad"
                }
            }
        }
    "#,
    )
    .unwrap();

    let check_out = Command::new(bin_path)
        .args(["check", bad_file])
        .output()
        .expect("Failed to run darklang check");
    assert!(!check_out.status.success());
    assert_eq!(check_out.status.code(), Some(1));
    let stdout = String::from_utf8_lossy(&check_out.stdout);
    assert!(stdout.contains("FAILED static verification"));
    assert!(stdout.contains("[TERM-001] error"));

    let _ = std::fs::remove_file(bad_file);
}
