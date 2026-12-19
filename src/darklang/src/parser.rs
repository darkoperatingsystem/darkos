//! Recursive-descent parser for DarkLang source files (Standard 32).

use crate::ast::{
    DarkIRModule, IntentNode, Invariant, IsolationKind, NetworkPolicy, PhaseNode, PredicateNode,
    PredicateOp, PreemptionPolicy, SandboxConfig, StepNode, StepOp, SwarmDefinitionNode,
    SwarmStrategy, TargetConfig, TargetsNode, TemporalHorizon, WorkflowNode,
};
use crate::token::{Span, Token, TokenKind};
use std::collections::HashMap;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Clone)]
pub enum ParseError {
    #[error("Expected {expected}, but found {found} at {span}")]
    UnexpectedToken {
        expected: String,
        found: String,
        span: Span,
    },

    #[error("Unexpected end of file, expected {expected}")]
    UnexpectedEof { expected: String },

    #[error("Invalid temporal horizon '{value}' at {span}")]
    InvalidHorizon { value: String, span: Span },

    #[error("Syntax error at {span}: {message}")]
    Custom { message: String, span: Span },
}

pub struct Parser<'a> {
    tokens: &'a [Token],
    cursor: usize,
}

impl<'a> Parser<'a> {
    pub fn new(tokens: &'a [Token]) -> Self {
        Self { tokens, cursor: 0 }
    }

    pub fn parse(tokens: &'a [Token]) -> Result<DarkIRModule, ParseError> {
        let mut parser = Self::new(tokens);
        parser.parse_manifest()
    }

