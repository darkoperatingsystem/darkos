# DarkLang Manifest Examples: Practical Patterns & Workflows 💡📜

**Version:** 2.1.0  
**Standard Authority:** [Standard 32: DarkOS Domain-Specific Language (DarkLang)](../standards/32_DARKOS_DOMAIN_LANGUAGE_AND_EXECUTION_IR.md)  
**Associated Documents:**
- [DarkLang Language Specification](./DARKLANG_SPECIFICATION.md)
- [Why and What Do We Use This Language For?](./DARKLANG_PURPOSE_AND_RATIONALE.md)
- [When and in What Circumstances Do We Use This DSL?](./DARKLANG_WHEN_TO_USE.md)

---

## 1. Pattern 1: Minimal Autonomous Feature Construction

A foundational DarkLang manifest defining a single feature development cycle with declarative boundaries, automated git hygiene, build, and test verification.

```darklang
// manifest_feature.dark
intent "AutonomousFeatureConstruction" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 60
    author: "Dark Software Factory Swarm"

    invariants {
        assert no_absolute_paths
        assert zero_destructive_mv
        assert test_coverage >= 0.90
        assert lateral_writes == blocked
    }

    target {
        repo: "darkos://autonomous-ai/factory_instructions"
        branch: "feature/poset-scheduler"
    }
}

workflow "BuildAndVerify" {
    gear: 2 // Bounded Autonomous
    timeout: 1800

    phase "Preparation" {
        horizon: micro
        step "CheckCleanTree" {
            horizon: nano
            git status --porcelain
            verify "git.status == clean"
        }
    }

    phase "Implementation" {
        horizon: micro
        step "CompileCode" {
            horizon: nano
            exec "uv pip install -e ."
            verify "install.exit_code == 0"
        }
    }

    phase "Verification" {
        horizon: micro
        step "ExecuteTests" {
            horizon: nano
            run "uv run pytest test/ -q"
            assert "tests.failed == 0"
        }
        step "AuditCompliance" {
            horizon: nano
            run "./scripts/verify_factory_compliance.sh ."
            assert "compliance.grade == A"
        }
    }
}
```

---

## 2. Pattern 2: Multi-Stage Release Cadence & 4-Tier Verification

Demonstrates strict pre-commit synchronizations required by [Standard 44](../standards/44_PRE_COMMIT_CHANGELOG_AND_DOCS_SYNCHRONIZATION.md) and [Standard 45](../standards/45_CONTINUOUS_CAPABILITY_MANIFEST_AND_MACHINE_PROCESSABLE_REGISTRY.md).

```darklang
// manifest_release.dark
intent "ProductionReleaseCadence" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 10
    author: "Release Engineer Agent"

    invariants {
        assert changelog_in_sync == true
        assert capability_manifest_valid == true
        assert zero_compiler_warnings == true
        assert test_pass_rate == 1.00
    }

    target {
        repo: "darkos://system/core-engine"
        branch: "main"
    }
}

workflow "ReleaseVerificationPipeline" {
    gear: 3 // Lights-Out Autonomous
    timeout: 3600

    phase "PreFlightAudit" {
        horizon: micro
        step "VerifyChangelog" {
            horizon: nano
            run "darkos changelog verify"
            verify "changelog.status == synchronized"
        }
        step "VerifyCapabilities" {
            horizon: nano
            run "darkos capabilities --verify"
            verify "capabilities.schema == valid"
        }
    }

    phase "DeepVerification" {
        horizon: micro
        step "RunUnitTests" {
            horizon: nano
            run "uv run pytest test/unit/ -v"
            assert "unit_tests.exit_code == 0"
        }
        step "RunIntegrationTests" {
            horizon: nano
            run "uv run pytest test/integration/ -v"
            assert "integration_tests.exit_code == 0"
        }
        step "RunSecurityAudit" {
            horizon: nano
            run "darkos audit --security"
            assert "vulnerabilities.high == 0"
        }
    }

    phase "ReleaseCommit" {
        horizon: micro
        step "TagVersion" {
            horizon: nano
            git tag -a "v1.45.0" -m "Release v1.45.0"
            verify "git.tag == created"
        }
    }
}
```

---

## 3. Pattern 3: Multi-Agent Swarm Federation & Wire DSL (Standard 47)

Illustrates how autonomous agents collaborate across containers using topology-adaptive transports (Standard 47).

```darklang
// manifest_swarm_mesh.dark
intent "MultiAgentCodeReviewAndHardening" {
    epoch: "2026-Q3"
    horizon: meso
    tier: 50
    author: "Swarm Coordinator"

    invariants {
        assert peer_review_count >= 2
        assert security_officer_signoff == true
        assert blast_radius <= 5_FILES
    }

    target {
        repo: "darkos://mesh/peer-node"
        branch: "review/candidate-branch"
    }
}

workflow "SwarmReviewWorkflow" {
    gear: 2 // Bounded Autonomous
    timeout: 2400

    phase "DispatchReviewSwarms" {
        horizon: micro
        concurrency: 2

        step "DispatchCodeReviewer" {
            horizon: nano
            run "darkos swarm dispatch --role code-reviewer --context .planning/STATE.md"
            verify "agent.code_reviewer.state == completed"
        }

        step "DispatchSecurityAuditor" {
            horizon: nano
            run "darkos swarm dispatch --role security-auditor --context .planning/STATE.md"
            verify "agent.security_auditor.verdict == SECURED"
        }
    }

    phase "ArbiterSynthesis" {
        horizon: micro
        step "SynthesizePeerReviews" {
            horizon: nano
            run "darkos mesh arbitrate --quorum 2"
            assert "swarm.consensus == APPROVED"
        }
    }
}
```

