use darklang_core::lexer::{LexError, Lexer};
use darklang_core::token::TokenKind;

#[test]
fn test_tokenize_delimiters_and_operators() {
    let source = "{ } ( ) [ ] : ; , . -> => = == != < <= > >= + - * /";
    let tokens = Lexer::tokenize(source).expect("Tokenization failed");
    let kinds: Vec<TokenKind> = tokens.into_iter().map(|t| t.kind).collect();

    assert_eq!(
        kinds,
        vec![
            TokenKind::LBrace,
            TokenKind::RBrace,
            TokenKind::LParen,
            TokenKind::RParen,
            TokenKind::LBracket,
            TokenKind::RBracket,
            TokenKind::Colon,
            TokenKind::Semicolon,
            TokenKind::Comma,
            TokenKind::Dot,
            TokenKind::Arrow,
            TokenKind::FatArrow,
            TokenKind::Equal,
            TokenKind::DoubleEqual,
            TokenKind::NotEqual,
            TokenKind::Lt,
            TokenKind::LtEq,
            TokenKind::Gt,
            TokenKind::GtEq,
            TokenKind::Plus,
            TokenKind::Minus,
            TokenKind::Star,
            TokenKind::Slash,
            TokenKind::Eof,
        ]
    );
}

#[test]
fn test_tokenize_keywords() {
    let source = "intent workflow phase step target invariants epoch horizon tier author gear timeout concurrency exec run git verify assert retry rollback on_failure macro meso micro nano";
    let tokens = Lexer::tokenize(source).expect("Tokenization failed");
    let kinds: Vec<TokenKind> = tokens.into_iter().map(|t| t.kind).collect();

    assert_eq!(
        kinds,
        vec![
            TokenKind::Intent,
            TokenKind::Workflow,
            TokenKind::Phase,
            TokenKind::Step,
            TokenKind::Target,
            TokenKind::Invariants,
            TokenKind::Epoch,
            TokenKind::Horizon,
            TokenKind::Tier,
            TokenKind::Author,
            TokenKind::Gear,
            TokenKind::Timeout,
            TokenKind::Concurrency,
            TokenKind::Exec,
            TokenKind::Run,
            TokenKind::Git,
            TokenKind::Verify,
            TokenKind::Assert,
            TokenKind::Retry,
            TokenKind::Rollback,
            TokenKind::OnFailure,
            TokenKind::Macro,
            TokenKind::Meso,
            TokenKind::Micro,
            TokenKind::Nano,
            TokenKind::Eof,
        ]
    );
}

#[test]
fn test_tokenize_literals() {
    let source = r#"123 45.67 "hello world" "escaped \"quote\" \n\t" true false my_identifier repo-name"#;
    let tokens = Lexer::tokenize(source).expect("Tokenization failed");
    let kinds: Vec<TokenKind> = tokens.into_iter().map(|t| t.kind).collect();

    assert_eq!(
        kinds,
        vec![
            TokenKind::IntLit(123),
            TokenKind::FloatLit(45.67),
            TokenKind::StringLit("hello world".to_string()),
            TokenKind::StringLit("escaped \"quote\" \n\t".to_string()),
            TokenKind::BoolLit(true),
            TokenKind::BoolLit(false),
            TokenKind::Ident("my_identifier".to_string()),
            TokenKind::Ident("repo-name".to_string()),
            TokenKind::Eof,
        ]
    );
}

#[test]
fn test_comments_and_whitespace() {
    let source = r#"
        # Shell-style line comment
        intent "my_intent" { // C-style line comment
            tier: 50
        }
    "#;
    let tokens = Lexer::tokenize(source).expect("Tokenization failed");
    let kinds: Vec<TokenKind> = tokens.into_iter().map(|t| t.kind).collect();

    assert_eq!(
        kinds,
        vec![
            TokenKind::Intent,
            TokenKind::StringLit("my_intent".to_string()),
            TokenKind::LBrace,
            TokenKind::Tier,
            TokenKind::Colon,
            TokenKind::IntLit(50),
            TokenKind::RBrace,
            TokenKind::Eof,
        ]
    );
}

#[test]
fn test_spans_and_positions() {
    let source = "intent \"test\"\nphase \"p1\"";
    let tokens = Lexer::tokenize(source).expect("Tokenization failed");

    // "intent" line 1, col 1
    assert_eq!(tokens[0].span.line, 1);
    assert_eq!(tokens[0].span.column, 1);
    assert_eq!(tokens[0].span.length, 6);

    // "\"test\"" line 1, col 8
    assert_eq!(tokens[1].span.line, 1);
    assert_eq!(tokens[1].span.column, 8);

    // "phase" line 2, col 1
    assert_eq!(tokens[2].span.line, 2);
    assert_eq!(tokens[2].span.column, 1);
}

#[test]
fn test_realistic_manifest_tokenization() {
    let source = r#"
    intent "Autonomous Poset Wave Dispatcher" {
        epoch: "2026-Q3"
        horizon: meso
        tier: 50
        author: "Dark Software Factory Swarm"
        target {
            repository: "darkos://software-engineering/factory_instructions"
            branch: "main"
        }
        invariants {
            assert "complexity <= 250"
            assert "test_coverage >= 0.90"
        }
    }

    workflow "Feature Synthesis" {
        gear: 3
        timeout: 3600
        phase "Wave Execution" {
            horizon: micro
            concurrency: 4
            step "Dispatch Tests" {
                horizon: nano
                run "darkos dispatch run test --dry-run"
                verify "exit_code == 0"
            }
        }
    }
    "#;

    let tokens = Lexer::tokenize(source).expect("Failed to tokenize realistic manifest");
    assert!(tokens.len() > 30);
    assert_eq!(tokens.last().unwrap().kind, TokenKind::Eof);
}

#[test]
fn test_lexer_errors() {
    // Unterminated string
    let err = Lexer::tokenize(r#"intent "unclosed string"#).unwrap_err();
    assert!(matches!(err, LexError::UnterminatedString { .. }));

    // Unexpected character
    let err = Lexer::tokenize("intent $invalid").unwrap_err();
    assert!(matches!(err, LexError::UnexpectedCharacter { ch: '$', .. }));
}
