//! DarkLang Standalone Native CLI Compiler & Invariant Checker (Standard 32).

use darklang_core::lexer::Lexer;
use darklang_core::parser::Parser;
use darklang_core::solver::InvariantSolver;
use darklang_core::DiagnosticFormatter;
use std::env;
use std::fs;
use std::process;

const VERSION: &str = env!("CARGO_PKG_VERSION");

fn print_usage() {
    println!("DarkLang Native Compiler & Static Invariant Solver (v{})", VERSION);
    println!("Standard 32: DarkOS Domain Language & Execution IR\n");
    println!("USAGE:");
    println!("  darklang <COMMAND> [OPTIONS]\n");
    println!("COMMANDS:");
    println!("  check   <file.dark> [--json]          Statically verify invariants and termination proofs");
    println!("  inspect <file.dark> [--json]          Parse and inspect structural AST strata");
    println!("  compile <file.dark> [-o <out.json>]   Compile DarkLang source into DarkIR JSON AST");
    println!("  version                               Display compiler version and target substrate");
    println!("  help                                  Display this help message\n");
    println!("EXAMPLES:");
    println!("  darklang check templates/DARKLANG_MANIFEST_TEMPLATE.dark");
    println!("  darklang inspect workflow.dark --json");
    println!("  darklang compile manifest.dark -o ir.json");
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() < 2 {
        print_usage();
        process::exit(1);
    }

    match args[1].as_str() {
        "version" | "-v" | "--version" => {
            println!("darklang v{} (substrate: rustc bare-metal, target: darkos-ir-v1)", VERSION);
            process::exit(0);
        }
        "help" | "-h" | "--help" => {
            print_usage();
            process::exit(0);
        }
        "check" => {
            handle_check(&args[2..]);
        }
        "inspect" => {
            handle_inspect(&args[2..]);
        }
        "compile" => {
            handle_compile(&args[2..]);
        }
        path_or_flag if !path_or_flag.starts_with('-') => {
            // Default shorthand: 'darklang <file.dark>' behaves like inspect
            handle_inspect(&args[1..]);
        }
        other => {
            eprintln!("Unknown command: '{}'\n", other);
            print_usage();
            process::exit(1);
        }
    }
}

fn read_file_or_exit(path: &str) -> String {
    match fs::read_to_string(path) {
        Ok(s) => s,
        Err(err) => {
            eprintln!("❌ Error reading file '{}': {}", path, err);
            process::exit(1);
        }
    }
}

