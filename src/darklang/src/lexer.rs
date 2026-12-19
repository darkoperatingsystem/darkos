//! High-throughput lexical analyzer for DarkLang source code.

use crate::token::{Span, Token, TokenKind};
use std::str::Chars;
use thiserror::Error;

#[derive(Debug, Error, PartialEq, Eq, Clone)]
pub enum LexError {
    #[error("Unterminated string literal at line {line}, col {column}")]
    UnterminatedString { line: usize, column: usize },

    #[error("Invalid escape sequence '\\{ch}' at line {line}, col {column}")]
    InvalidEscape { ch: char, line: usize, column: usize },

    #[error("Unexpected character '{ch}' at line {line}, col {column}")]
    UnexpectedCharacter { ch: char, line: usize, column: usize },
}

pub struct Lexer<'a> {
    input: &'a str,
    chars: Chars<'a>,
    line: usize,
    column: usize,
    offset: usize,
}

impl<'a> Lexer<'a> {
    pub fn new(input: &'a str) -> Self {
        Self {
            input,
            chars: input.chars(),
            line: 1,
            column: 1,
            offset: 0,
        }
    }

    pub fn source(&self) -> &'a str {
        self.input
    }

    pub fn tokenize(input: &'a str) -> Result<Vec<Token>, LexError> {
        let mut lexer = Self::new(input);
        let mut tokens = Vec::new();

        loop {
            let token = lexer.next_token()?;
            let is_eof = matches!(token.kind, TokenKind::Eof);
            tokens.push(token);
            if is_eof {
                break;
            }
        }

        Ok(tokens)
    }

    fn peek(&self) -> Option<char> {
        self.chars.clone().next()
    }

    fn peek_next(&self) -> Option<char> {
        let mut clone = self.chars.clone();
        clone.next();
        clone.next()
    }

    fn advance(&mut self) -> Option<char> {
        let ch = self.chars.next()?;
        self.offset += ch.len_utf8();
        if ch == '\n' {
            self.line += 1;
            self.column = 1;
        } else {
            self.column += 1;
        }
        Some(ch)
    }

    fn current_span(&self, start_line: usize, start_col: usize, start_offset: usize) -> Span {
        Span::new(start_line, start_col, start_offset, self.offset - start_offset)
    }

    fn skip_whitespace_and_comments(&mut self) {
        while let Some(ch) = self.peek() {
            if ch.is_whitespace() {
                self.advance();
            } else if ch == '#' || (ch == '/' && self.peek_next() == Some('/')) {
                // Line comment
                while let Some(c) = self.advance() {
                    if c == '\n' {
                        break;
                    }
                }
            } else {
                break;
            }
        }
    }

    pub fn next_token(&mut self) -> Result<Token, LexError> {
        self.skip_whitespace_and_comments();

        let start_line = self.line;
        let start_col = self.column;
        let start_offset = self.offset;

        let ch = match self.advance() {
            Some(c) => c,
            None => {
                return Ok(Token::new(
                    TokenKind::Eof,
                    Span::new(start_line, start_col, start_offset, 0),
                ));
            }
        };

        let kind = match ch {
            '{' => TokenKind::LBrace,
            '}' => TokenKind::RBrace,
            '(' => TokenKind::LParen,
            ')' => TokenKind::RParen,
            '[' => TokenKind::LBracket,
            ']' => TokenKind::RBracket,
            ':' => TokenKind::Colon,
            ';' => TokenKind::Semicolon,
            ',' => TokenKind::Comma,
            '.' => TokenKind::Dot,
            '+' => TokenKind::Plus,
            '*' => TokenKind::Star,
            '/' => TokenKind::Slash,

            '-' => {
                if self.peek() == Some('>') {
                    self.advance();
                    TokenKind::Arrow
                } else if self.peek().is_some_and(|c| c == '-' || c.is_alphabetic()) {
                    self.read_identifier('-')
                } else {
                    TokenKind::Minus
                }
            }
            '=' => {
                if self.peek() == Some('=') {
                    self.advance();
                    TokenKind::DoubleEqual
                } else if self.peek() == Some('>') {
                    self.advance();
                    TokenKind::FatArrow
                } else {
                    TokenKind::Equal
                }
            }
            '!' => {
                if self.peek() == Some('=') {
                    self.advance();
                    TokenKind::NotEqual
                } else {
                    return Err(LexError::UnexpectedCharacter {
                        ch: '!',
                        line: start_line,
                        column: start_col,
                    });
                }
            }
            '<' => {
                if self.peek() == Some('=') {
                    self.advance();
                    TokenKind::LtEq
                } else {
                    TokenKind::Lt
                }
            }
            '>' => {
                if self.peek() == Some('=') {
                    self.advance();
                    TokenKind::GtEq
                } else {
                    TokenKind::Gt
                }
            }

            '"' => self.read_string(start_line, start_col)?,

            c if c.is_ascii_digit() => self.read_number(c)?,

            c if c.is_alphabetic() || c == '_' => self.read_identifier(c),

            unknown => {
                return Err(LexError::UnexpectedCharacter {
                    ch: unknown,
                    line: start_line,
                    column: start_col,
                });
            }
        };

        let span = self.current_span(start_line, start_col, start_offset);
        Ok(Token::new(kind, span))
    }

    fn read_string(&mut self, start_line: usize, start_col: usize) -> Result<TokenKind, LexError> {
        let mut content = String::new();

        while let Some(ch) = self.advance() {
            match ch {
                '"' => return Ok(TokenKind::StringLit(content)),
                '\\' => {
                    let esc = match self.advance() {
                        Some(e) => e,
                        None => {
                            return Err(LexError::UnterminatedString {
                                line: start_line,
                                column: start_col,
                            });
                        }
                    };
                    match esc {
                        '"' => content.push('"'),
                        '\\' => content.push('\\'),
                        'n' => content.push('\n'),
                        't' => content.push('\t'),
                        'r' => content.push('\r'),
                        other => {
                            return Err(LexError::InvalidEscape {
                                ch: other,
                                line: self.line,
                                column: self.column,
                            });
                        }
                    }
                }
                c => content.push(c),
            }
        }

        Err(LexError::UnterminatedString {
            line: start_line,
            column: start_col,
        })
    }

    fn read_number(&mut self, first_char: char) -> Result<TokenKind, LexError> {
        let mut num_str = String::from(first_char);
        let mut is_float = false;

        while let Some(ch) = self.peek() {
            if ch.is_ascii_digit() {
                num_str.push(self.advance().unwrap());
            } else if ch == '.' && !is_float && self.peek_next().is_some_and(|c| c.is_ascii_digit()) {
                is_float = true;
                num_str.push(self.advance().unwrap());
            } else {
                break;
            }
        }

        if is_float {
            let val: f64 = num_str.parse().unwrap_or(0.0);
            Ok(TokenKind::FloatLit(val))
        } else {
            let val: i64 = num_str.parse().unwrap_or(0);
            Ok(TokenKind::IntLit(val))
        }
    }

    fn read_identifier(&mut self, first_char: char) -> TokenKind {
        let mut ident = String::from(first_char);

        while let Some(ch) = self.peek() {
            if ch.is_alphanumeric() || ch == '_' || ch == '-' {
                ident.push(self.advance().unwrap());
            } else {
                break;
            }
        }

        match ident.as_str() {
            "intent" => TokenKind::Intent,
            "workflow" => TokenKind::Workflow,
            "phase" => TokenKind::Phase,
            "step" => TokenKind::Step,
            "target" => TokenKind::Target,
            "targets" => TokenKind::Targets,
            "invariants" => TokenKind::Invariants,
            "epoch" => TokenKind::Epoch,
            "horizon" => TokenKind::Horizon,
            "tier" => TokenKind::Tier,
            "author" => TokenKind::Author,
            "gear" => TokenKind::Gear,
            "timeout" => TokenKind::Timeout,
            "concurrency" => TokenKind::Concurrency,
            "domain" => TokenKind::Domain,
            "repos" => TokenKind::Repos,
            "wave" => TokenKind::Wave,
            "depends_on" => TokenKind::DependsOn,
            "swarm" => TokenKind::Swarm,
            "workers" => TokenKind::Workers,
            "models" => TokenKind::Models,
            "strategy" => TokenKind::Strategy,
            "preemption" => TokenKind::Preemption,
            "prompt" => TokenKind::Prompt,
            "inputs" => TokenKind::Inputs,
            "outputs" => TokenKind::Outputs,
            "artifacts" => TokenKind::Artifacts,
            "isolation" => TokenKind::Isolation,
            "sandbox" => TokenKind::Sandbox,
            "cow" => TokenKind::Cow,
            "network" => TokenKind::Network,
            "image" => TokenKind::Image,
            "memory" => TokenKind::Memory,
            "cpus" => TokenKind::Cpus,
            "resources" => TokenKind::Resources,
            "cvm" => TokenKind::Cvm,
            "kvm" => TokenKind::Kvm,
            "host" => TokenKind::Host,
            "offline" => TokenKind::Offline,
            "online" => TokenKind::Online,
            "bridge" => TokenKind::Bridge,
            "when" => TokenKind::When,
            "exec" => TokenKind::Exec,
            "run" => TokenKind::Run,
            "git" => TokenKind::Git,
            "verify" => TokenKind::Verify,
            "assert" => TokenKind::Assert,
            "retry" => TokenKind::Retry,
            "rollback" => TokenKind::Rollback,
            "on_failure" => TokenKind::OnFailure,
            "macro" => TokenKind::Macro,
            "meso" => TokenKind::Meso,
            "micro" => TokenKind::Micro,
            "nano" => TokenKind::Nano,
            "true" => TokenKind::BoolLit(true),
            "false" => TokenKind::BoolLit(false),
            _ => TokenKind::Ident(ident),
        }
    }
}
