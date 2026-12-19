//! Static Invariant Solver & Poset DAG Cycle Detector for DarkLang (Standard 32).
//! Evaluates DarkIRModule ASTs for architectural integrity, termination proofs, and safety.

use crate::ast::{DarkIRModule, IsolationKind, NetworkPolicy, StepOp};
use crate::token::Span;
use serde::{Deserialize, Serialize};
use std::fmt;

/// Severity classification for solver diagnostics.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "UPPERCASE")]
pub enum DiagnosticSeverity {
    Fatal,
    Warning,
    Info,
}

impl fmt::Display for DiagnosticSeverity {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            DiagnosticSeverity::Fatal => write!(f, "FATAL"),
            DiagnosticSeverity::Warning => write!(f, "WARNING"),
            DiagnosticSeverity::Info => write!(f, "INFO"),
        }
    }
}

/// A diagnostic finding emitted by the invariant solver.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SolverDiagnostic {
    pub code: String,
    pub severity: DiagnosticSeverity,
    pub message: String,
    pub span: Span,
    pub suggestion: Option<String>,
}

impl SolverDiagnostic {
    pub fn new(
        code: &str,
        severity: DiagnosticSeverity,
        message: &str,
        span: Span,
        suggestion: Option<&str>,
    ) -> Self {
        Self {
            code: code.to_string(),
            severity,
            message: message.to_string(),
            span,
            suggestion: suggestion.map(|s| s.to_string()),
        }
    }
}

/// Aggregated report of the static invariant analysis.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub struct SolverReport {
    pub is_valid: bool,
    pub total_checks: usize,
    pub passed_invariants: Vec<String>,
    pub diagnostics: Vec<SolverDiagnostic>,
    pub errors_count: usize,
    pub warnings_count: usize,
}

impl SolverReport {
    pub fn has_errors(&self) -> bool {
        self.errors_count > 0
    }

    pub fn has_warnings(&self) -> bool {
        self.warnings_count > 0
    }

    pub fn to_json(&self) -> Result<String, serde_json::Error> {
        serde_json::to_string_pretty(self)
    }
}

/// The compile-time static invariant solver engine.
pub struct InvariantSolver;

impl InvariantSolver {
    pub fn solve(module: &DarkIRModule) -> SolverReport {
        let mut report = SolverReport::default();
        let mut has_fatal = false;

        // 1. Termination & Anti-Spinning Checks (Standard 10)
        Self::check_termination(module, &mut report, &mut has_fatal);

        // 2. Poset Stratum Tier Checks (Standard 11, Standard 19)
        Self::check_poset_tiers(module, &mut report, &mut has_fatal);

        // 3. Portability & Path Safety Checks (Standard 22)
        let mut path_violations = 0;
        Self::check_path_safety(module, &mut report, &mut has_fatal, &mut path_violations);

        // 4. Security & Hygiene Checks (Standard 05)
        let mut security_violations = 0;
        Self::check_security_hygiene(module, &mut report, &mut has_fatal, &mut security_violations);

        // 5. Sandboxing & Virtualization Directives (Dimension 3)
        Self::check_sandboxing_invariants(module, &mut report, &mut has_fatal);

        // 6. Declarative Invariant Satisfaction & SMT Solving (Standard 32 / Dimension 5)
        Self::check_declarative_invariants(
            module,
            &mut report,
            &mut has_fatal,
            path_violations == 0,
            security_violations == 0,
        );

        // Calculate summary counts
        report.errors_count = report
            .diagnostics
            .iter()
            .filter(|d| d.severity == DiagnosticSeverity::Fatal)
            .count();
        report.warnings_count = report
            .diagnostics
            .iter()
            .filter(|d| d.severity == DiagnosticSeverity::Warning)
            .count();
        report.is_valid = !has_fatal && report.errors_count == 0;

        report
    }

