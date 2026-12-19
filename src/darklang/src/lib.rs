//! DarkLang Core Library (Standard 32 & Standard 34).
//! High-performance compiler frontend, AST, and invariant solver.

pub mod ast;
pub mod diagnostics;
pub mod lexer;
pub mod ontology;
pub mod parser;
pub mod solver;
pub mod token;

pub use ast::{
    DarkIRModule, ExecutionState, IntentNode, Invariant, IsolationKind, NetworkPolicy, PhaseNode,
    PredicateNode, PredicateOp, PreemptionPolicy, SandboxConfig, StepNode, StepOp,
    SwarmDefinitionNode, SwarmStrategy, TargetConfig, TargetsNode, TemporalHorizon, WorkflowNode,
};
pub use diagnostics::DiagnosticFormatter;
pub use lexer::{LexError, Lexer};
pub use parser::{ParseError, Parser};
pub use solver::{DiagnosticSeverity, InvariantSolver, SolverDiagnostic, SolverReport};
pub use token::{Span, Token, TokenKind};

/// Convenience function to compile source text directly into a DarkIRModule AST.
pub fn parse_source(input: &str) -> Result<DarkIRModule, Box<dyn std::error::Error>> {
    let tokens = Lexer::tokenize(input)?;
    let module = Parser::parse(&tokens)?;
    Ok(module)
}

/// Convenience function to compile and statically verify a DarkLang source manifest.
pub fn check_source(input: &str) -> Result<(DarkIRModule, SolverReport), Box<dyn std::error::Error>> {
    let module = parse_source(input)?;
    let report = InvariantSolver::solve(&module);
    Ok((module, report))
}
