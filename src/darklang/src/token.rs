//! Token definitions for the DarkLang compiler (Standard 32).

use serde::{Deserialize, Serialize};
use std::fmt;

/// Source code location span for diagnostic reporting.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Default, Serialize, Deserialize)]
pub struct Span {
    pub line: usize,
    pub column: usize,
    pub offset: usize,
    pub length: usize,
}

impl Span {
    pub fn new(line: usize, column: usize, offset: usize, length: usize) -> Self {
        Self {
            line,
            column,
            offset,
            length,
        }
    }

    pub fn point(line: usize, column: usize, offset: usize) -> Self {
        Self::new(line, column, offset, 0)
    }
}

impl fmt::Display for Span {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        write!(f, "{}:{}:{}+{}", self.line, self.column, self.offset, self.length)
    }
}

/// Token classification enum covering DarkLang lexical grammar.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub enum TokenKind {
    // Delimiters & Punctuation
    LBrace,       // {
    RBrace,       // }
    LParen,       // (
    RParen,       // )
    LBracket,     // [
    RBracket,     // ]
    Colon,        // :
    Semicolon,    // ;
    Comma,        // ,
    Dot,          // .
    Arrow,        // ->
    FatArrow,     // =>

    // Operators
    Equal,        // =
    DoubleEqual,  // ==
    NotEqual,     // !=
    Lt,           // <
    LtEq,         // <=
    Gt,           // >
    GtEq,         // >=
    Plus,         // +
    Minus,        // -
    Star,         // *
    Slash,        // /

    // Literals
    Ident(String),
    StringLit(String),
    IntLit(i64),
    FloatLit(f64),
    BoolLit(bool),

    // Declarations & Block Keywords
    Intent,
    Workflow,
    Phase,
    Step,
    Target,
    Targets,
    Invariants,
    Swarm,

    // Attribute Keywords
    Epoch,
    Horizon,
    Tier,
    Author,
    Gear,
    Timeout,
    Concurrency,
    Domain,
    Repos,
    Wave,
    DependsOn,
    Workers,
    Models,
    Strategy,
    Preemption,
    Prompt,

    // Dataflow & Artifact Keywords
    Inputs,
    Outputs,
    Artifacts,

    // Sandboxing & Virtualization Keywords (Dimension 3)
    Isolation,
    Sandbox,
    Cow,
    Network,
    Image,
    Memory,
    Cpus,
    Resources,
    Cvm,
    Kvm,
    Host,
    Offline,
    Online,
    Bridge,

    // Predicate & SMT Invariant Keywords (Dimension 5)
    When,

    // Imperative & Execution Keywords
    Exec,
    Run,
    Git,
    Verify,
    Assert,
    Retry,
    Rollback,
    OnFailure,

    // Temporal Horizon Keywords
    Macro,
    Meso,
    Micro,
    Nano,

    // Special
    Eof,
}