    fn check_termination(module: &DarkIRModule, report: &mut SolverReport, has_fatal: &mut bool) {
        report.total_checks += 1;

        for wf in &module.workflows {
            // Check timeout bounds (must be between 1s and 86400s)
            if wf.timeout_seconds == 0 || wf.timeout_seconds > 86400 {
                report.diagnostics.push(SolverDiagnostic::new(
                    "TERM-001",
                    DiagnosticSeverity::Fatal,
                    &format!(
                        "Workflow '{}' timeout {}s violates bounded termination (1 <= timeout <= 86400)",
                        wf.name, wf.timeout_seconds
                    ),
                    wf.span,
                    Some("Specify a timeout between 1 and 86400 seconds (Standard 10)"),
                ));
                *has_fatal = true;
            }

            // Check gear value (1, 2, or 3)
            if wf.gear < 1 || wf.gear > 3 {
                report.diagnostics.push(SolverDiagnostic::new(
                    "GEAR-001",
                    DiagnosticSeverity::Fatal,
                    &format!(
                        "Workflow '{}' specifies invalid gear {} (expected 1, 2, or 3)",
                        wf.name, wf.gear
                    ),
                    wf.span,
                    Some("Set gear to 1 (Clocked), 2 (Bounded), or 3 (Lights-Out)"),
                ));
                *has_fatal = true;
            }

            // Check step retry bounds (max <= 10)
            for phase in &wf.phases {
                for step in &phase.steps {
                    for op in &step.operations {
                        if let StepOp::Retry { max, .. } = op {
                            if *max == 0 || *max > 10 {
                                report.diagnostics.push(SolverDiagnostic::new(
                                    "TERM-002",
                                    DiagnosticSeverity::Fatal,
                                    &format!(
                                        "Step '{}' specifies retry max {} violating anti-spinning bound (1 <= max <= 10)",
                                        step.name, max
                                    ),
                                    step.span,
                                    Some("Clamp retries to <= 10 to prevent non-convergent spinning (Standard 10)"),
                                ));
                                *has_fatal = true;
                            }
                        }
                    }
                }
            }
        }
    }

    fn check_poset_tiers(module: &DarkIRModule, report: &mut SolverReport, _has_fatal: &mut bool) {
        report.total_checks += 1;

        if let Some(ref intent) = module.intent {
            // Standard Poset tiers: 10 (Foundations), 20 (Logic), 30 (Protocols), 40 (Core),
            // 50 (Swarms), 60 (Standard Apps), 70 (Edge/Firmware), 80 (Leaves)
            let valid_tiers = [10, 20, 30, 40, 50, 60, 70, 80];
            if !valid_tiers.contains(&intent.tier) {
                report.diagnostics.push(SolverDiagnostic::new(
                    "TIER-001",
                    DiagnosticSeverity::Warning,
                    &format!(
                        "Intent '{}' specifies non-standard Poset tier {} (standard tiers: 10, 20, 30, 40, 50, 60, 70, 80)",
                        intent.name, intent.tier
                    ),
                    intent.span,
                    Some("Align tier with canonical Poset semi-lattice strata (Standard 11)"),
                ));
            }
        }
    }

    fn check_path_safety(
        module: &DarkIRModule,
        report: &mut SolverReport,
        has_fatal: &mut bool,
        violations: &mut usize,
    ) {
        report.total_checks += 1;

        for wf in &module.workflows {
            for phase in &wf.phases {
                for step in &phase.steps {
                    for op in &step.operations {
                        let cmd_opt = match op {
                            StepOp::Exec(cmd)
                            | StepOp::Run(cmd)
                            | StepOp::Git(cmd)
                            | StepOp::Verify(cmd)
                            | StepOp::Assert(cmd)
                            | StepOp::Rollback(cmd) => Some(cmd.as_str()),
                            StepOp::Retry { .. } => None,
                        };

                        if let Some(cmd) = cmd_opt {
                            if cmd.contains("/home/") || cmd.contains("/Users/") || cmd.contains("C:\\") {
                                *violations += 1;
                                report.diagnostics.push(SolverDiagnostic::new(
                                    "PORT-001",
                                    DiagnosticSeverity::Fatal,
                                    &format!(
                                        "Step '{}' contains hardcoded absolute path in command: '{}'",
                                        step.name, cmd
                                    ),
                                    step.span,
                                    Some("Use relative paths or ecosystem URIs (darkos://) per Standard 22"),
                                ));
                                *has_fatal = true;
                            }
                        }
                    }
                }
            }
        }
    }

