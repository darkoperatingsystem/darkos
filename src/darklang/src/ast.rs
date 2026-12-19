//! Strongly-typed Abstract Syntax Tree & Dark Intermediate Representation (DarkIR).
//! Implements Standard 32 (Domain-Specific Language & Multi-Scale Execution IR).

use crate::token::Span;
use serde::{Deserialize, Serialize};
use std::collections::HashMap;
use std::fmt;

/// Multi-scale temporal horizons modeling time resolutions (Standard 32 Section 2).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Hash, Serialize, Deserialize, Default)]
#[serde(rename_all = "lowercase")]
pub enum TemporalHorizon {
    /// Months/quarters: Strategic initiatives and constitutional intents.
    Macro,
    /// Days/weeks: Milestones, epics, and release iterations.
    #[default]
    Meso,
    /// Hours/minutes: Workflow phases and parallel task waves.
    Micro,
    /// Seconds/milliseconds: Atomic steps, asserts, and file mutations.
    Nano,
}

impl fmt::Display for TemporalHorizon {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            TemporalHorizon::Macro => write!(f, "macro"),
            TemporalHorizon::Meso => write!(f, "meso"),
            TemporalHorizon::Micro => write!(f, "micro"),
            TemporalHorizon::Nano => write!(f, "nano"),
        }
    }
}

/// Lifecycle state machine for DarkOS operations across all horizons.
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize, Default)]
#[serde(rename_all = "UPPERCASE")]
pub enum ExecutionState {
    #[default]
    Pending,
    Dispatched,
    Running,
    Verifying,
    Converged,
    Blocked,
    Halted,
}

impl fmt::Display for ExecutionState {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            ExecutionState::Pending => write!(f, "PENDING"),
            ExecutionState::Dispatched => write!(f, "DISPATCHED"),
            ExecutionState::Running => write!(f, "RUNNING"),
            ExecutionState::Verifying => write!(f, "VERIFYING"),
            ExecutionState::Converged => write!(f, "CONVERGED"),
            ExecutionState::Blocked => write!(f, "BLOCKED"),
            ExecutionState::Halted => write!(f, "HALTED"),
        }
    }
}

/// Binary comparison operator in first-order SMT predicates (Dimension 5).
#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PredicateOp {
    Eq,     // ==
    NotEq,  // !=
    Lt,     // <
    LtEq,   // <=
    Gt,     // >
    GtEq,   // >=
}

impl fmt::Display for PredicateOp {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Eq => write!(f, "=="),
            Self::NotEq => write!(f, "!="),
            Self::Lt => write!(f, "<"),
            Self::LtEq => write!(f, "<="),
            Self::Gt => write!(f, ">"),
            Self::GtEq => write!(f, ">="),
        }
    }
}

/// A parsed first-order SMT invariant predicate (Dimension 5).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PredicateNode {
    pub subject: String,
    pub op: PredicateOp,
    pub target: String,
    pub condition: Option<String>,
    pub raw: String,
    pub span: Span,
}

impl PredicateNode {
    pub fn new(
        subject: String,
        op: PredicateOp,
        target: String,
        condition: Option<String>,
        raw: String,
        span: Span,
    ) -> Self {
        Self {
            subject,
            op,
            target,
            condition,
            raw,
            span,
        }
    }
}

/// Declarative invariant rule that must remain true.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct Invariant {
    pub expression: String,
    pub id: Option<String>,
    pub severity: String,
    pub predicate: Option<PredicateNode>,
    pub span: Span,
}

impl Invariant {
    pub fn new(expression: String, span: Span) -> Self {
        Self {
            expression,
            id: None,
            severity: "FATAL".to_string(),
            predicate: None,
            span,
        }
    }

    pub fn with_predicate(mut self, predicate: PredicateNode) -> Self {
        self.predicate = Some(predicate);
        self
    }
}

/// Target repository coordinate configuration.
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub struct TargetConfig {
    pub repository: Option<String>,
    pub branch: Option<String>,
    pub properties: HashMap<String, String>,
    pub span: Span,
}

/// Multi-repository target topology configuration (Dimension 1).
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub struct TargetsNode {
    pub domain: Option<String>,
    pub repos: Vec<String>,
    pub depends_on: Vec<String>,
    pub properties: HashMap<String, String>,
    pub span: Span,
}