impl fmt::Display for TokenKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            TokenKind::LBrace => write!(f, "{{"),
            TokenKind::RBrace => write!(f, "}}"),
            TokenKind::LParen => write!(f, "("),
            TokenKind::RParen => write!(f, ")"),
            TokenKind::LBracket => write!(f, "["),
            TokenKind::RBracket => write!(f, "]"),
            TokenKind::Colon => write!(f, ":"),
            TokenKind::Semicolon => write!(f, ";"),
            TokenKind::Comma => write!(f, ","),
            TokenKind::Dot => write!(f, "."),
            TokenKind::Arrow => write!(f, "->"),
            TokenKind::FatArrow => write!(f, "=>"),
            TokenKind::Equal => write!(f, "="),
            TokenKind::DoubleEqual => write!(f, "=="),
            TokenKind::NotEqual => write!(f, "!="),
            TokenKind::Lt => write!(f, "<"),
            TokenKind::LtEq => write!(f, "<="),
            TokenKind::Gt => write!(f, ">"),
            TokenKind::GtEq => write!(f, ">="),
            TokenKind::Plus => write!(f, "+"),
            TokenKind::Minus => write!(f, "-"),
            TokenKind::Star => write!(f, "*"),
            TokenKind::Slash => write!(f, "/"),
            TokenKind::Ident(s) => write!(f, "{}", s),
            TokenKind::StringLit(s) => write!(f, "\"{}\"", s),
            TokenKind::IntLit(n) => write!(f, "{}", n),
            TokenKind::FloatLit(n) => write!(f, "{}", n),
            TokenKind::BoolLit(b) => write!(f, "{}", b),
            TokenKind::Intent => write!(f, "intent"),
            TokenKind::Workflow => write!(f, "workflow"),
            TokenKind::Phase => write!(f, "phase"),
            TokenKind::Step => write!(f, "step"),
            TokenKind::Target => write!(f, "target"),
            TokenKind::Targets => write!(f, "targets"),
            TokenKind::Invariants => write!(f, "invariants"),
            TokenKind::Swarm => write!(f, "swarm"),
            TokenKind::Epoch => write!(f, "epoch"),
            TokenKind::Horizon => write!(f, "horizon"),
            TokenKind::Tier => write!(f, "tier"),
            TokenKind::Author => write!(f, "author"),
            TokenKind::Gear => write!(f, "gear"),
            TokenKind::Timeout => write!(f, "timeout"),
            TokenKind::Concurrency => write!(f, "concurrency"),
            TokenKind::Domain => write!(f, "domain"),
            TokenKind::Repos => write!(f, "repos"),
            TokenKind::Wave => write!(f, "wave"),
            TokenKind::DependsOn => write!(f, "depends_on"),
            TokenKind::Workers => write!(f, "workers"),
            TokenKind::Models => write!(f, "models"),
            TokenKind::Strategy => write!(f, "strategy"),
            TokenKind::Preemption => write!(f, "preemption"),
            TokenKind::Prompt => write!(f, "prompt"),
            TokenKind::Inputs => write!(f, "inputs"),
            TokenKind::Outputs => write!(f, "outputs"),
            TokenKind::Artifacts => write!(f, "artifacts"),
            TokenKind::Isolation => write!(f, "isolation"),
            TokenKind::Sandbox => write!(f, "sandbox"),
            TokenKind::Cow => write!(f, "cow"),
            TokenKind::Network => write!(f, "network"),
            TokenKind::Image => write!(f, "image"),
            TokenKind::Memory => write!(f, "memory"),
            TokenKind::Cpus => write!(f, "cpus"),
            TokenKind::Resources => write!(f, "resources"),
            TokenKind::Cvm => write!(f, "cvm"),
            TokenKind::Kvm => write!(f, "kvm"),
            TokenKind::Host => write!(f, "host"),
            TokenKind::Offline => write!(f, "offline"),
            TokenKind::Online => write!(f, "online"),
            TokenKind::Bridge => write!(f, "bridge"),
            TokenKind::When => write!(f, "when"),
            TokenKind::Exec => write!(f, "exec"),
            TokenKind::Run => write!(f, "run"),
            TokenKind::Git => write!(f, "git"),
            TokenKind::Verify => write!(f, "verify"),
            TokenKind::Assert => write!(f, "assert"),
            TokenKind::Retry => write!(f, "retry"),
            TokenKind::Rollback => write!(f, "rollback"),
            TokenKind::OnFailure => write!(f, "on_failure"),
            TokenKind::Macro => write!(f, "macro"),
            TokenKind::Meso => write!(f, "meso"),
            TokenKind::Micro => write!(f, "micro"),
            TokenKind::Nano => write!(f, "nano"),
            TokenKind::Eof => write!(f, "<EOF>"),
        }
    }
}

/// A token emitted by the lexer, pairing a kind with its source span.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Token {
    pub kind: TokenKind,
    pub span: Span,
}

impl Token {
    pub fn new(kind: TokenKind, span: Span) -> Self {
        Self { kind, span }
    }
}