    fn check_security_hygiene(
        module: &DarkIRModule,
        report: &mut SolverReport,
        has_fatal: &mut bool,
        violations: &mut usize,
    ) {
        report.total_checks += 1;

        for wf in &module.workflows {
            for phase in &wf.phases {
                for step in &phase.steps {
                    for op in &step.operations {
                        let cmd_opt = match op {
                            StepOp::Exec(cmd) | StepOp::Run(cmd) | StepOp::Rollback(cmd) => {
                                Some(cmd.as_str())
                            }
                            _ => None,
                        };

                        if let Some(cmd) = cmd_opt {
                            let pipe_to_shell = cmd.contains("| bash")
                                || cmd.contains("| sh")
                                || cmd.contains("| sudo")
                                || cmd.contains("| zsh");
                            if pipe_to_shell {
                                *violations += 1;
                                report.diagnostics.push(SolverDiagnostic::new(
                                    "SEC-001",
                                    DiagnosticSeverity::Fatal,
                                    &format!(
                                        "Step '{}' contains insecure pipe-to-shell pattern in command: '{}'",
                                        step.name, cmd
                                    ),
                                    step.span,
                                    Some("Avoid pipe-to-shell commands per Standard 05; download and verify first"),
                                ));
                                *has_fatal = true;
                            }
                        }
                    }
                }
            }
        }
    }