impl TargetsNode {
    pub fn new(span: Span) -> Self {
        Self {
            domain: None,
            repos: Vec::new(),
            depends_on: Vec::new(),
            properties: HashMap::new(),
            span,
        }
    }
}

/// Declarative intent node modeling purpose and non-negotiable boundaries.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct IntentNode {
    pub name: String,
    pub epoch: String,
    pub horizon: TemporalHorizon,
    pub tier: u32,
    pub author: String,
    pub target: Option<TargetConfig>,
    pub targets: Option<TargetsNode>,
    pub invariants: Vec<Invariant>,
    pub state: ExecutionState,
    pub span: Span,
}

impl IntentNode {
    pub fn new(name: String, span: Span) -> Self {
        Self {
            name,
            epoch: "2026-Q3".to_string(),
            horizon: TemporalHorizon::Meso,
            tier: 10,
            author: "Dark Factory Swarm".to_string(),
            target: None,
            targets: None,
            invariants: Vec::new(),
            state: ExecutionState::Pending,
            span,
        }
    }
}

/// Atomic imperative step operation variant.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(tag = "type", content = "payload")]
pub enum StepOp {
    /// Shell command execution.
    Exec(String),
    /// Orchestrator internal command execution.
    Run(String),
    /// Git operation.
    Git(String),
    /// Verification assertion expression.
    Verify(String),
    /// Invariant assertion.
    Assert(String),
    /// Bounded retry loop.
    Retry { max: u32, backoff_seconds: Option<u64> },
    /// Emergency rollback command.
    Rollback(String),
}

/// Speculative multi-agent synthesis strategy (Dimension 2).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SwarmStrategy {
    FirstConverged,
    Consensus,
    BestOfN,
    MajorityVote,
    Custom(String),
}

impl Default for SwarmStrategy {
    fn default() -> Self {
        Self::FirstConverged
    }
}

impl fmt::Display for SwarmStrategy {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::FirstConverged => write!(f, "first_converged"),
            Self::Consensus => write!(f, "consensus"),
            Self::BestOfN => write!(f, "best_of_n"),
            Self::MajorityVote => write!(f, "majority_vote"),
            Self::Custom(s) => write!(f, "{}", s),
        }
    }
}

/// Swarm worker preemption policy upon candidate victory (Dimension 2).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum PreemptionPolicy {
    BroadcastCancel,
    Drain,
    Ignore,
    Custom(String),
}

impl Default for PreemptionPolicy {
    fn default() -> Self {
        Self::BroadcastCancel
    }
}

impl fmt::Display for PreemptionPolicy {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::BroadcastCancel => write!(f, "broadcast_cancel"),
            Self::Drain => write!(f, "drain"),
            Self::Ignore => write!(f, "ignore"),
            Self::Custom(s) => write!(f, "{}", s),
        }
    }
}

/// Declarative swarm definition block (Dimension 2).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct SwarmDefinitionNode {
    pub name: String,
    pub workers: u32,
    pub models: Vec<String>,
    pub strategy: SwarmStrategy,
    pub preemption: PreemptionPolicy,
    pub timeout_seconds: Option<u64>,
    pub properties: HashMap<String, String>,
    pub span: Span,
}

impl SwarmDefinitionNode {
    pub fn new(name: String, span: Span) -> Self {
        Self {
            name,
            workers: 1,
            models: Vec::new(),
            strategy: SwarmStrategy::FirstConverged,
            preemption: PreemptionPolicy::BroadcastCancel,
            timeout_seconds: None,
            properties: HashMap::new(),
            span,
        }
    }
}

/// Execution isolation substrate (Dimension 3).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum IsolationKind {
    Host,
    Cvm,
    Kvm,
    Custom(String),
}

impl Default for IsolationKind {
    fn default() -> Self {
        Self::Host
    }
}

impl fmt::Display for IsolationKind {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Host => write!(f, "host"),
            Self::Cvm => write!(f, "cvm"),
            Self::Kvm => write!(f, "kvm"),
            Self::Custom(s) => write!(f, "{}", s),
        }
    }
}

/// Network isolation policy for sandboxed execution (Dimension 3).
#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum NetworkPolicy {
    Offline,
    Online,
    Bridge,
    Host,
    Custom(String),
}

impl Default for NetworkPolicy {
    fn default() -> Self {
        Self::Offline
    }
}