fn handle_check(args: &[String]) {
    if args.is_empty() {
        eprintln!("Error: 'check' requires a <file.dark> path.\n");
        print_usage();
        process::exit(1);
    }

    let file_path = &args[0];
    let emit_json = args.iter().any(|a| a == "--json");
    let source = read_file_or_exit(file_path);

    let tokens = match Lexer::tokenize(&source) {
        Ok(t) => t,
        Err(lex_err) => {
            if emit_json {
                eprintln!(r#"{{"is_valid":false,"errors_count":1,"error":"{}"}}"#, lex_err);
            } else {
                eprintln!("❌ Lexer Error: {}", lex_err);
            }
            process::exit(1);
        }
    };

    let module = match Parser::parse(&tokens) {
        Ok(m) => m,
        Err(parse_err) => {
            if emit_json {
                eprintln!(r#"{{"is_valid":false,"errors_count":1,"error":"{}"}}"#, parse_err);
            } else {
                let formatted = DiagnosticFormatter::format_parse_error(&source, file_path, &parse_err);
                eprintln!("{}", formatted);
            }
            process::exit(1);
        }
    };

    let report = InvariantSolver::solve(&module);

    if emit_json {
        match report.to_json() {
            Ok(json_str) => println!("{}", json_str),
            Err(err) => eprintln!("Serialization error: {}", err),
        }
    } else {
        if report.is_valid {
            println!("✅ [DarkLang] Manifest is VALID: {}", file_path);
        } else {
            println!("❌ [DarkLang] Manifest FAILED static verification: {}", file_path);
        }
        println!("  • Checks Evaluated : {}", report.total_checks);
        println!("  • Invariants Passed: {}", report.passed_invariants.len());
        for inv in &report.passed_invariants {
            println!("    - [PASS] {}", inv);
        }

        if !report.diagnostics.is_empty() {
            println!("\n  • Diagnostics ({} errors, {} warnings):\n", report.errors_count, report.warnings_count);
            for diag in &report.diagnostics {
                let rendered = DiagnosticFormatter::format_solver_diagnostic(&source, file_path, diag);
                print!("{}", rendered);
            }
        }
    }

    if report.has_errors() {
        process::exit(1);
    }
}

fn handle_inspect(args: &[String]) {
    if args.is_empty() {
        eprintln!("Error: 'inspect' requires a <file.dark> path.\n");
        print_usage();
        process::exit(1);
    }

    let file_path = &args[0];
    let emit_json = args.iter().any(|a| a == "--json");
    let source = read_file_or_exit(file_path);

    let tokens = match Lexer::tokenize(&source) {
        Ok(t) => t,
        Err(lex_err) => {
            eprintln!("❌ Lexer Error: {}", lex_err);
            process::exit(1);
        }
    };

    let module = match Parser::parse(&tokens) {
        Ok(m) => m,
        Err(parse_err) => {
            let formatted = DiagnosticFormatter::format_parse_error(&source, file_path, &parse_err);
            eprintln!("{}", formatted);
            process::exit(1);
        }
    };

    if emit_json {
        match module.to_json() {
            Ok(json_str) => println!("{}", json_str),
            Err(err) => eprintln!("Serialization error: {}", err),
        }
    } else {
        println!("✅ DarkLang Manifest Inspection: {}", file_path);
        if let Some(ref intent) = module.intent {
            println!("  • Strata 01: Intent");
            println!("    - Name    : \"{}\"", intent.name);
            println!("    - Epoch   : {}", intent.epoch);
            println!("    - Horizon : {}", intent.horizon);
            println!("    - Poset   : Tier {}", intent.tier);
            if !intent.invariants.is_empty() {
                println!("  • Strata 02: Invariants ({} registered)", intent.invariants.len());
                for inv in &intent.invariants {
                    if let Some(ref p) = inv.predicate {
                        let when_str = p.condition.as_ref().map(|c| format!(" when {}", c)).unwrap_or_default();
                        println!("    - assert {} [SMT: {} {} {}{}]", inv.expression, p.subject, p.op, p.target, when_str);
                    } else {
                        println!("    - assert {}", inv.expression);
                    }
                }
            }
            if let Some(ref target) = intent.target {
                println!("  • Strata 03: Target Coordinate");
                if let Some(ref repo) = target.repository {
                    println!("    - Repo    : {}", repo);
                }
                if let Some(ref branch) = target.branch {
                    println!("    - Branch  : {}", branch);
                }
            }
            if let Some(ref targets) = intent.targets {
                println!("  • Strata 03: Multi-Repository Targets");
                if let Some(ref dom) = targets.domain {
                    println!("    - Domain  : {}", dom);
                }
                if !targets.repos.is_empty() {
                    println!("    - Repos   : [{}]", targets.repos.join(", "));
                }
                if !targets.depends_on.is_empty() {
                    println!("    - Depends : [{}]", targets.depends_on.join(", "));
                }
            }
        }
        println!("  • Strata 04: Workflows ({} registered)", module.workflows.len());
        for wf in &module.workflows {
            println!("    - Workflow: \"{}\" [Gear: {}, Timeout: {}s]", wf.name, wf.gear, wf.timeout_seconds);
            if !wf.swarms.is_empty() {
                println!("      * Swarms ({} registered):", wf.swarms.len());
                for sw in &wf.swarms {
                    let to_str = sw.timeout_seconds.map(|t| format!(", Timeout: {}s", t)).unwrap_or_default();
                    println!("        ~ Swarm: \"{}\" [Workers: {}, Strategy: {}, Preemption: {}{}]", sw.name, sw.workers, sw.strategy, sw.preemption, to_str);
                    if !sw.models.is_empty() {
                        println!("          Models: [{}]", sw.models.join(", "));
                    }
                }
            }
            for ph in &wf.phases {
                let wave_str = ph.wave.map(|w| format!(", Wave: {}", w)).unwrap_or_default();
                let dom_str = ph.domain.as_ref().map(|d| format!(", Domain: \"{}\"", d)).unwrap_or_default();
                let dep_str = if ph.depends_on.is_empty() { String::new() } else { format!(", Depends: [{}]", ph.depends_on.join(", ")) };
                let sb_str = ph.sandbox.as_ref().map(|s| format!(", Sandbox: {} (COW: {}, Net: {})", s.isolation, s.cow, s.network)).unwrap_or_default();
                println!("      * Phase: \"{}\" [Horizon: {}, Steps: {}{}{}{}{}]", ph.name, ph.horizon, ph.steps.len(), wave_str, dom_str, dep_str, sb_str);
                for st in &ph.steps {
                    let step_dep_str = if st.depends_on.is_empty() { String::new() } else { format!(" [Depends: {}]", st.depends_on.join(", ")) };
                    let swarm_str = st.swarm.as_ref().map(|s| format!(" [Swarm: \"{}\"]", s)).unwrap_or_default();
                    let step_sb_str = st.sandbox.as_ref().map(|s| {
                        let mut parts = vec![format!("Isolation: {}", s.isolation), format!("COW: {}", s.cow), format!("Net: {}", s.network)];
                        if let Some(ref img) = s.image { parts.push(format!("Image: \"{}\"", img)); }
                        if let Some(ref mem) = s.memory { parts.push(format!("Mem: {}", mem)); }
                        if let Some(cpus) = s.cpus { parts.push(format!("CPUs: {}", cpus)); }
                        format!(" [{}]", parts.join(", "))
                    }).unwrap_or_default();
                    println!("        + Step: \"{}\" (Ops: {}){}{}{}", st.name, st.operations.len(), step_dep_str, swarm_str, step_sb_str);
                    if let Some(ref pr) = st.prompt {
                        println!("          Prompt: \"{}\"", pr);
                    }
                    if !st.inputs.is_empty() {
                        let mut in_pairs: Vec<String> = st.inputs.iter().map(|(k, v)| format!("{}: {}", k, v)).collect();
                        in_pairs.sort();
                        println!("          Inputs: {{ {} }}", in_pairs.join(", "));
                    }
                    if !st.outputs.is_empty() {
                        let mut out_pairs: Vec<String> = st.outputs.iter().map(|(k, v)| format!("{}: {}", k, v)).collect();
                        out_pairs.sort();
                        println!("          Outputs: {{ {} }}", out_pairs.join(", "));
                    }
                    if !st.artifacts.is_empty() {
                        println!("          Artifacts: [{}]", st.artifacts.join(", "));
                    }
                }
            }
        }
    }
}

fn handle_compile(args: &[String]) {
    if args.is_empty() {
        eprintln!("Error: 'compile' requires a <file.dark> path.\n");
        print_usage();
        process::exit(1);
    }

    let file_path = &args[0];
    let mut out_file = None;

    let mut i = 1;
    while i < args.len() {
        if (args[i] == "-o" || args[i] == "--out") && i + 1 < args.len() {
            out_file = Some(args[i + 1].clone());
            i += 2;
        } else {
            i += 1;
        }
    }

    let source = read_file_or_exit(file_path);
    let tokens = match Lexer::tokenize(&source) {
        Ok(t) => t,
        Err(e) => {
            eprintln!("❌ Lexer error: {}", e);
            process::exit(1);
        }
    };

    let module = match Parser::parse(&tokens) {
        Ok(m) => m,
        Err(e) => {
            let formatted = DiagnosticFormatter::format_parse_error(&source, file_path, &e);
            eprintln!("{}", formatted);
            process::exit(1);
        }
    };

    let json_output = match module.to_json() {
        Ok(j) => j,
        Err(e) => {
            eprintln!("❌ Failed to serialize DarkIR: {}", e);
            process::exit(1);
        }
    };

    if let Some(target_path) = out_file {
        if let Err(e) = fs::write(&target_path, &json_output) {
            eprintln!("❌ Failed to write output to '{}': {}", target_path, e);
            process::exit(1);
        }
        println!("✅ Compiled '{}' -> '{}' ({} bytes)", file_path, target_path, json_output.len());
    } else {
        println!("{}", json_output);
    }
}