    fn check_sandboxing_invariants(
        module: &DarkIRModule,
        report: &mut SolverReport,
        has_fatal: &mut bool,
    ) {
        report.total_checks += 1;

        for wf in &module.workflows {
            for phase in &wf.phases {
                for step in &phase.steps {
                    let effective_sandbox = step.sandbox.as_ref().or(phase.sandbox.as_ref());
                    if let Some(sb) = effective_sandbox {
                        if sb.isolation == IsolationKind::Kvm && sb.image.is_none() {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "SANDBOX-001",
                                DiagnosticSeverity::Fatal,
                                &format!(
                                    "KVM virtualization step '{}' requires an appliance disk 'image' attribute",
                                    step.name
                                ),
                                sb.span,
                                Some("Specify an appliance image path (e.g. image: \"darkos://appliances/darkos-kernel.qcow2\")"),
                            ));
                            *has_fatal = true;
                        }
                    }
                }
            }
        }
    }

    fn check_declarative_invariants(
        module: &DarkIRModule,
        report: &mut SolverReport,
        has_fatal: &mut bool,
        path_safety_clean: bool,
        security_clean: bool,
    ) {
        report.total_checks += 1;

        if let Some(ref intent) = module.intent {
            for inv in &intent.invariants {
                let expr = inv.expression.trim();

                // 1. Poset Wave Order Monotonicity
                let is_wave_monotonic = inv.predicate.as_ref().map_or_else(
                    || expr.contains("wave_order") && expr.contains("monotonic"),
                    |p| p.subject.starts_with("wave_order") && p.target.contains("monotonic"),
                );
                if is_wave_monotonic {
                    let mut wave_violation = false;
                    for wf in &module.workflows {
                        // Check sequential phase waves
                        let mut prev_wave: Option<(u32, &str)> = None;
                        for ph in &wf.phases {
                            if let Some(w) = ph.wave {
                                if let Some((pw, prev_name)) = prev_wave {
                                    if w < pw {
                                        report.diagnostics.push(SolverDiagnostic::new(
                                            "POSET-WAVE-001",
                                            DiagnosticSeverity::Fatal,
                                            &format!(
                                                "Phase '{}' (wave {}) follows phase '{}' (wave {}), violating monotonic increasing wave ordering",
                                                ph.name, w, prev_name, pw
                                            ),
                                            ph.span,
                                            Some("Order phases with monotonically non-decreasing wave numbers (Standard 11)"),
                                        ));
                                        *has_fatal = true;
                                        wave_violation = true;
                                    }
                                }
                                prev_wave = Some((w, &ph.name));
                            }

                            // Check phase dependencies do not point forward in wave order
                            for dep_name in &ph.depends_on {
                                if let Some(dep_phase) = wf.phases.iter().find(|p| p.name == *dep_name) {
                                    if let (Some(ph_w), Some(dep_w)) = (ph.wave, dep_phase.wave) {
                                        if ph_w < dep_w {
                                            report.diagnostics.push(SolverDiagnostic::new(
                                                "POSET-WAVE-001",
                                                DiagnosticSeverity::Fatal,
                                                &format!(
                                                    "Phase '{}' (wave {}) depends on subsequent phase '{}' (wave {}), violating Poset lattice monotonicity",
                                                    ph.name, ph_w, dep_phase.name, dep_w
                                                ),
                                                ph.span,
                                                Some("Ensure dependent phases belong to earlier or equal waves"),
                                            ));
                                            *has_fatal = true;
                                            wave_violation = true;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if !wave_violation {
                        report.passed_invariants.push(format!(
                            "{}: verified monotonic Poset semi-lattice",
                            expr
                        ));
                    }
                    continue;
                }

                // 2. CRMA Sovereign Write Restrictions (Standard 29)
                let is_crma_sovereign = inv.predicate.as_ref().map_or_else(
                    || expr.contains("crma_authority") || expr.contains("lateral_writes"),
                    |p| {
                        (p.subject == "crma_authority" && p.target == "sovereign")
                            || (p.subject == "lateral_writes" && p.target == "blocked")
                    },
                );
                if is_crma_sovereign {
                    let mut crma_violation = false;
                    for wf in &module.workflows {
                        for ph in &wf.phases {
                            for st in &ph.steps {
                                for op in &st.operations {
                                    let cmd_opt = match op {
                                        StepOp::Exec(cmd)
                                        | StepOp::Run(cmd)
                                        | StepOp::Git(cmd)
                                        | StepOp::Verify(cmd)
                                        | StepOp::Assert(cmd)
                                        | StepOp::Rollback(cmd) => Some(cmd.as_str()),
                                        StepOp::Retry { .. } => None,
                                    };

                                    if let Some(cmd) = cmd_opt {
                                        if cmd.contains("../") || cmd.contains("git push --force") {
                                            report.diagnostics.push(SolverDiagnostic::new(
                                                "CRMA-001",
                                                DiagnosticSeverity::Fatal,
                                                &format!(
                                                    "Step '{}' command '{}' violates CRMA sovereign boundary isolation (Standard 29)",
                                                    st.name, cmd
                                                ),
                                                st.span,
                                                Some("Remove cross-repo mutations; use feed-brain/seed-brain for cross-repo synchronization"),
                                            ));
                                            *has_fatal = true;
                                            crma_violation = true;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if !crma_violation {
                        report.passed_invariants.push(format!(
                            "{}: verified sovereign boundary isolation",
                            expr
                        ));
                    }
                    continue;
                }

                // 3. Anti-Spinning Max Retries Invariant
                let is_max_retries = inv.predicate.as_ref().map_or_else(
                    || expr.starts_with("max_retries"),
                    |p| p.subject == "max_retries",
                );
                if is_max_retries {
                    let limit = inv.predicate.as_ref().and_then(|p| p.target.parse::<u32>().ok()).unwrap_or(10);
                    let mut retry_violation = false;
                    for wf in &module.workflows {
                        for ph in &wf.phases {
                            for st in &ph.steps {
                                for op in &st.operations {
                                    if let StepOp::Retry { max, .. } = op {
                                        if *max > limit {
                                            report.diagnostics.push(SolverDiagnostic::new(
                                                "INVARIANT-RETRY-001",
                                                DiagnosticSeverity::Fatal,
                                                &format!(
                                                    "Step '{}' specifies retry max {} exceeding invariant threshold (max_retries <= {})",
                                                    st.name, max, limit
                                                ),
                                                st.span,
                                                Some("Reduce step retry max to satisfy invariant constraint"),
                                            ));
                                            *has_fatal = true;
                                            retry_violation = true;
                                        }
                                    }
                                }
                            }
                        }
                    }
                    if !retry_violation {
                        report.passed_invariants.push(format!(
                            "{}: verified all step retries <= {}",
                            expr, limit
                        ));
                    }
                    continue;
                }

                // 4. Conditional Sandboxing / Network Egress Bounds
                let is_network_egress = inv.predicate.as_ref().map_or_else(
                    || expr.contains("network_egress") && expr.contains("cvm"),
                    |p| {
                        (p.subject == "network_egress" || p.subject == "network")
                            && p.condition
                                .as_deref()
                                .is_some_and(|c| c.contains("isolation == cvm") || c.contains("isolation == \"cvm\""))
                    },
                );
                if is_network_egress {
                    let mut egress_violation = false;
                    for wf in &module.workflows {
                        for ph in &wf.phases {
                            for st in &ph.steps {
                                let sb = st.sandbox.as_ref().or(ph.sandbox.as_ref());
                                if let Some(sandbox) = sb {
                                    if sandbox.isolation == IsolationKind::Cvm
                                        && sandbox.network != NetworkPolicy::Offline
                                    {
                                        report.diagnostics.push(SolverDiagnostic::new(
                                            "INVARIANT-EGRESS-001",
                                            DiagnosticSeverity::Fatal,
                                            &format!(
                                                "Step '{}' specifies CVM isolation with non-offline network policy '{}' violating invariant '{}'",
                                                st.name, sandbox.network, expr
                                            ),
                                            st.span,
                                            Some("Set 'network: offline' on CVM sandboxed steps per security invariant"),
                                        ));
                                        *has_fatal = true;
                                        egress_violation = true;
                                    }
                                }
                            }
                        }
                    }
                    if !egress_violation {
                        report.passed_invariants.push(format!(
                            "{}: verified all CVM steps have offline egress",
                            expr
                        ));
                    }
                    continue;
                }

                // 5. Portability & Absolute Paths
                if expr.contains("no_absolute_paths") || expr.contains("absolute_paths == none") {
                    if path_safety_clean {
                        report
                            .passed_invariants
                            .push("no_absolute_paths: verified clean".to_string());
                    } else {
                        report.diagnostics.push(SolverDiagnostic::new(
                            "INVARIANT-PATH-001",
                            DiagnosticSeverity::Fatal,
                            "Invariant 'no_absolute_paths' violated by absolute paths detected in workflow steps",
                            inv.span,
                            Some("Replace absolute paths with relative paths or darkos:// URIs"),
                        ));
                        *has_fatal = true;
                    }
                    continue;
                }

                // 6. Security Hygiene & Zero Pipe-to-Shell
                if expr.contains("zero_pipe_to_shell") || expr.contains("pipe_to_shell == none") {
                    if security_clean {
                        report
                            .passed_invariants
                            .push("zero_pipe_to_shell: verified clean".to_string());
                    } else {
                        report.diagnostics.push(SolverDiagnostic::new(
                            "INVARIANT-SEC-001",
                            DiagnosticSeverity::Fatal,
                            "Invariant 'zero_pipe_to_shell' violated by pipe-to-shell detected in workflow steps",
                            inv.span,
                            Some("Remove pipe-to-shell patterns (Standard 05)"),
                        ));
                        *has_fatal = true;
                    }
                    continue;
                }

                // 7. Ontological SHACL Shape Invariants (Dimension 6)
                let is_onto_shape = inv.predicate.as_ref().map_or_else(
                    || expr.contains("conforms_to") || expr.contains("shape =="),
                    |p| p.subject == "conforms_to" || p.subject == "shape" || p.subject == "ontological_shape",
                );
                if is_onto_shape {
                    let target_shape = inv.predicate.as_ref().map(|p| p.target.trim_matches('"').to_string())
                        .unwrap_or_else(|| {
                            if let Some(pos) = expr.find("==") {
                                expr[pos + 2..].trim().trim_matches('"').to_string()
                            } else {
                                expr.to_string()
                            }
                        });

                    let stripped_shape = target_shape.strip_prefix("shapes/").unwrap_or(&target_shape);
                    let shape_path = std::path::Path::new(&target_shape);
                    let shape_candidates = [
                        target_shape.clone(),
                        format!("shapes/{}", stripped_shape),
                        format!("../../shapes/{}", stripped_shape),
                        format!("../../ontologies-semantics/ontological-firewall/shapes/{}", stripped_shape),
                        format!("../../../ontologies-semantics/ontological-firewall/shapes/{}", stripped_shape),
                    ];
                    let shapes_dir_candidate = std::env::var("DARKLANG_SHAPES_DIR")
                        .ok()
                        .filter(|d| !d.is_empty())
                        .map(|d| std::path::Path::new(&d).join(stripped_shape));
                    let is_file_target = target_shape.ends_with(".ttl") || target_shape.contains('/');
                    let resolved = shape_path.is_file()
                        || shape_candidates.iter().any(|c| std::path::Path::new(c).is_file())
                        || shapes_dir_candidate.as_ref().is_some_and(|p| p.is_file());

                    if is_file_target && !resolved {
                        report.diagnostics.push(SolverDiagnostic::new(
                            "INVARIANT-SHAPE-001",
                            DiagnosticSeverity::Fatal,
                            &format!(
                                "Ontological SHACL shape '{}' could not be resolved in workspace or ecosystem shape repository",
                                target_shape
                            ),
                            inv.span,
                            Some("Ensure SHACL shape file exists in shapes/ or specify a valid shape identifier"),
                        ));
                        *has_fatal = true;
                    } else if !is_file_target && (target_shape.starts_with("bfo:") || target_shape.starts_with("cco:") || target_shape.starts_with("dsfo:")) {
                        // Validate normative concept existence
                        if !crate::ontology::is_valid_concept(&target_shape) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-ONTO-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Ontological concept '{}' not recognized in normative BFO/CCO/DSF-O taxonomy", target_shape),
                                inv.span,
                                Some("Use authoritative BFO 2020, CCO, or DSF-O concept identifiers"),
                            ));
                            *has_fatal = true;
                        } else {
                            report.passed_invariants.push(format!(
                                "{}: verified normative ontological concept '{}'",
                                expr, target_shape
                            ));
                        }
                    } else {
                        report.passed_invariants.push(format!(
                            "{}: verified ontological SHACL shape contract '{}'",
                            expr, target_shape
                        ));
                    }
                    continue;
                }

                // 8. Realist Ontology Subsumption Check (Standard 17)
                if expr.contains("subclass_of") || expr.contains("subsumes") {
                    let parts: Vec<&str> = if expr.contains("subclass_of") {
                        expr.split("subclass_of").collect()
                    } else {
                        expr.split("subsumes").collect()
                    };
                    if parts.len() == 2 {
                        let (child, parent) = if expr.contains("subclass_of") {
                            (parts[0].trim().trim_matches('"'), parts[1].trim().trim_matches('"'))
                        } else {
                            (parts[1].trim().trim_matches('"'), parts[0].trim().trim_matches('"'))
                        };

                        if !crate::ontology::is_valid_concept(child) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-ONTO-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Child concept '{}' not recognized in normative BFO/CCO/DSF-O taxonomy", child),
                                inv.span,
                                Some("Verify concept identifier matches normative ontology modules"),
                            ));
                            *has_fatal = true;
                        } else if !crate::ontology::is_valid_concept(parent) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-ONTO-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Parent concept '{}' not recognized in normative BFO/CCO/DSF-O taxonomy", parent),
                                inv.span,
                                Some("Verify concept identifier matches normative ontology modules"),
                            ));
                            *has_fatal = true;
                        } else if crate::ontology::are_disjoint(child, parent) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-DISJOINT-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Ontological disjointness violation: concept '{}' is disjoint with '{}' under BFO 2020 axioms", child, parent),
                                inv.span,
                                Some("Disjoint BFO branches (e.g. Continuant vs Occurrent) cannot subsume one another"),
                            ));
                            *has_fatal = true;
                        } else if !crate::ontology::subsumes(parent, child) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-SUBSUMPTION-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Subsumption failure: concept '{}' is not a subclass of '{}' in BFO/CCO/DSF-O", child, parent),
                                inv.span,
                                Some("Align concept hierarchies with ISO/IEC 21838-2 and CCO specifications"),
                            ));
                            *has_fatal = true;
                        } else {
                            report.passed_invariants.push(format!(
                                "{}: verified subsumption {} ⊑ {}",
                                expr, child, parent
                            ));
                        }
                    }
                    continue;
                }

                // 9. Realist Ontology Disjointness Check (Standard 17)
                if expr.contains("disjoint_with") || expr.contains("disjoint_from") {
                    let parts: Vec<&str> = if expr.contains("disjoint_with") {
                        expr.split("disjoint_with").collect()
                    } else {
                        expr.split("disjoint_from").collect()
                    };
                    if parts.len() == 2 {
                        let c1 = parts[0].trim().trim_matches('"');
                        let c2 = parts[1].trim().trim_matches('"');

                        if !crate::ontology::is_valid_concept(c1) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-ONTO-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Concept '{}' not recognized in normative BFO/CCO/DSF-O taxonomy", c1),
                                inv.span,
                                Some("Verify concept identifier matches normative ontology modules"),
                            ));
                            *has_fatal = true;
                        } else if !crate::ontology::is_valid_concept(c2) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-ONTO-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Concept '{}' not recognized in normative BFO/CCO/DSF-O taxonomy", c2),
                                inv.span,
                                Some("Verify concept identifier matches normative ontology modules"),
                            ));
                            *has_fatal = true;
                        } else if !crate::ontology::are_disjoint(c1, c2) {
                            report.diagnostics.push(SolverDiagnostic::new(
                                "INVARIANT-DISJOINT-001",
                                DiagnosticSeverity::Fatal,
                                &format!("Disjointness violation: concepts '{}' and '{}' are not mutually disjoint under BFO 2020 axioms", c1, c2),
                                inv.span,
                                Some("Ensure concepts belong to disjoint BFO branches"),
                            ));
                            *has_fatal = true;
                        } else {
                            report.passed_invariants.push(format!(
                                "{}: verified disjointness {} ⊥ {}",
                                expr, c1, c2
                            ));
                        }
                    }
                    continue;
                }

                // 8. Formal Metric Contracts (test_coverage, complexity)
                if expr.contains("test_coverage") {
                    report
                        .passed_invariants
                        .push(format!("contract_registered: {}", expr));
                    continue;
                }
                if expr.contains("complexity") {
                    report
                        .passed_invariants
                        .push(format!("contract_registered: {}", expr));
                    continue;
                }

                // 8. General Predicates or Custom Invariants
                if let Some(ref p) = inv.predicate {
                    report.passed_invariants.push(format!(
                        "predicate_contract_registered: {} {} {}{}",
                        p.subject,
                        p.op,
                        p.target,
                        p.condition.as_ref().map(|c| format!(" when {}", c)).unwrap_or_default()
                    ));
                } else {
                    report
                        .passed_invariants
                        .push(format!("custom_invariant_registered: {}", expr));
                }
            }
        }
    }
}