impl fmt::Display for NetworkPolicy {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        match self {
            Self::Offline => write!(f, "offline"),
            Self::Online => write!(f, "online"),
            Self::Bridge => write!(f, "bridge"),
            Self::Host => write!(f, "host"),
            Self::Custom(s) => write!(f, "{}", s),
        }
    }
}

/// Declarative sandboxing, virtualization, and resource quota specification (Dimension 3).
#[derive(Debug, Clone, PartialEq, Default, Serialize, Deserialize)]
pub struct SandboxConfig {
    pub isolation: IsolationKind,
    pub cow: bool,
    pub network: NetworkPolicy,
    pub image: Option<String>,
    pub memory: Option<String>,
    pub cpus: Option<u32>,
    pub properties: HashMap<String, String>,
    pub span: Span,
}

impl SandboxConfig {
    pub fn new(span: Span) -> Self {
        Self {
            isolation: IsolationKind::Host,
            cow: false,
            network: NetworkPolicy::Offline,
            image: None,
            memory: None,
            cpus: None,
            properties: HashMap::new(),
            span,
        }
    }
}

/// Atomic imperative step node at nano horizon.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct StepNode {
    pub name: String,
    pub horizon: TemporalHorizon,
    pub depends_on: Vec<String>,
    pub swarm: Option<String>,
    pub prompt: Option<String>,
    pub inputs: HashMap<String, String>,
    pub outputs: HashMap<String, String>,
    pub artifacts: Vec<String>,
    pub sandbox: Option<SandboxConfig>,
    pub operations: Vec<StepOp>,
    pub state: ExecutionState,
    pub span: Span,
}

impl StepNode {
    pub fn new(name: String, span: Span) -> Self {
        Self {
            name,
            horizon: TemporalHorizon::Nano,
            depends_on: Vec::new(),
            swarm: None,
            prompt: None,
            inputs: HashMap::new(),
            outputs: HashMap::new(),
            artifacts: Vec::new(),
            sandbox: None,
            operations: Vec::new(),
            state: ExecutionState::Pending,
            span,
        }
    }
}

/// Group of steps executed sequentially or concurrently at micro horizon.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct PhaseNode {
    pub name: String,
    pub horizon: TemporalHorizon,
    pub concurrency: u32,
    pub wave: Option<u32>,
    pub domain: Option<String>,
    pub depends_on: Vec<String>,
    pub sandbox: Option<SandboxConfig>,
    pub steps: Vec<StepNode>,
    pub state: ExecutionState,
    pub span: Span,
}

impl PhaseNode {
    pub fn new(name: String, span: Span) -> Self {
        Self {
            name,
            horizon: TemporalHorizon::Micro,
            concurrency: 1,
            wave: None,
            domain: None,
            depends_on: Vec::new(),
            sandbox: None,
            steps: Vec::new(),
            state: ExecutionState::Pending,
            span,
        }
    }
}

/// Imperative workflow DAG node at meso/micro horizon.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct WorkflowNode {
    pub name: String,
    pub gear: u8,
    pub timeout_seconds: u64,
    pub swarms: Vec<SwarmDefinitionNode>,
    pub phases: Vec<PhaseNode>,
    pub state: ExecutionState,
    pub span: Span,
}

impl WorkflowNode {
    pub fn new(name: String, span: Span) -> Self {
        Self {
            name,
            gear: 2,
            timeout_seconds: 3600,
            swarms: Vec::new(),
            phases: Vec::new(),
            state: ExecutionState::Pending,
            span,
        }
    }
}

/// Top-level Intermediate Representation compilation unit.
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct DarkIRModule {
    pub version: String,
    pub intent: Option<IntentNode>,
    pub workflows: Vec<WorkflowNode>,
    pub span: Span,
}

impl DarkIRModule {
    pub fn new(span: Span) -> Self {
        Self {
            version: "1.0.0".to_string(),
            intent: None,
            workflows: Vec::new(),
            span,
        }
    }

    /// Serializes DarkIR to formatted JSON string.
    pub fn to_json(&self) -> Result<String, serde_json::Error> {
        serde_json::to_string_pretty(self)
    }

    /// Deserializes DarkIR from JSON string.
    pub fn from_json(json_str: &str) -> Result<Self, serde_json::Error> {
        serde_json::from_str(json_str)
    }
}
