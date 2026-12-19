//! Source-Annotated Diagnostic Formatter for DarkLang Compiler.
//! Provides ANSI-colored, line/column underlined error reporting (Standard 32).

use crate::parser::ParseError;
use crate::solver::{DiagnosticSeverity, SolverDiagnostic};
use crate::token::Span;
use std::env;

/// Formats compiler diagnostics with source line snippets and ANSI styling.
pub struct DiagnosticFormatter;

impl DiagnosticFormatter {
    /// Returns true if ANSI colors should be enabled (checks NO_COLOR env var).
    pub fn colors_enabled() -> bool {
        env::var("NO_COLOR").is_err()
    }

    /// Renders a solver diagnostic with line snippet and underline pointer.
    pub fn format_solver_diagnostic(source: &str, file_name: &str, diag: &SolverDiagnostic) -> String {
        let use_color = Self::colors_enabled();
        let (bold, reset, cyan, yellow, red, dim) = if use_color {
            (
                "\x1b[1m",
                "\x1b[0m",
                "\x1b[36m",
                "\x1b[33m",
                "\x1b[31m",
                "\x1b[2m",
            )
        } else {
            ("", "", "", "", "", "")
        };

        let (sev_str, sev_color) = match diag.severity {
            DiagnosticSeverity::Fatal => ("error", red),
            DiagnosticSeverity::Warning => ("warning", yellow),
            DiagnosticSeverity::Info => ("info", cyan),
        };

        let mut out = String::new();
        out.push_str(&format!(
            "{}{}[{}] {}{}: {}{}\n",
            bold, sev_color, diag.code, sev_str, reset, bold, diag.message
        ));
        out.push_str(&format!(
            "  {}--> {}:{}:{}{}\n",
            cyan, file_name, diag.span.line, diag.span.column, reset
        ));

        let snippet = Self::render_snippet(source, diag.span, sev_color, bold, reset, dim);
        out.push_str(&snippet);

        if let Some(ref sug) = diag.suggestion {
            out.push_str(&format!(
                "  {} = help: {}{}\n",
                cyan, sug, reset
            ));
        }

        out
    }

    /// Renders a parser error with line snippet and underline pointer.
    pub fn format_parse_error(source: &str, file_name: &str, err: &ParseError) -> String {
        let use_color = Self::colors_enabled();
        let (bold, reset, cyan, red, dim) = if use_color {
            ("\x1b[1m", "\x1b[0m", "\x1b[36m", "\x1b[31m", "\x1b[2m")
        } else {
            ("", "", "", "", "")
        };

        let span = match err {
            ParseError::UnexpectedToken { span, .. } => *span,
            ParseError::InvalidHorizon { span, .. } => *span,
            ParseError::Custom { span, .. } => *span,
            ParseError::UnexpectedEof { .. } => Span::default(),
        };

        let mut out = String::new();
        out.push_str(&format!(
            "{}{}error[SYNTAX]{}: {}{}\n",
            bold, red, reset, bold, err
        ));

        if span.line > 0 {
            out.push_str(&format!(
                "  {}--> {}:{}:{}{}\n",
                cyan, file_name, span.line, span.column, reset
            ));
            let snippet = Self::render_snippet(source, span, red, bold, reset, dim);
            out.push_str(&snippet);
        }

        out
    }

    fn render_snippet(
        source: &str,
        span: Span,
        sev_color: &str,
        bold: &str,
        reset: &str,
        dim: &str,
    ) -> String {
        let mut out = String::new();
        if span.line == 0 {
            return out;
        }

        let lines: Vec<&str> = source.lines().collect();
        let line_idx = span.line.saturating_sub(1);
        if line_idx < lines.len() {
            let line_content = lines[line_idx];
            let line_num_str = format!("{}", span.line);
            let pad_width = line_num_str.len().max(3);

            out.push_str(&format!(
                "{}{:width$} |{} {}\n",
                dim,
                "",
                reset,
                dim,
                width = pad_width
            ));
            out.push_str(&format!(
                "{}{:>width$} |{} {}\n",
                dim,
                line_num_str,
                reset,
                line_content,
                width = pad_width
            ));

            let col_offset = span.column.saturating_sub(1);
            let underline_len = span.length.max(1);
            let underline: String = "^".repeat(underline_len);

            out.push_str(&format!(
                "{}{:width$} |{} {}{}{}{}{}\n",
                dim,
                "",
                reset,
                " ".repeat(col_offset),
                bold,
                sev_color,
                underline,
                reset,
                width = pad_width
            ));
        }

        out
    }
}