    fn peek(&self) -> Option<&'a Token> {
        self.tokens.get(self.cursor)
    }

    fn peek_next(&self) -> Option<&'a Token> {
        self.tokens.get(self.cursor + 1)
    }

    #[allow(dead_code)]
    fn peek_kind(&self) -> Option<&'a TokenKind> {
        self.peek().map(|t| &t.kind)
    }

    fn advance(&mut self) -> Option<&'a Token> {
        let tok = self.tokens.get(self.cursor);
        if tok.is_some() {
            self.cursor += 1;
        }
        tok
    }

    #[allow(dead_code)]
    fn check(&self, kind: &TokenKind) -> bool {
        match self.peek_kind() {
            Some(k) => std::mem::discriminant(k) == std::mem::discriminant(kind),
            None => false,
        }
    }

    fn expect(&mut self, kind: &TokenKind) -> Result<&'a Token, ParseError> {
        let current = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: format!("{}", kind),
                });
            }
        };

        if std::mem::discriminant(&current.kind) == std::mem::discriminant(kind) {
            Ok(self.advance().unwrap())
        } else {
            Err(ParseError::UnexpectedToken {
                expected: format!("{}", kind),
                found: format!("{}", current.kind),
                span: current.span,
            })
        }
    }

    fn expect_string(&mut self) -> Result<(String, Span), ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "string literal".to_string(),
                });
            }
        };

        match &tok.kind {
            TokenKind::StringLit(s) => {
                let s = s.clone();
                let span = tok.span;
                self.advance();
                Ok((s, span))
            }
            _ => Err(ParseError::UnexpectedToken {
                expected: "string literal".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            }),
        }
    }

    fn expect_ident_or_string(&mut self) -> Result<(String, Span), ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "identifier or string".to_string(),
                });
            }
        };

        match &tok.kind {
            TokenKind::Ident(s) | TokenKind::StringLit(s) => {
                let s = s.clone();
                let span = tok.span;
                self.advance();
                Ok((s, span))
            }
            // Contextual keywords allowable as identifiers or dictionary keys
            TokenKind::Domain
            | TokenKind::Repos
            | TokenKind::Wave
            | TokenKind::DependsOn
            | TokenKind::Target
            | TokenKind::Targets
            | TokenKind::Epoch
            | TokenKind::Horizon
            | TokenKind::Tier
            | TokenKind::Author
            | TokenKind::Gear
            | TokenKind::Timeout
            | TokenKind::Concurrency
            | TokenKind::Swarm
            | TokenKind::Workers
            | TokenKind::Models
            | TokenKind::Strategy
            | TokenKind::Preemption
            | TokenKind::Prompt
            | TokenKind::Inputs
            | TokenKind::Outputs
            | TokenKind::Artifacts
            | TokenKind::Isolation
            | TokenKind::Sandbox
            | TokenKind::Cow
            | TokenKind::Network
            | TokenKind::Image
            | TokenKind::Memory
            | TokenKind::Cpus
            | TokenKind::Resources
            | TokenKind::Cvm
            | TokenKind::Kvm
            | TokenKind::Host
            | TokenKind::Offline
            | TokenKind::Online
            | TokenKind::Bridge
            | TokenKind::When
            | TokenKind::Exec
            | TokenKind::Run
            | TokenKind::Git
            | TokenKind::Verify
            | TokenKind::Assert
            | TokenKind::Retry
            | TokenKind::Rollback
            | TokenKind::OnFailure
            | TokenKind::Macro
            | TokenKind::Meso
            | TokenKind::Micro
            | TokenKind::Nano => {
                let s = format!("{}", tok.kind);
                let span = tok.span;
                self.advance();
                Ok((s, span))
            }
            _ => Err(ParseError::UnexpectedToken {
                expected: "identifier or string".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            }),
        }
    }

    fn expect_int(&mut self) -> Result<(i64, Span), ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "integer literal".to_string(),
                });
            }
        };

        match &tok.kind {
            TokenKind::IntLit(n) => {
                let n = *n;
                let span = tok.span;
                self.advance();
                Ok((n, span))
            }
            _ => Err(ParseError::UnexpectedToken {
                expected: "integer literal".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            }),
        }
    }

    fn expect_bool(&mut self) -> Result<(bool, Span), ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "boolean literal (true, false)".to_string(),
                });
            }
        };

        match &tok.kind {
            TokenKind::BoolLit(b) => {
                let b = *b;
                let span = tok.span;
                self.advance();
                Ok((b, span))
            }
            TokenKind::Ident(s) => match s.as_str() {
                "true" => {
                    let span = tok.span;
                    self.advance();
                    Ok((true, span))
                }
                "false" => {
                    let span = tok.span;
                    self.advance();
                    Ok((false, span))
                }
                _ => Err(ParseError::UnexpectedToken {
                    expected: "boolean literal (true, false)".to_string(),
                    found: format!("{}", tok.kind),
                    span: tok.span,
                }),
            },
            _ => Err(ParseError::UnexpectedToken {
                expected: "boolean literal (true, false)".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            }),
        }
    }

    pub fn parse_manifest(&mut self) -> Result<DarkIRModule, ParseError> {
        let start_span = self
            .peek()
            .map(|t| t.span)
            .unwrap_or_else(|| Span::point(1, 1, 0));
        let mut module = DarkIRModule::new(start_span);

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => break,
                TokenKind::Intent => {
                    let intent = self.parse_intent()?;
                    module.intent = Some(intent);
                }
                TokenKind::Workflow => {
                    let workflow = self.parse_workflow()?;
                    module.workflows.push(workflow);
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "'intent' or 'workflow'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(module)
    }

    fn parse_intent(&mut self) -> Result<IntentNode, ParseError> {
        let intent_tok = self.expect(&TokenKind::Intent)?;
        let (name, _) = self.expect_string()?;
        self.expect(&TokenKind::LBrace)?;

        let mut intent = IntentNode::new(name, intent_tok.span);

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                TokenKind::RBrace => {
                    self.advance();
                    break;
                }
                TokenKind::Epoch => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (epoch, _) = self.expect_string()?;
                    intent.epoch = epoch;
                }
                TokenKind::Horizon => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    intent.horizon = self.parse_temporal_horizon()?;
                }
                TokenKind::Tier => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (tier, _) = self.expect_int()?;
                    intent.tier = tier as u32;
                }
                TokenKind::Author => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (author, _) = self.expect_string()?;
                    intent.author = author;
                }
                TokenKind::Target => {
                    let target = self.parse_target_block()?;
                    intent.target = Some(target);
                }
                TokenKind::Targets => {
                    let targets = self.parse_targets_block()?;
                    intent.targets = Some(targets);
                }
                TokenKind::Invariants => {
                    let invariants = self.parse_invariants_block()?;
                    intent.invariants = invariants;
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "intent attribute (epoch, horizon, tier, author, target, targets, invariants) or '}'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(intent)
    }

    fn parse_target_block(&mut self) -> Result<TargetConfig, ParseError> {
        let tok = self.expect(&TokenKind::Target)?;
        self.expect(&TokenKind::LBrace)?;

        let mut target = TargetConfig {
            repository: None,
            branch: None,
            properties: HashMap::new(),
            span: tok.span,
        };

        while let Some(t) = self.peek() {
            if t.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "'}'".to_string(),
                });
            }
            if t.kind == TokenKind::RBrace {
                self.advance();
                break;
            }

            let (key, _) = self.expect_ident_or_string()?;
            self.expect(&TokenKind::Colon)?;
            let (val, _) = self.expect_string()?;

            match key.as_str() {
                "repository" | "repo" => target.repository = Some(val),
                "branch" => target.branch = Some(val),
                _ => {
                    target.properties.insert(key, val);
                }
            }
        }

        Ok(target)
    }

    fn parse_targets_block(&mut self) -> Result<TargetsNode, ParseError> {
        let tok = self.expect(&TokenKind::Targets)?;
        self.expect(&TokenKind::LBrace)?;

        let mut targets = TargetsNode::new(tok.span);

        while let Some(t) = self.peek() {
            if t.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "'}'".to_string(),
                });
            }
            if t.kind == TokenKind::RBrace {
                self.advance();
                break;
            }

            let (key, _) = self.expect_ident_or_string()?;
            self.expect(&TokenKind::Colon)?;

            match key.as_str() {
                "domain" => {
                    let (val, _) = self.expect_string()?;
                    targets.domain = Some(val);
                }
                "repos" | "repositories" => {
                    targets.repos = self.parse_string_array()?;
                }
                "depends_on" | "dependencies" => {
                    targets.depends_on = self.parse_string_array()?;
                }
                _ => {
                    let (val, _) = self.expect_string()?;
                    targets.properties.insert(key, val);
                }
            }
        }

        Ok(targets)
    }

    fn parse_string_array(&mut self) -> Result<Vec<String>, ParseError> {
        self.expect(&TokenKind::LBracket)?;
        let mut items = Vec::new();

        while let Some(tok) = self.peek() {
            if tok.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "']'".to_string(),
                });
            }
            if tok.kind == TokenKind::RBracket {
                self.advance();
                break;
            }

            let (item, _) = self.expect_ident_or_string()?;
            items.push(item);

            if let Some(next) = self.peek() {
                if next.kind == TokenKind::Comma {
                    self.advance();
                } else if next.kind != TokenKind::RBracket {
                    return Err(ParseError::UnexpectedToken {
                        expected: "',' or ']'".to_string(),
                        found: format!("{}", next.kind),
                        span: next.span,
                    });
                }
            }
        }

        Ok(items)
    }

    fn parse_swarm_block(&mut self) -> Result<SwarmDefinitionNode, ParseError> {
        let swarm_tok = self.expect(&TokenKind::Swarm)?;
        let (name, _) = self.expect_string()?;
        self.expect(&TokenKind::LBrace)?;

        let mut swarm = SwarmDefinitionNode::new(name, swarm_tok.span);

        while let Some(tok) = self.peek() {
            if tok.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "'}'".to_string(),
                });
            }
            if tok.kind == TokenKind::RBrace {
                self.advance();
                break;
            }

            let (key, _) = self.expect_ident_or_string()?;
            self.expect(&TokenKind::Colon)?;

            match key.as_str() {
                "workers" => {
                    let (val, _) = self.expect_int()?;
                    swarm.workers = val as u32;
                }
                "models" => {
                    swarm.models = self.parse_string_array()?;
                }
                "strategy" => {
                    let (strat_str, _) = self.expect_ident_or_string()?;
                    swarm.strategy = match strat_str.as_str() {
                        "first_converged" => SwarmStrategy::FirstConverged,
                        "consensus" => SwarmStrategy::Consensus,
                        "best_of_n" => SwarmStrategy::BestOfN,
                        "majority_vote" => SwarmStrategy::MajorityVote,
                        other => SwarmStrategy::Custom(other.to_string()),
                    };
                }
                "preemption" => {
                    let (preempt_str, _) = self.expect_ident_or_string()?;
                    swarm.preemption = match preempt_str.as_str() {
                        "broadcast_cancel" => PreemptionPolicy::BroadcastCancel,
                        "drain" => PreemptionPolicy::Drain,
                        "ignore" => PreemptionPolicy::Ignore,
                        other => PreemptionPolicy::Custom(other.to_string()),
                    };
                }
                "timeout" => {
                    let (val, _) = self.expect_int()?;
                    swarm.timeout_seconds = Some(val as u64);
                    if let Some(tok) = self.peek() {
                        if let TokenKind::Ident(unit) = &tok.kind {
                            if unit == "s" || unit == "sec" || unit == "seconds" {
                                self.advance();
                            }
                        }
                    }
                }
                _ => {
                    let (val, _) = self.expect_ident_or_string()?;
                    swarm.properties.insert(key, val);
                }
            }
        }

        Ok(swarm)
    }

    fn parse_isolation_kind(&mut self) -> Result<IsolationKind, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "isolation kind (cvm, kvm, host)".to_string(),
                });
            }
        };
        let kind = match &tok.kind {
            TokenKind::Cvm => IsolationKind::Cvm,
            TokenKind::Kvm => IsolationKind::Kvm,
            TokenKind::Host => IsolationKind::Host,
            TokenKind::Ident(s) => match s.to_lowercase().as_str() {
                "cvm" => IsolationKind::Cvm,
                "kvm" => IsolationKind::Kvm,
                "host" => IsolationKind::Host,
                _ => IsolationKind::Custom(s.clone()),
            },
            TokenKind::StringLit(s) => match s.to_lowercase().as_str() {
                "cvm" => IsolationKind::Cvm,
                "kvm" => IsolationKind::Kvm,
                "host" => IsolationKind::Host,
                _ => IsolationKind::Custom(s.clone()),
            },
            other => {
                return Err(ParseError::UnexpectedToken {
                    expected: "isolation kind (cvm, kvm, host)".to_string(),
                    found: format!("{}", other),
                    span: tok.span,
                });
            }
        };
        self.advance();
        Ok(kind)
    }

    fn parse_network_policy(&mut self) -> Result<NetworkPolicy, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "network policy (offline, online, bridge, host)".to_string(),
                });
            }
        };
        let pol = match &tok.kind {
            TokenKind::Offline => NetworkPolicy::Offline,
            TokenKind::Online => NetworkPolicy::Online,
            TokenKind::Bridge => NetworkPolicy::Bridge,
            TokenKind::Host => NetworkPolicy::Host,
            TokenKind::Ident(s) => match s.to_lowercase().as_str() {
                "offline" => NetworkPolicy::Offline,
                "online" => NetworkPolicy::Online,
                "bridge" => NetworkPolicy::Bridge,
                "host" => NetworkPolicy::Host,
                _ => NetworkPolicy::Custom(s.clone()),
            },
            TokenKind::StringLit(s) => match s.to_lowercase().as_str() {
                "offline" => NetworkPolicy::Offline,
                "online" => NetworkPolicy::Online,
                "bridge" => NetworkPolicy::Bridge,
                "host" => NetworkPolicy::Host,
                _ => NetworkPolicy::Custom(s.clone()),
            },
            other => {
                return Err(ParseError::UnexpectedToken {
                    expected: "network policy (offline, online, bridge, host)".to_string(),
                    found: format!("{}", other),
                    span: tok.span,
                });
            }
        };
        self.advance();
        Ok(pol)
    }

    fn parse_memory_value(&mut self) -> Result<String, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "memory value (e.g. \"4G\" or 4GB)".to_string(),
                });
            }
        };
        match &tok.kind {
            TokenKind::StringLit(s) => {
                let s = s.clone();
                self.advance();
                Ok(s)
            }
            TokenKind::IntLit(n) => {
                let n = *n;
                self.advance();
                if let Some(next) = self.peek() {
                    if let TokenKind::Ident(unit) = &next.kind {
                        let u = unit.clone();
                        self.advance();
                        return Ok(format!("{}{}", n, u));
                    }
                }
                Ok(format!("{}", n))
            }
            TokenKind::Ident(s) => {
                let s = s.clone();
                self.advance();
                Ok(s)
            }
            other => Err(ParseError::UnexpectedToken {
                expected: "memory value (string, integer, or size expression)".to_string(),
                found: format!("{}", other),
                span: tok.span,
            }),
        }
    }

    fn parse_sandbox_body(&mut self, config: &mut SandboxConfig) -> Result<(), ParseError> {
        if self.peek_kind() == Some(&TokenKind::Colon) {
            self.advance();
        }
        self.expect(&TokenKind::LBrace)?;

        while let Some(tok) = self.peek() {
            if tok.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "'}'".to_string(),
                });
            }
            if tok.kind == TokenKind::RBrace {
                self.advance();
                break;
            }

            match &tok.kind {
                TokenKind::Isolation => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    config.isolation = self.parse_isolation_kind()?;
                }
                TokenKind::Cow => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (b, _) = self.expect_bool()?;
                    config.cow = b;
                }
                TokenKind::Network => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    config.network = self.parse_network_policy()?;
                }
                TokenKind::Image => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (img, _) = self.expect_string()?;
                    config.image = Some(img);
                }
                TokenKind::Memory => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    config.memory = Some(self.parse_memory_value()?);
                }
                TokenKind::Cpus => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (c, _) = self.expect_int()?;
                    config.cpus = Some(c as u32);
                }
                TokenKind::Resources => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    self.expect(&TokenKind::LBrace)?;
                    while let Some(rtok) = self.peek() {
                        if rtok.kind == TokenKind::Eof {
                            return Err(ParseError::UnexpectedEof {
                                expected: "'}'".to_string(),
                            });
                        }
                        if rtok.kind == TokenKind::RBrace {
                            self.advance();
                            break;
                        }
                        match &rtok.kind {
                            TokenKind::Memory => {
                                self.advance();
                                self.expect(&TokenKind::Colon)?;
                                config.memory = Some(self.parse_memory_value()?);
                            }
                            TokenKind::Cpus => {
                                self.advance();
                                self.expect(&TokenKind::Colon)?;
                                let (c, _) = self.expect_int()?;
                                config.cpus = Some(c as u32);
                            }
                            _ => {
                                let (key, _) = self.expect_ident_or_string()?;
                                self.expect(&TokenKind::Colon)?;
                                match key.as_str() {
                                    "memory" => config.memory = Some(self.parse_memory_value()?),
                                    "cpus" => {
                                        let (c, _) = self.expect_int()?;
                                        config.cpus = Some(c as u32);
                                    }
                                    _ => {
                                        let (val, _) = self.expect_ident_or_string()?;
                                        config.properties.insert(key, val);
                                    }
                                }
                            }
                        }
                        if let Some(next) = self.peek() {
                            if next.kind == TokenKind::Comma {
                                self.advance();
                            }
                        }
                    }
                }
                _ => {
                    let (key, _) = self.expect_ident_or_string()?;
                    self.expect(&TokenKind::Colon)?;
                    match key.as_str() {
                        "isolation" => config.isolation = self.parse_isolation_kind()?,
                        "cow" => {
                            let (b, _) = self.expect_bool()?;
                            config.cow = b;
                        }
                        "network" => config.network = self.parse_network_policy()?,
                        "image" => {
                            let (img, _) = self.expect_string()?;
                            config.image = Some(img);
                        }
                        "memory" => config.memory = Some(self.parse_memory_value()?),
                        "cpus" => {
                            let (c, _) = self.expect_int()?;
                            config.cpus = Some(c as u32);
                        }
                        _ => {
                            let (val, _) = self.expect_ident_or_string()?;
                            config.properties.insert(key, val);
                        }
                    }
                }
            }

            if let Some(next) = self.peek() {
                if next.kind == TokenKind::Comma {
                    self.advance();
                }
            }
        }

        Ok(())
    }

    fn parse_sandbox_block(&mut self) -> Result<SandboxConfig, ParseError> {
        let sb_tok = self.expect(&TokenKind::Sandbox)?;
        let mut config = SandboxConfig::new(sb_tok.span);
        self.parse_sandbox_body(&mut config)?;
        Ok(config)
    }

    fn apply_sandbox_attribute(
        &mut self,
        sandbox_opt: &mut Option<SandboxConfig>,
        tok_kind: &TokenKind,
        span: Span,
    ) -> Result<(), ParseError> {
        if *tok_kind == TokenKind::Sandbox {
            let sb = self.parse_sandbox_block()?;
            if let Some(existing) = sandbox_opt {
                if sb.isolation != IsolationKind::Host {
                    existing.isolation = sb.isolation;
                }
                if sb.cow {
                    existing.cow = true;
                }
                if sb.network != NetworkPolicy::Offline {
                    existing.network = sb.network;
                }
                if sb.image.is_some() {
                    existing.image = sb.image;
                }
                if sb.memory.is_some() {
                    existing.memory = sb.memory;
                }
                if sb.cpus.is_some() {
                    existing.cpus = sb.cpus;
                }
                existing.properties.extend(sb.properties);
            } else {
                *sandbox_opt = Some(sb);
            }
            return Ok(());
        }

        if *tok_kind == TokenKind::Resources {
            self.advance();
            if self.peek_kind() == Some(&TokenKind::Colon) {
                self.advance();
            }
            self.expect(&TokenKind::LBrace)?;
            let cfg = sandbox_opt.get_or_insert_with(|| SandboxConfig::new(span));
            while let Some(rtok) = self.peek() {
                if rtok.kind == TokenKind::Eof {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                if rtok.kind == TokenKind::RBrace {
                    self.advance();
                    break;
                }
                match &rtok.kind {
                    TokenKind::Memory => {
                        self.advance();
                        self.expect(&TokenKind::Colon)?;
                        cfg.memory = Some(self.parse_memory_value()?);
                    }
                    TokenKind::Cpus => {
                        self.advance();
                        self.expect(&TokenKind::Colon)?;
                        let (c, _) = self.expect_int()?;
                        cfg.cpus = Some(c as u32);
                    }
                    _ => {
                        let (key, _) = self.expect_ident_or_string()?;
                        self.expect(&TokenKind::Colon)?;
                        match key.as_str() {
                            "memory" => cfg.memory = Some(self.parse_memory_value()?),
                            "cpus" => {
                                let (c, _) = self.expect_int()?;
                                cfg.cpus = Some(c as u32);
                            }
                            _ => {
                                let (val, _) = self.expect_ident_or_string()?;
                                cfg.properties.insert(key, val);
                            }
                        }
                    }
                }
                if let Some(next) = self.peek() {
                    if next.kind == TokenKind::Comma {
                        self.advance();
                    }
                }
            }
            return Ok(());
        }

        let cfg = sandbox_opt.get_or_insert_with(|| SandboxConfig::new(span));
        match tok_kind {
            TokenKind::Isolation => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                cfg.isolation = self.parse_isolation_kind()?;
            }
            TokenKind::Cow => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                let (b, _) = self.expect_bool()?;
                cfg.cow = b;
            }
            TokenKind::Network => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                cfg.network = self.parse_network_policy()?;
            }
            TokenKind::Image => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                let (img, _) = self.expect_string()?;
                cfg.image = Some(img);
            }
            TokenKind::Memory => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                cfg.memory = Some(self.parse_memory_value()?);
            }
            TokenKind::Cpus => {
                self.advance();
                self.expect(&TokenKind::Colon)?;
                let (c, _) = self.expect_int()?;
                cfg.cpus = Some(c as u32);
            }
            _ => {}
        }
        Ok(())
    }

    fn parse_map_value(&mut self) -> Result<String, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "value (string or identifier expression)".to_string(),
                });
            }
        };

        if let TokenKind::StringLit(s) = &tok.kind {
            let s = s.clone();
            self.advance();
            return Ok(s);
        }

        let mut parts = Vec::new();
        while let Some(t) = self.peek() {
            match &t.kind {
                TokenKind::Comma | TokenKind::RBrace | TokenKind::Eof => break,
                _ => {
                    if let Some(next) = self.peek_next() {
                        if next.kind == TokenKind::Colon && !parts.is_empty() {
                            break;
                        }
                    }
                    let adv = self.advance().unwrap();
                    parts.push(format!("{}", adv.kind));
                }
            }
        }

        if parts.is_empty() {
            return Err(ParseError::UnexpectedToken {
                expected: "value".to_string(),
                found: "empty".to_string(),
                span: tok.span,
            });
        }

        Ok(parts.join(""))
    }

    fn parse_key_value_map(&mut self) -> Result<HashMap<String, String>, ParseError> {
        self.expect(&TokenKind::LBrace)?;
        let mut map = HashMap::new();

        while let Some(tok) = self.peek() {
            if tok.kind == TokenKind::Eof {
                return Err(ParseError::UnexpectedEof {
                    expected: "'}'".to_string(),
                });
            }
            if tok.kind == TokenKind::RBrace {
                self.advance();
                break;
            }

            let (key, _) = self.expect_ident_or_string()?;
            self.expect(&TokenKind::Colon)?;
            let val = self.parse_map_value()?;
            map.insert(key, val);

            if let Some(next) = self.peek() {
                if next.kind == TokenKind::Comma {
                    self.advance();
                }
            }
        }

        Ok(map)
    }

    fn parse_expression_or_string(&mut self) -> Result<(String, Span), ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "expression or string".to_string(),
                });
            }
        };

        if let TokenKind::StringLit(s) = &tok.kind {
            let s = s.clone();
            let span = tok.span;
            self.advance();
            return Ok((s, span));
        }

        let start_span = tok.span;
        let mut expr_parts = Vec::new();

        while let Some(t) = self.peek() {
            match &t.kind {
                TokenKind::RBrace
                | TokenKind::Assert
                | TokenKind::Exec
                | TokenKind::Run
                | TokenKind::Git
                | TokenKind::Verify
                | TokenKind::Rollback
                | TokenKind::Retry
                | TokenKind::Step
                | TokenKind::Phase
                | TokenKind::Workflow
                | TokenKind::Sandbox
                | TokenKind::Eof => break,
                _ => {
                    let adv = self.advance().unwrap();
                    expr_parts.push(format!("{}", adv.kind));
                }
            }
        }

        if expr_parts.is_empty() {
            return Err(ParseError::UnexpectedToken {
                expected: "expression".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            });
        }

        let expr = expr_parts.join(" ");
        Ok((expr, start_span))
    }

    fn format_token_clean(tok: &Token) -> String {
        match &tok.kind {
            TokenKind::StringLit(s) => s.clone(),
            _ => format!("{}", tok.kind),
        }
    }

    fn format_tokens(tokens: &[&Token]) -> String {
        let mut out = String::new();
        for (i, tok) in tokens.iter().enumerate() {
            let s = Self::format_token_clean(tok);
            if i == 0 {
                out.push_str(&s);
            } else {
                let prev = &tokens[i - 1].kind;
                if tok.kind == TokenKind::LParen
                    || tok.kind == TokenKind::RParen
                    || prev == &TokenKind::LParen
                    || tok.kind == TokenKind::Dot
                    || prev == &TokenKind::Dot
                {
                    out.push_str(&s);
                } else {
                    out.push(' ');
                    out.push_str(&s);
                }
            }
        }
        out
    }

    fn parse_assert_invariant(&mut self) -> Result<Invariant, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "assertion expression or string".to_string(),
                });
            }
        };

        let start_span = tok.span;

        let mut tokens = Vec::new();
        while let Some(t) = self.peek() {
            match &t.kind {
                TokenKind::RBrace
                | TokenKind::Assert
                | TokenKind::Eof => break,
                _ => {
                    let adv = self.advance().unwrap();
                    tokens.push(adv);
                }
            }
        }

        if let Some(last) = tokens.last() {
            if last.kind == TokenKind::Semicolon || last.kind == TokenKind::Comma {
                tokens.pop();
            }
        }

        if tokens.is_empty() {
            return Err(ParseError::UnexpectedToken {
                expected: "assertion expression".to_string(),
                found: format!("{}", tok.kind),
                span: tok.span,
            });
        }

        let raw_expr = Self::format_tokens(&tokens);

        // Find binary comparison operator in tokens
        let op_idx = tokens.iter().position(|t| {
            matches!(
                t.kind,
                TokenKind::DoubleEqual
                    | TokenKind::NotEqual
                    | TokenKind::Lt
                    | TokenKind::LtEq
                    | TokenKind::Gt
                    | TokenKind::GtEq
            )
        });

        if let Some(idx) = op_idx {
            let subject = Self::format_tokens(&tokens[..idx]);
            let op = match &tokens[idx].kind {
                TokenKind::DoubleEqual => PredicateOp::Eq,
                TokenKind::NotEqual => PredicateOp::NotEq,
                TokenKind::Lt => PredicateOp::Lt,
                TokenKind::LtEq => PredicateOp::LtEq,
                TokenKind::Gt => PredicateOp::Gt,
                TokenKind::GtEq => PredicateOp::GtEq,
                _ => unreachable!(),
            };

            let rest = &tokens[idx + 1..];
            let when_idx = rest.iter().position(|t| t.kind == TokenKind::When);

            let (target, condition) = if let Some(w_idx) = when_idx {
                let tgt = Self::format_tokens(&rest[..w_idx]);
                let cond = Self::format_tokens(&rest[w_idx + 1..]);
                (tgt, Some(cond))
            } else {
                let tgt = Self::format_tokens(rest);
                (tgt, None)
            };

            let predicate = PredicateNode::new(
                subject,
                op,
                target,
                condition,
                raw_expr.clone(),
                start_span,
            );

            Ok(Invariant::new(raw_expr, start_span).with_predicate(predicate))
        } else {
            Ok(Invariant::new(raw_expr, start_span))
        }
    }

    fn parse_invariants_block(&mut self) -> Result<Vec<Invariant>, ParseError> {
        self.expect(&TokenKind::Invariants)?;
        self.expect(&TokenKind::LBrace)?;

        let mut invariants = Vec::new();

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                TokenKind::RBrace => {
                    self.advance();
                    break;
                }
                TokenKind::Assert => {
                    self.advance();
                    let inv = self.parse_assert_invariant()?;
                    invariants.push(inv);
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "'assert' rule or '}'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(invariants)
    }

    fn parse_temporal_horizon(&mut self) -> Result<TemporalHorizon, ParseError> {
        let tok = match self.peek() {
            Some(t) => t,
            None => {
                return Err(ParseError::UnexpectedEof {
                    expected: "temporal horizon (macro, meso, micro, nano)".to_string(),
                });
            }
        };

        let horizon = match &tok.kind {
            TokenKind::Macro => TemporalHorizon::Macro,
            TokenKind::Meso => TemporalHorizon::Meso,
            TokenKind::Micro => TemporalHorizon::Micro,
            TokenKind::Nano => TemporalHorizon::Nano,
            TokenKind::Ident(s) => match s.to_lowercase().as_str() {
                "macro" => TemporalHorizon::Macro,
                "meso" => TemporalHorizon::Meso,
                "micro" => TemporalHorizon::Micro,
                "nano" => TemporalHorizon::Nano,
                _ => {
                    return Err(ParseError::InvalidHorizon {
                        value: s.clone(),
                        span: tok.span,
                    });
                }
            },
            other => {
                return Err(ParseError::UnexpectedToken {
                    expected: "temporal horizon (macro, meso, micro, nano)".to_string(),
                    found: format!("{}", other),
                    span: tok.span,
                });
            }
        };

        self.advance();
        Ok(horizon)
    }

    fn parse_workflow(&mut self) -> Result<WorkflowNode, ParseError> {
        let wf_tok = self.expect(&TokenKind::Workflow)?;
        let (name, _) = self.expect_string()?;
        self.expect(&TokenKind::LBrace)?;

        let mut workflow = WorkflowNode::new(name, wf_tok.span);

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                TokenKind::RBrace => {
                    self.advance();
                    break;
                }
                TokenKind::Gear => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (gear, _) = self.expect_int()?;
                    workflow.gear = gear as u8;
                }
                TokenKind::Timeout => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (timeout, _) = self.expect_int()?;
                    workflow.timeout_seconds = timeout as u64;
                    if let Some(tok) = self.peek() {
                        if let TokenKind::Ident(unit) = &tok.kind {
                            if unit == "s" || unit == "sec" || unit == "seconds" {
                                self.advance();
                            }
                        }
                    }
                }
                TokenKind::Swarm => {
                    let swarm = self.parse_swarm_block()?;
                    workflow.swarms.push(swarm);
                }
                TokenKind::Phase => {
                    let phase = self.parse_phase()?;
                    workflow.phases.push(phase);
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "workflow attribute (gear, timeout, swarm, phase) or '}'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(workflow)
    }

    fn parse_phase(&mut self) -> Result<PhaseNode, ParseError> {
        let phase_tok = self.expect(&TokenKind::Phase)?;
        let (name, _) = self.expect_string()?;
        self.expect(&TokenKind::LBrace)?;

        let mut phase = PhaseNode::new(name, phase_tok.span);

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                TokenKind::RBrace => {
                    self.advance();
                    break;
                }
                TokenKind::Horizon => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    phase.horizon = self.parse_temporal_horizon()?;
                }
                TokenKind::Concurrency => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (concurrency, _) = self.expect_int()?;
                    phase.concurrency = concurrency as u32;
                }
                TokenKind::Wave => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (wave_val, _) = self.expect_int()?;
                    phase.wave = Some(wave_val as u32);
                }
                TokenKind::Domain => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (dom, _) = self.expect_string()?;
                    phase.domain = Some(dom);
                }
                TokenKind::DependsOn => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    phase.depends_on = self.parse_string_array()?;
                }
                TokenKind::Step => {
                    let step = self.parse_step()?;
                    phase.steps.push(step);
                }
                TokenKind::Sandbox
                | TokenKind::Isolation
                | TokenKind::Cow
                | TokenKind::Network
                | TokenKind::Image
                | TokenKind::Memory
                | TokenKind::Cpus
                | TokenKind::Resources => {
                    let kind = tok.kind.clone();
                    self.apply_sandbox_attribute(&mut phase.sandbox, &kind, tok.span)?;
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "phase attribute (horizon, concurrency, wave, domain, depends_on, sandbox, isolation, step) or '}'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(phase)
    }

    fn parse_step(&mut self) -> Result<StepNode, ParseError> {
        let step_tok = self.expect(&TokenKind::Step)?;
        let (name, _) = self.expect_string()?;
        self.expect(&TokenKind::LBrace)?;

        let mut step = StepNode::new(name, step_tok.span);

        while let Some(tok) = self.peek() {
            match &tok.kind {
                TokenKind::Eof => {
                    return Err(ParseError::UnexpectedEof {
                        expected: "'}'".to_string(),
                    });
                }
                TokenKind::RBrace => {
                    self.advance();
                    break;
                }
                TokenKind::Horizon => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    step.horizon = self.parse_temporal_horizon()?;
                }
                TokenKind::Exec => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (cmd, _) = self.expect_string()?;
                    step.operations.push(StepOp::Exec(cmd));
                }
                TokenKind::Run => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (cmd, _) = self.expect_string()?;
                    step.operations.push(StepOp::Run(cmd));
                }
                TokenKind::Git => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (cmd, _) = self.parse_expression_or_string()?;
                    step.operations.push(StepOp::Git(cmd));
                }
                TokenKind::Verify => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (expr, _) = self.parse_expression_or_string()?;
                    step.operations.push(StepOp::Verify(expr));
                }
                TokenKind::Assert => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (expr, _) = self.parse_expression_or_string()?;
                    step.operations.push(StepOp::Assert(expr));
                }
                TokenKind::Rollback => {
                    self.advance();
                    if self.peek_kind() == Some(&TokenKind::Colon) {
                        self.advance();
                    }
                    let (cmd, _) = self.expect_string()?;
                    step.operations.push(StepOp::Rollback(cmd));
                }
                TokenKind::Retry => {
                    self.advance();
                    self.expect(&TokenKind::LBrace)?;
                    let mut max_retries = 3;
                    let mut backoff = None;

                    while let Some(r_tok) = self.peek() {
                        if r_tok.kind == TokenKind::Eof {
                            return Err(ParseError::UnexpectedEof {
                                expected: "'}'".to_string(),
                            });
                        }
                        if r_tok.kind == TokenKind::RBrace {
                            self.advance();
                            break;
                        }
                        let (key, _) = self.expect_ident_or_string()?;
                        self.expect(&TokenKind::Colon)?;
                        let (val, _) = self.expect_int()?;
                        match key.as_str() {
                            "max" => max_retries = val as u32,
                            "backoff" => backoff = Some(val as u64),
                            _ => {}
                        }
                    }
                    step.operations.push(StepOp::Retry {
                        max: max_retries,
                        backoff_seconds: backoff,
                    });
                }
                TokenKind::DependsOn => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    step.depends_on = self.parse_string_array()?;
                }
                TokenKind::Swarm => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (sw, _) = self.expect_ident_or_string()?;
                    step.swarm = Some(sw);
                }
                TokenKind::Prompt => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    let (pr, _) = self.expect_string()?;
                    step.prompt = Some(pr);
                }
                TokenKind::Inputs => {
                    self.advance();
                    step.inputs = self.parse_key_value_map()?;
                }
                TokenKind::Outputs => {
                    self.advance();
                    step.outputs = self.parse_key_value_map()?;
                }
                TokenKind::Artifacts => {
                    self.advance();
                    self.expect(&TokenKind::Colon)?;
                    step.artifacts = self.parse_string_array()?;
                }
                TokenKind::Sandbox
                | TokenKind::Isolation
                | TokenKind::Cow
                | TokenKind::Network
                | TokenKind::Image
                | TokenKind::Memory
                | TokenKind::Cpus
                | TokenKind::Resources => {
                    let kind = tok.kind.clone();
                    self.apply_sandbox_attribute(&mut step.sandbox, &kind, tok.span)?;
                }
                other => {
                    return Err(ParseError::UnexpectedToken {
                        expected: "step attribute (exec, run, git, verify, assert, retry, rollback, depends_on, swarm, prompt, inputs, outputs, artifacts, sandbox, isolation) or '}'".to_string(),
                        found: format!("{}", other),
                        span: tok.span,
                    });
                }
            }
        }

        Ok(step)
    }
}
