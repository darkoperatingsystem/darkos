//! Tests for Sandboxing, Virtualization & Resource Quota Directives (Phase 47.3 / Dimension 3).

use darklang_core::ast::{DarkIRModule, IsolationKind, NetworkPolicy};
use darklang_core::parse_source;
use darklang_core::solver::InvariantSolver;

#[test]
fn test_parse_cvm_sandboxed_step_inline() {
    let source = r#"
    intent "CVM Sandboxed Build" {
        epoch: "2026-Q3"
        tier: 10
    }

    workflow "SecureBuild" {
        phase "BuildPhase" {
            step "CompileUntrustedCode" {
                isolation: cvm
                cow: true
                network: offline
                memory: "4G"
                cpus: 2
                run: "cargo build --release"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse CVM sandboxed step");
    let step = &module.workflows[0].phases[0].steps[0];
    assert_eq!(step.name, "CompileUntrustedCode");

    let sb = step.sandbox.as_ref().expect("Expected sandbox configuration");
    assert_eq!(sb.isolation, IsolationKind::Cvm);
    assert!(sb.cow);
    assert_eq!(sb.network, NetworkPolicy::Offline);
    assert_eq!(sb.memory.as_deref(), Some("4G"));
    assert_eq!(sb.cpus, Some(2));
}

#[test]
fn test_parse_kvm_virtualization_step() {
    let source = r#"
    intent "Hardware Appliance Test" {
        tier: 20
    }

    workflow "VirtualizationPipeline" {
        phase "BootVerification" {
            step "HardwareBootAppliance" {
                isolation: kvm
                image: "darkos://appliances/darkos-kernel.qcow2"
                cpus: 4
                memory: 8GB
                verify: "darkos kvm probe --status ready"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse KVM virtualization step");
    let step = &module.workflows[0].phases[0].steps[0];
    assert_eq!(step.name, "HardwareBootAppliance");

    let sb = step.sandbox.as_ref().expect("Expected sandbox configuration");
    assert_eq!(sb.isolation, IsolationKind::Kvm);
    assert!(!sb.cow);
    assert_eq!(sb.network, NetworkPolicy::Offline);
    assert_eq!(sb.image.as_deref(), Some("darkos://appliances/darkos-kernel.qcow2"));
    assert_eq!(sb.cpus, Some(4));
    assert_eq!(sb.memory.as_deref(), Some("8GB"));
}

#[test]
fn test_parse_sandbox_block_syntax() {
    let source = r#"
    intent "Block Sandbox Test" {
        tier: 10
    }

    workflow "BlockWorkflow" {
        phase "Testing" {
            step "IsolatedRun" {
                sandbox {
                    isolation: cvm
                    cow: true
                    network: bridge
                    memory: "2G"
                    cpus: 1
                }
                exec "pytest test/"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse sandbox block syntax");
    let step = &module.workflows[0].phases[0].steps[0];
    let sb = step.sandbox.as_ref().expect("Expected sandbox block configuration");
    assert_eq!(sb.isolation, IsolationKind::Cvm);
    assert!(sb.cow);
    assert_eq!(sb.network, NetworkPolicy::Bridge);
    assert_eq!(sb.memory.as_deref(), Some("2G"));
    assert_eq!(sb.cpus, Some(1));
}

#[test]
fn test_parse_resources_block_syntax() {
    let source = r#"
    intent "Resources Quota Test" {
        tier: 10
    }

    workflow "QuotaWorkflow" {
        phase "HeavyComputation" {
            step "ModelInference" {
                isolation: cvm
                resources {
                    memory: "16G"
                    cpus: 8
                }
                run: "python3 eval_suite.py"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse resources block syntax");
    let step = &module.workflows[0].phases[0].steps[0];
    let sb = step.sandbox.as_ref().expect("Expected sandbox config with resources");
    assert_eq!(sb.isolation, IsolationKind::Cvm);
    assert_eq!(sb.memory.as_deref(), Some("16G"));
    assert_eq!(sb.cpus, Some(8));
}

#[test]
fn test_phase_level_sandbox_declaration() {
    let source = r#"
    intent "Phase Level Sandbox" {
        tier: 10
    }

    workflow "EnclaveWorkflow" {
        phase "EnclavePhase" {
            isolation: cvm
            cow: true
            network: offline

            step "EnclaveStep1" {
                run: "step1.sh"
            }

            step "EnclaveStep2" {
                isolation: host
                run: "step2.sh"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse phase-level sandbox");
    let phase = &module.workflows[0].phases[0];
    let psb = phase.sandbox.as_ref().expect("Expected phase sandbox config");
    assert_eq!(psb.isolation, IsolationKind::Cvm);
    assert!(psb.cow);
    assert_eq!(psb.network, NetworkPolicy::Offline);

    let step1 = &phase.steps[0];
    assert!(step1.sandbox.is_none());

    let step2 = &phase.steps[1];
    let s2sb = step2.sandbox.as_ref().expect("Expected step2 override");
    assert_eq!(s2sb.isolation, IsolationKind::Host);
}

#[test]
fn test_solver_kvm_requires_appliance_image_fatal() {
    let source = r#"
    intent "Invalid KVM Step" {
        tier: 10
    }

    workflow "VirtualizationPipeline" {
        phase "Boot" {
            step "BootWithoutImage" {
                isolation: kvm
                cpus: 2
                verify: "echo running"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse module");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected solver report to be invalid");
    let has_sandbox_err = report
        .diagnostics
        .iter()
        .any(|d| d.code == "SANDBOX-001" && d.message.contains("requires an appliance disk 'image'"));
    assert!(has_sandbox_err, "Expected SANDBOX-001 error for missing image");
}

#[test]
fn test_solver_kvm_with_image_passes() {
    let source = r#"
    intent "Valid KVM Step" {
        tier: 10
    }

    workflow "VirtualizationPipeline" {
        phase "Boot" {
            step "BootWithImage" {
                isolation: kvm
                image: "darkos://appliances/darkos-kernel.qcow2"
                cpus: 2
                verify: "echo running"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse module");
    let report = InvariantSolver::solve(&module);
    let has_sandbox_err = report.diagnostics.iter().any(|d| d.code == "SANDBOX-001");
    assert!(!has_sandbox_err, "Expected no SANDBOX-001 error when image is specified");
}

#[test]
fn test_solver_phase_inherited_kvm_requires_image() {
    let source = r#"
    intent "Phase Inherited KVM Missing Image" {
        tier: 10
    }

    workflow "PhaseKvmWorkflow" {
        phase "KvmPhase" {
            isolation: kvm

            step "StepWithoutImage" {
                run: "echo booting"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse module");
    let report = InvariantSolver::solve(&module);
    assert!(!report.is_valid, "Expected solver report to be invalid");
    let has_sandbox_err = report.diagnostics.iter().any(|d| d.code == "SANDBOX-001");
    assert!(has_sandbox_err, "Expected phase-inherited KVM to require image");
}

#[test]
fn test_darkir_module_sandbox_json_roundtrip() {
    let source = r#"
    intent "Sandbox Serialization" {
        tier: 10
    }

    workflow "JsonWorkflow" {
        phase "SerializePhase" {
            sandbox {
                isolation: cvm
                network: offline
            }
            step "SerializeStep" {
                isolation: kvm
                image: "appliances/app.qcow2"
                memory: "16G"
                cpus: 8
                exec "run_test"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse module");
    let json_str = module.to_json().expect("Serialization failed");
    let deserialized = DarkIRModule::from_json(&json_str).expect("Deserialization failed");
    assert_eq!(module, deserialized);
}

#[test]
fn test_backward_compatibility_manifest_template() {
    let template_path = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../templates/DARKLANG_MANIFEST_TEMPLATE.dark"
    );
    let source = std::fs::read_to_string(template_path)
        .expect("Failed to read templates/DARKLANG_MANIFEST_TEMPLATE.dark");

    let module = parse_source(&source).expect("Failed to parse DARKLANG_MANIFEST_TEMPLATE.dark");
    for wf in &module.workflows {
        for ph in &wf.phases {
            assert!(ph.sandbox.is_none(), "Expected no default sandbox on template phase");
            for st in &ph.steps {
                assert!(st.sandbox.is_none(), "Expected no default sandbox on template step");
            }
        }
    }
}
