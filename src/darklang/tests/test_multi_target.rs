//! Tests for Multi-Repository Wave Topology & Target Coordinates (Phase 47.1 / CAP-DARKLANG-V3).

use darklang_core::ast::{DarkIRModule, StepOp, TemporalHorizon};
use darklang_core::parse_source;

#[test]
fn test_parse_multi_target_block() {
    let source = r#"
    intent "Edge Mesh Coordination" {
        epoch: "2026-Q3"
        horizon: macro
        tier: 5
        targets {
            domain: "hardware-iot"
            repos: ["MPU6050_driver", "HiveMQEdgeI2C"]
            depends_on: ["darkos://systems-programming/darkos-kernel"]
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse multi-target intent");
    let intent = module.intent.expect("Intent block missing");

    assert!(intent.target.is_none());
    let targets = intent.targets.expect("Targets block missing");
    assert_eq!(targets.domain.as_deref(), Some("hardware-iot"));
    assert_eq!(targets.repos, vec!["MPU6050_driver", "HiveMQEdgeI2C"]);
    assert_eq!(
        targets.depends_on,
        vec!["darkos://systems-programming/darkos-kernel"]
    );
}

#[test]
fn test_parse_phase_wave_domain_depends_on() {
    let source = r#"
    intent "Multi Wave Intent" {
        targets {
            domain: "cross-layer"
            repos: ["repo-a", "repo-b"]
        }
    }

    workflow "WavePipeline" {
        gear: 3
        phase "Wave01_Foundation" {
            wave: 1
            domain: "systems-programming"
            horizon: micro
            concurrency: 4
            step "CompileKernel" {
                run "cargo build --release"
            }
        }
        phase "Wave02_EdgeServices" {
            wave: 2
            domain: "hardware-iot"
            depends_on: ["Wave01_Foundation"]
            concurrency: 2
            step "DeployBroker" {
                depends_on: ["CompileKernel"]
                run "./deploy_broker.sh"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse wave pipeline");
    let wf = &module.workflows[0];
    assert_eq!(wf.phases.len(), 2);

    let p1 = &wf.phases[0];
    assert_eq!(p1.name, "Wave01_Foundation");
    assert_eq!(p1.wave, Some(1));
    assert_eq!(p1.domain.as_deref(), Some("systems-programming"));
    assert_eq!(p1.horizon, TemporalHorizon::Micro);
    assert_eq!(p1.concurrency, 4);
    assert!(p1.depends_on.is_empty());
    assert!(p1.steps[0].depends_on.is_empty());

    let p2 = &wf.phases[1];
    assert_eq!(p2.name, "Wave02_EdgeServices");
    assert_eq!(p2.wave, Some(2));
    assert_eq!(p2.domain.as_deref(), Some("hardware-iot"));
    assert_eq!(p2.depends_on, vec!["Wave01_Foundation"]);
    assert_eq!(p2.concurrency, 2);

    let s2 = &p2.steps[0];
    assert_eq!(s2.name, "DeployBroker");
    assert_eq!(s2.depends_on, vec!["CompileKernel"]);
    assert_eq!(s2.operations.len(), 1);
    assert_eq!(s2.operations[0], StepOp::Run("./deploy_broker.sh".to_string()));
}

#[test]
fn test_array_identifiers_and_trailing_commas() {
    let source = r#"
    intent "Unquoted Arrays" {
        targets {
            domain: "data-engineering"
            repos: [repo_one, repo_two,]
            depends_on: [foundation_repo,]
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse unquoted arrays");
    let targets = module.intent.unwrap().targets.unwrap();
    assert_eq!(targets.repos, vec!["repo_one", "repo_two"]);
    assert_eq!(targets.depends_on, vec!["foundation_repo"]);
}

#[test]
fn test_json_ast_roundtrip_targets() {
    let source = r#"
    intent "Serialization Test" {
        epoch: "2026-Q3"
        horizon: meso
        tier: 7
        targets {
            domain: "robotics-control"
            repos: ["actuator-firmware", "sensor-fusion"]
            depends_on: ["rtos-bsp"]
        }
    }
    workflow "DeployMesh" {
        gear: 2
        phase "Wave1" {
            wave: 1
            domain: "embedded"
            depends_on: ["InitPhase"]
            step "FlashFirmware" {
                depends_on: ["CheckVoltage"]
                exec "flash-tool --verify"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Parse failed");
    let json = module.to_json().expect("Serialization failed");

    let parsed_back: DarkIRModule = serde_json::from_str(&json).expect("Deserialization failed");
    let targets = parsed_back.intent.as_ref().unwrap().targets.as_ref().unwrap();
    assert_eq!(targets.domain.as_deref(), Some("robotics-control"));
    assert_eq!(targets.repos, vec!["actuator-firmware", "sensor-fusion"]);
    assert_eq!(targets.depends_on, vec!["rtos-bsp"]);

    let phase = &parsed_back.workflows[0].phases[0];
    assert_eq!(phase.wave, Some(1));
    assert_eq!(phase.domain.as_deref(), Some("embedded"));
    assert_eq!(phase.depends_on, vec!["InitPhase"]);

    let step = &phase.steps[0];
    assert_eq!(step.depends_on, vec!["CheckVoltage"]);
}

#[test]
fn test_template_backward_compatibility() {
    let template_path = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../templates/DARKLANG_MANIFEST_TEMPLATE.dark"
    );
    let content = std::fs::read_to_string(template_path)
        .expect("Failed to read DARKLANG_MANIFEST_TEMPLATE.dark");

    let module = parse_source(&content).expect("Failed to parse standard manifest template");
    let intent = module.intent.expect("Expected intent in template");

    // Single-repo target must still be present and targets must be None
    assert!(intent.target.is_some());
    assert!(intent.targets.is_none());
}
