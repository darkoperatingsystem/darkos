//! Tests for Speculative Swarms, Typed Channels & Dataflow (Phase 47.2 / Dimensions 2 & 4).

use darklang_core::ast::{DarkIRModule, PreemptionPolicy, StepOp, SwarmStrategy};
use darklang_core::parse_source;

#[test]
fn test_parse_speculative_swarm_block() {
    let source = r#"
    intent "Autonomous Feature Synthesis" {
        epoch: "2026-Q3"
        horizon: meso
        tier: 10
    }

    workflow "AutonomousFeatureSynthesis" {
        gear: 3
        timeout: 3600

        swarm "ParallelCandidateRace" {
            workers: 3
            models: ["gemini-2.5-pro", "claude-3-7-sonnet", "local-deepseek-r1"]
            strategy: first_converged
            preemption: broadcast_cancel
            timeout: 120s
        }

        phase "Synthesis" {
            step "GenerateCandidatePatch" {
                swarm: "ParallelCandidateRace"
                prompt: "Implement lock-free ring buffer for DAWP-1 wire frame"
                verify: "cargo test --test ring_buffer"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse swarm manifest");
    let wf = &module.workflows[0];

    assert_eq!(wf.swarms.len(), 1);
    let sw = &wf.swarms[0];
    assert_eq!(sw.name, "ParallelCandidateRace");
    assert_eq!(sw.workers, 3);
    assert_eq!(
        sw.models,
        vec!["gemini-2.5-pro", "claude-3-7-sonnet", "local-deepseek-r1"]
    );
    assert_eq!(sw.strategy, SwarmStrategy::FirstConverged);
    assert_eq!(sw.preemption, PreemptionPolicy::BroadcastCancel);
    assert_eq!(sw.timeout_seconds, Some(120));

    let phase = &wf.phases[0];
    let step = &phase.steps[0];
    assert_eq!(step.name, "GenerateCandidatePatch");
    assert_eq!(step.swarm.as_deref(), Some("ParallelCandidateRace"));
    assert_eq!(
        step.prompt.as_deref(),
        Some("Implement lock-free ring buffer for DAWP-1 wire frame")
    );
    assert_eq!(step.operations.len(), 1);
    assert_eq!(
        step.operations[0],
        StepOp::Verify("cargo test --test ring_buffer".to_string())
    );
}

#[test]
fn test_parse_step_dataflow_channels_and_artifacts() {
    let source = r#"
    intent "Appliance Pipeline" {
        tier: 5
    }

    workflow "BuildAndAudit" {
        phase "ArtifactFlow" {
            step "CompileAppliance" {
                exec "darkos kvm build --target appliance"
                outputs {
                    disk_image: "artifacts/darkos-appliance.qcow2"
                    sha256: "artifacts/appliance.sha256"
                }
                artifacts: ["artifacts/darkos-appliance.qcow2", "artifacts/appliance.sha256"]
            }

            step "AuditAppliance" {
                depends_on: ["CompileAppliance"]
                inputs {
                    image: step.CompileAppliance.disk_image
                    checksum: step.CompileAppliance.sha256
                }
                verify: "sha256sum -c artifacts/appliance.sha256"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse dataflow channels");
    let wf = &module.workflows[0];
    let p = &wf.phases[0];

    let s1 = &p.steps[0];
    assert_eq!(s1.name, "CompileAppliance");
    assert_eq!(
        s1.outputs.get("disk_image").map(|s| s.as_str()),
        Some("artifacts/darkos-appliance.qcow2")
    );
    assert_eq!(
        s1.outputs.get("sha256").map(|s| s.as_str()),
        Some("artifacts/appliance.sha256")
    );
    assert_eq!(
        s1.artifacts,
        vec![
            "artifacts/darkos-appliance.qcow2",
            "artifacts/appliance.sha256"
        ]
    );

    let s2 = &p.steps[1];
    assert_eq!(s2.name, "AuditAppliance");
    assert_eq!(s2.depends_on, vec!["CompileAppliance"]);
    assert_eq!(
        s2.inputs.get("image").map(|s| s.as_str()),
        Some("step.CompileAppliance.disk_image")
    );
    assert_eq!(
        s2.inputs.get("checksum").map(|s| s.as_str()),
        Some("step.CompileAppliance.sha256")
    );
}

#[test]
fn test_all_swarm_strategies_and_preemption_policies() {
    let source = r#"
    intent "Strategy Matrix" {
        tier: 1
    }

    workflow "DiverseSwarms" {
        swarm "SwarmConsensus" {
            workers: 5
            strategy: consensus
            preemption: drain
        }
        swarm "SwarmBestOfN" {
            workers: 10
            strategy: best_of_n
            preemption: ignore
        }
        swarm "SwarmMajority" {
            workers: 3
            strategy: majority_vote
            preemption: broadcast_cancel
        }
        swarm "SwarmCustom" {
            workers: 2
            strategy: bft_supermajority
            preemption: soft_interrupt
        }
    }
    "#;

    let module = parse_source(source).expect("Failed to parse swarm matrix");
    let swarms = &module.workflows[0].swarms;
    assert_eq!(swarms.len(), 4);

    assert_eq!(swarms[0].strategy, SwarmStrategy::Consensus);
    assert_eq!(swarms[0].preemption, PreemptionPolicy::Drain);

    assert_eq!(swarms[1].strategy, SwarmStrategy::BestOfN);
    assert_eq!(swarms[1].preemption, PreemptionPolicy::Ignore);

    assert_eq!(swarms[2].strategy, SwarmStrategy::MajorityVote);
    assert_eq!(swarms[2].preemption, PreemptionPolicy::BroadcastCancel);

    assert_eq!(
        swarms[3].strategy,
        SwarmStrategy::Custom("bft_supermajority".to_string())
    );
    assert_eq!(
        swarms[3].preemption,
        PreemptionPolicy::Custom("soft_interrupt".to_string())
    );
}

#[test]
fn test_json_roundtrip_swarms_and_dataflow() {
    let source = r#"
    intent "Roundtrip Flow" {
        epoch: "2026-Q3"
    }

    workflow "FlowWf" {
        swarm "SwarmA" {
            workers: 4
            models: ["m1", "m2"]
            strategy: first_converged
            preemption: broadcast_cancel
            timeout: 60
        }
        phase "P1" {
            step "S1" {
                swarm: "SwarmA"
                prompt: "Synthesize test runner"
                inputs { in1: "data/input.raw" }
                outputs { out1: "data/output.bin" }
                artifacts: ["data/output.bin"]
                exec "test-builder --run"
            }
        }
    }
    "#;

    let module = parse_source(source).expect("Parse failed");
    let json = module.to_json().expect("Serialization failed");

    let parsed_back: DarkIRModule = serde_json::from_str(&json).expect("Deserialization failed");
    let wf = &parsed_back.workflows[0];
    assert_eq!(wf.swarms.len(), 1);
    assert_eq!(wf.swarms[0].name, "SwarmA");
    assert_eq!(wf.swarms[0].workers, 4);

    let step = &wf.phases[0].steps[0];
    assert_eq!(step.swarm.as_deref(), Some("SwarmA"));
    assert_eq!(step.prompt.as_deref(), Some("Synthesize test runner"));
    assert_eq!(step.inputs.get("in1").map(|s| s.as_str()), Some("data/input.raw"));
    assert_eq!(step.outputs.get("out1").map(|s| s.as_str()), Some("data/output.bin"));
    assert_eq!(step.artifacts, vec!["data/output.bin"]);
}

#[test]
fn test_backward_compatibility_template() {
    let template_path = concat!(
        env!("CARGO_MANIFEST_DIR"),
        "/../../templates/DARKLANG_MANIFEST_TEMPLATE.dark"
    );
    let content = std::fs::read_to_string(template_path)
        .expect("Failed to read DARKLANG_MANIFEST_TEMPLATE.dark");

    let module = parse_source(&content).expect("Failed to parse standard manifest template");
    let wf = &module.workflows[0];
    assert!(wf.swarms.is_empty());
    for phase in &wf.phases {
        for step in &phase.steps {
            assert!(step.swarm.is_none());
            assert!(step.prompt.is_none());
            assert!(step.inputs.is_empty());
            assert!(step.outputs.is_empty());
            assert!(step.artifacts.is_empty());
        }
    }
}