---

## 4. Pattern 4: Cross-Repository Topology & Drift Reconciliation

Demonstrates managing the 9-domain ecosystem coordinates and verifying repository drift across sovereign boundaries ([Standard 31](../standards/31_CROSS_REPOSITORY_BOUNDARY_ISOLATION_AND_TIERED_MUTATION_AUTHORITY.md)).

```darklang
// manifest_drift_audit.dark
intent "FleetWideDriftReconciliation" {
    epoch: "2026-Q3"
    horizon: macro
    tier: 20
    author: "Fleet Lead"

    invariants {
        assert uncommitted_mutations == 0
        assert untracked_env_secrets == 0
        assert orphaned_nodes == 0
    }

    target {
        repo: "darkos://fleet/all-domains"
    }
}

workflow "FleetAuditPipeline" {
    gear: 1 // Clocked Approval Required for Fleet Mutations
    timeout: 7200

    phase "ScanDrift" {
        horizon: micro
        step "AuditAllDomains" {
            horizon: nano
            run "darkos workspace drift --strict --json"
            assert "drift.clean == true"
        }
    }

    phase "ReconcileLattice" {
        horizon: micro
        step "SyncOntology" {
            horizon: nano
            run "darkos ontology refresh"
            verify "ontology.status == harmonized"
        }
    }
}
```

---

## 5. Working with the CLI: Validation, Inspection, and Compilation

### 5.1 Validating a Manifest
```bash
$ darkos lang validate manifest_feature.dark
✅ [VALID] DarkLang manifest manifest_feature.dark is syntactically valid.
   Intent: AutonomousFeatureConstruction
   Horizon: MESO
   Invariants: 4 defined
   Workflows: 1 defined
```

### 5.2 Inspecting the Compiled AST (DarkIR)
```bash
$ darkos lang inspect manifest_feature.dark
{
  "version": "1.0.0",
  "intent": {
    "name": "AutonomousFeatureConstruction",
    "epoch": "2026-Q3",
    "horizon": "meso",
    "tier": 60,
    "author": "Dark Software Factory Swarm",
    "invariants": [
      {
        "expression": "no_absolute_paths",
        "id": null,
        "severity": "FATAL"
      },
      ...
    ],
    "target": {
      "repo": "darkos://autonomous-ai/factory_instructions",
      "branch": "feature/poset-scheduler"
    },
    "state": "PENDING"
  },
  "workflows": [ ... ]
}
```

### 5.3 Compiling Directly to an Executable POSIX Shell Script
```bash
$ darkos lang compile manifest_feature.dark --target bash
#!/usr/bin/env bash
# ==============================================================================
# Synthesized Execution Script: BuildAndVerify
# Generated automatically by DarkOS DarkIR Compiler
# Target: AutonomousFeatureConstruction (Gear 2, Timeout: 1800s)
# ==============================================================================
set -euo pipefail

echo "⚡ [DarkOS] Executing Workflow: BuildAndVerify (Gear 2)"
echo "   Target Intent: AutonomousFeatureConstruction"

# Invariant Guards
# assert: no_absolute_paths
# assert: zero_destructive_mv
# assert: test_coverage >= 0.90
# assert: lateral_writes == blocked

# --- Phase: Preparation (Horizon: micro) ---
echo "▶ Running Phase: Preparation..."
git status --porcelain

# --- Phase: Implementation (Horizon: micro) ---
echo "▶ Running Phase: Implementation..."
uv pip install -e .

# --- Phase: Verification (Horizon: micro) ---
echo "▶ Running Phase: Verification..."
uv run pytest test/ -q
./scripts/verify_factory_compliance.sh .

echo "✅ [DarkOS] All phases converged successfully for: BuildAndVerify"
```

### 5.4 Real-Time Temporal Horizon Tracking
```bash
$ darkos lang status manifest_feature.dark
╔══════════════════════════════════════════════════════════════════════════════════╗
║             ⚡ DARKLANG MULTI-SCALE TEMPORAL HORIZON STATUS ⚡                   ║
╚══════════════════════════════════════════════════════════════════════════════════╝
[MACRO/MESO] Intent: AutonomousFeatureConstruction Status: PENDING
             Epoch: 2026-Q3         Tier: 60
             🛡️ Invariant: no_absolute_paths
             🛡️ Invariant: zero_destructive_mv
             🛡️ Invariant: test_coverage >= 0.90
             🛡️ Invariant: lateral_writes == blocked

[MESO] Workflow: BuildAndVerify (Gear 2) Status: PENDING
  ● [MICRO] Phase: Preparation              Status: PENDING
     ▪ [NANO] Step: CheckCleanTree          Op: GIT    Status: PENDING
  ● [MICRO] Phase: Implementation           Status: PENDING
     ▪ [NANO] Step: CompileCode             Op: EXEC   Status: PENDING
  ● [MICRO] Phase: Verification             Status: PENDING
     ▪ [NANO] Step: ExecuteTests            Op: RUN    Status: PENDING
     ▪ [NANO] Step: AuditCompliance         Op: RUN    Status: PENDING
```
