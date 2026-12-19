#!/usr/bin/env python3
# sensitive-ignore-file: this detector's source and self-test fixtures contain the patterns it detects
"""Scan a git repository (tracked files and, optionally, full history) for content that
should not ship in a public release.

Stdlib only. Read-only: it never writes inside the repo and never prints a secret value.
Every finding shows ``path:line``, the rule id and a redacted hint (type, prefix and length,
or the path with the user name replaced by ``<user>``).

Categories
  secret   keys, tokens, credentials, private-key blocks, URLs with embedded passwords
  path     absolute home paths (/home/<user>, /Users/<user>, C:\\Users\\<user>)
  host     private IPs, mDNS/.internal/.lan names, ssh user@host targets
  identity e-mail addresses, private repo/org references, internal ticket systems
  egress   analytics/crash/telemetry vendors, remote assets loaded by HTML
  file     files that should not ship (env files, key files, logs, databases, archives,
           oversized files, symlinks that leave the repo, transcripts)
  term     caller-supplied private terms (build-host names, private repo names, mount points)

Severity: critical > high > medium > low > info. Default gate: exit 1 on any finding at
``--min-severity`` (default low) or above that is not allowlisted. ``info`` is only shown
with ``--include-info`` and never fails the run.

Usage
  scan_sensitive.py                         # tracked files of the repo containing this script
  scan_sensitive.py --history               # also scan every commit on every ref
  scan_sensitive.py --json > report.json
  scan_sensitive.py --term 'my-build-host' --term-file /secure/private-terms.txt
  scan_sensitive.py --allowlist .sensitive-allowlist
  scan_sensitive.py --emit-allowlist        # print allowlist lines for the current findings

Private terms (build-host names, private repository names, mount points) must not be
committed, so they are supplied at run time: ``--term REGEX[=severity]`` (repeatable),
``--term-file FILE`` (one ``REGEX[=severity]`` per line, ``#`` comments), or the
``SENSITIVE_SCAN_TERMS_FILE`` environment variable. Matches are reported as
``<private-term>`` without echoing the text.

Allowlist file (default: ``.sensitive-allowlist`` at the repo root when present), one entry
per line, ``#`` starts a comment (put the reason there)::

    RULE_GLOB   PATH_GLOB   [--match REGEX]   [--line N]
    P001        docs/CHANGELOG.md
    S*          test/**
    E-MAIL      LICENSE     --match 'author@'

Globs use fnmatch (``*`` crosses ``/``). Inline suppression: put ``sensitive-ignore`` on the
line (any comment syntax); ``sensitive-ignore-file`` in the first 5 lines skips the file.

Exit codes: 0 clean, 1 findings, 2 usage or environment error.
"""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import math
import os
import re
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, NoReturn, Optional

SEVERITIES = ("info", "low", "medium", "high", "critical")
SEV_RANK = {s: i for i, s in enumerate(SEVERITIES)}

MAX_TEXT_BYTES = 8 * 1024 * 1024
MAX_LINE_CHARS = 20000
DEFAULT_MAX_FILE_BYTES = 512 * 1024
FIXTURE_PATH_RE = re.compile(r"(^|/)(tests?|fixtures?|__tests__|testdata)(/|$)|(^|/)test_[^/]*$|_test\.[a-z]+$")
TEXT_SKIP_SUFFIXES = {".lock"}  # lockfiles are scanned for secrets only (see _scan_text)
FIXTURE_ENTROPY_FLOOR = 4.3  # bits/char; real random tokens are >= ~4.5, hand-typed fixtures are lower
BASE64_LINE = re.compile(r"^[A-Za-z0-9+/=]{40,}$")

PLACEHOLDER_HINTS = (
    "example", "dummy", "fake", "sample", "placeholder", "changeme", "your_", "your-", "<", "xxxx",
    "test", "redacted", "0000000000", "1234567890", "abcdef", "abcdefghij", "mock", "foo", "bar",
    "secret-key", "super_secret", "eyjhbgcioijiuzi1niisinr5cci6ikpxvcj9", "notasecret", "not-a-secret", "iosfodnn7",
)
PLACEHOLDER_USERS = {
    "user", "username", "you", "yourname", "your-name", "name", "runner", "ubuntu", "vagrant", "node",
    "alice", "bob", "carol", "dev", "developer", "foo", "me", "someone", "example", "test", "testuser",
    "build", "app", "admin", "<user>", "$user", "${user}", "root", "nonroot", "docker", "git", "agent",
    "darkos", "factory", "...", "…", "x", "xxx", "home", "path", "dir", "folder", "project",
}
EMAIL_ALLOW_DOMAINS = (
    "example.com", "example.org", "example.net", "localhost", "users.noreply.github.com",
    "noreply.github.com", "anthropic.com", "invalid", "test", "test.com", "domain.com", "email.com",
    "yourdomain.com", "your-domain.com", "company.com", "acme.com", "foo.com", "bar.com",
)
EMAIL_ALLOW_LOCALPARTS = {"noreply", "no-reply", "git", "security", "support", "info", "hello", "contact"}


# --------------------------------------------------------------------------------------
# data model
# --------------------------------------------------------------------------------------
@dataclass(frozen=True)
class Rule:
    id: str
    severity: str
    category: str
    description: str
    pattern: re.Pattern[str]
    redact: str = "prefix"  # prefix | path | email | term | none
    check: Optional[Callable[[re.Match[str], list[str], int], Optional[str]]] = None
    fixture_downgrade: bool = True  # placeholder-looking hits under tests/ become info


@dataclass
class Finding:
    rule: str
    severity: str
    category: str
    path: str
    line: int
    hint: str
    description: str
    fingerprint: str
    source: str = "worktree"  # worktree | history
    commit: str = ""
    commits: int = 0
    extra: dict[str, object] = field(default_factory=dict)

    def key(self) -> tuple[str, str, int, str]:
        return (self.rule, self.path, self.line, self.fingerprint)

    def as_dict(self) -> dict[str, object]:
        d: dict[str, object] = {
            "rule": self.rule, "severity": self.severity, "category": self.category,
            "path": self.path, "line": self.line, "hint": self.hint,
            "description": self.description, "fingerprint": self.fingerprint, "source": self.source,
        }
        if self.commit:
            d["first_commit"] = self.commit
            d["commits"] = self.commits
        d.update(self.extra)
        return d


# --------------------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------------------
def die(msg: str) -> "NoReturn":
    print(f"scan_sensitive: {msg}", file=sys.stderr)
    sys.exit(2)


def shannon(s: str) -> float:
    if not s:
        return 0.0
    counts: dict[str, int] = {}
    for ch in s:
        counts[ch] = counts.get(ch, 0) + 1
    n = len(s)
    return -sum((c / n) * math.log2(c / n) for c in counts.values())


def _body(value: str) -> str:
    """Strip a leading ``type-`` / ``type_`` prefix (sk-live-, ghp_, ...) before measuring entropy."""
    return re.sub(r"^[A-Za-z]{2,10}(?:[-_][A-Za-z]{2,6})*[-_]", "", value)


def looks_placeholder(value: str) -> bool:
    low = value.lower()
    if any(h in low for h in PLACEHOLDER_HINTS):
        return True
    body = re.sub(r"^[A-Za-z]{2,5}[_-]", "", value)
    if len(set(body)) <= 4:
        return True
    return shannon(body) < 3.0


def fingerprint(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:12]


def redact(rule: Rule, m: re.Match[str]) -> str:
    text = m.group(0)
    if rule.redact == "path":
        return re.sub(r"(/home/|/Users/|(?i:[A-Z]:\\+Users\\+))[^/\\\s'\"`)\]>,;:]+", r"\1<user>", text)[:120]
    if rule.redact == "email":
        return "***@" + text.split("@", 1)[1][:60]
    if rule.redact == "term":
        return "<private-term>"
    if rule.redact == "none":
        return text[:80]
    # prefix: type hint only, never the value
    return f"{text[:4]}…[{len(text)} chars]"


def _check_private_key(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    """Real key block: base64 body follows. Docs/fixtures with 'MIIE...' stay info."""
    for nxt in lines[idx + 1: idx + 4]:
        s = nxt.strip().strip("\"'\\n")
        if BASE64_LINE.match(s):
            return "critical"
    return "info"


def _check_secret_assign(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    value = m.group("v")
    if value.startswith(("$", "{", "<", "%")) or value.lower() in ("none", "null", "true", "false"):
        return "info"
    if re.fullmatch(r"[A-Z0-9_]+", value) and "_" in value:  # ENV_VAR_NAME constant
        return "info"
    if re.search(r"[\s(){}\[\]]", value) or value.endswith((".get", "()")):
        return "info"
    return None


def _check_path_user(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    user = m.group("user").strip(".,:;").lower()
    if not user or user in PLACEHOLDER_USERS or user.startswith(("<", "$", "{", "%")) or user.endswith((">", "}")):
        return "info"
    return None


def _check_email(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    addr = m.group(0).lower()
    local, domain = addr.split("@", 1)
    if local in EMAIL_ALLOW_LOCALPARTS and False:
        return "info"
    if any(domain == d or domain.endswith("." + d) for d in EMAIL_ALLOW_DOMAINS):
        return "info"
    if domain.rsplit(".", 1)[-1] in {"py", "rs", "md", "json", "yaml", "yml", "txt", "toml", "sh", "tex", "ttl"}:
        return "info"  # a@b.py style false positives (decorators, matmul, file refs)
    if local.startswith("git") and domain.startswith(("github.", "gitlab.")):
        return "info"
    return None


def _check_ip(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    ip = m.group(0)
    if ip.startswith(("10.0.0.", "10.1.2.", "192.168.1.", "192.168.0.", "10.0.1.")):
        return "low"  # classic documentation-style addresses
    return None


def _check_local_host(m: re.Match[str], lines: list[str], idx: int) -> Optional[str]:
    name = m.group(0).lower()
    if re.fullmatch(r"v\d\.local", name):  # PASETO version prefix, not a host
        return "info"
    if name in {"env.local", "next.config.local", "settings.local", "config.local", "application.local",
                "docker-compose.local", "values.local", "local.local"}:
        return "info"
    return None


# --------------------------------------------------------------------------------------
# rule table
# --------------------------------------------------------------------------------------
def _r(i: str, sev: str, cat: str, desc: str, pat: str, **kw) -> Rule:
    flags = re.IGNORECASE if kw.pop("ic", False) else 0
    return Rule(i, sev, cat, desc, re.compile(pat, flags), **kw)


_BEGIN = "-----" + "BEGIN "  # split so this file does not match its own rule
LINE_RULES: list[Rule] = [
    # --- secrets
    _r("S001", "critical", "secret", "private key block", _BEGIN + r"(?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----",
       redact="none", check=_check_private_key),
    _r("S002", "critical", "secret", "AWS access key id", r"\b(?:AKIA|ASIA|AGPA|AIDA|AROA|ANPA)[0-9A-Z]{16}\b"),
    _r("S003", "critical", "secret", "GitHub token", r"\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})\b"),
    _r("S004", "critical", "secret", "Slack token or webhook",
       r"\bxox[abposr]-[A-Za-z0-9-]{10,}|hooks\.slack\.com/services/T[A-Z0-9]+/B[A-Z0-9]+/[A-Za-z0-9]+"),
    _r("S005", "critical", "secret", "LLM/API provider key (sk-...)", r"\bsk-(?:ant-|proj-|live-|or-v1-)?[A-Za-z0-9_-]{20,}"),
    _r("S006", "critical", "secret", "Google API key", r"\bAIza[0-9A-Za-z_-]{35}\b"),
    _r("S007", "critical", "secret", "Hugging Face token", r"\bhf_[A-Za-z0-9]{30,}\b"),
    _r("S008", "critical", "secret", "GitLab / PyPI / npm / Stripe style token",
       r"\b(?:glpat-[A-Za-z0-9_-]{20,}|pypi-AgEIcHlwaS5vcmc[A-Za-z0-9_-]{20,}|npm_[A-Za-z0-9]{36}|[sr]k_live_[A-Za-z0-9]{20,}|SG\.[A-Za-z0-9_-]{16,}\.[A-Za-z0-9_-]{16,})"),
    _r("S009", "high", "secret", "JSON Web Token",
       r"\beyJ[A-Za-z0-9_-]{10,}\.eyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"),
    _r("S010", "high", "secret", "credential assigned to a string literal",
       r"""(?i)\b[\w.-]*(?:api[_-]?key|secret(?:[_-]?key)?|access[_-]?token|auth[_-]?token|passw(?:or)?d|private[_-]?key|signing[_-]?(?:key|secret))\b["']?\s*[:=]\s*["'](?P<v>[^"'\s]{12,})["']"""
       , check=_check_secret_assign),
    _r("S011", "high", "secret", "URL with embedded credentials", r"\b[a-z][a-z0-9+.-]{2,10}://[^/\s:@'\"]{1,64}:[^/\s:@'\"]{3,}@[A-Za-z0-9.-]+",
       check=lambda m, ln, i: "info" if re.search(r"(user|username|pass|password|xxx|\$|\{|<|example)", m.group(0), re.I) else None),
    _r("S012", "high", "secret", "bearer token literal", r"\bBearer\s+[A-Za-z0-9._~+/=-]{24,}"),
    _r("S013", "high", "secret", "hex key/seed material assigned to a secret-looking name",
       r"""(?i)\b(?:seed|secret|private[_-]?key|signing[_-]?key|hmac[_-]?key)\w*\b["']?\s*[:=]\s*["']?[0-9a-f]{64}\b"""),
    # --- paths
    _r("P001", "medium", "path", "absolute home path (/home/<user>)", r"(?<![\w.])/home/(?P<user>[^/\\\s'\"`)\]>,;:*?{}]+)(?:/[^\s'\"`)\]>,;:]*)?",
       redact="path", check=_check_path_user),
    _r("P002", "medium", "path", "absolute home path (/Users/<user>)", r"(?<![\w.])/Users/(?P<user>[^/\\\s'\"`)\]>,;:*?{}]+)(?:/[^\s'\"`)\]>,;:]*)?",
       redact="path", check=_check_path_user),
    _r("P003", "medium", "path", r"absolute home path (C:\Users\<user>)", r"\b[A-Za-z]:\\{1,2}Users\\{1,2}(?P<user>[^\\\s'\"`]+)",
       redact="path", check=_check_path_user),
    _r("P004", "low", "path", "tilde path into a personal source tree (~/src/<name>, ~/projects/<name>)",
       r"(?<![\w.])~/(?:src|projects|work|code)/[A-Za-z0-9_.-]+", redact="path"),
    # --- hosts
    _r("H001", "medium", "host", "private/CGNAT IPv4 address",
       r"(?<![\d.])(?:10\.(?:\d{1,3})\.\d{1,3}\.\d{1,3}|192\.168\.\d{1,3}\.\d{1,3}|172\.(?:1[6-9]|2\d|3[01])\.\d{1,3}\.\d{1,3}|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d{1,3}\.\d{1,3})(?![\d.]*\d)",
       check=_check_ip),
    _r("H002", "low", "host", "mDNS / internal-style hostname (.local .lan .internal .home.arpa .corp)",
       r"(?<![\w./-])[a-z][a-z0-9-]{1,40}\.(?:local|lan|internal|home\.arpa|corp|intranet)\b(?!\.[a-z])",
       check=_check_local_host),
    _r("H003", "medium", "host", "ssh/scp/rsync target of the form user@host",
       r"\b(?:ssh|scp|rsync|sftp)\b[^\n|;&]*?\s(?:-\S+\s+(?:\S+\s+)?)*[A-Za-z_][\w.-]*@(?P<host>[A-Za-z0-9][\w.-]*)", redact="term",
       check=lambda m, ln, i: "info" if re.match(r"(example|host(name)?$|server$|remote|your|my-?host|localhost|<|\$)", m.group("host"), re.I) else None),
    _r("H004", "low", "host", "ssh identity file or private-key filename",
       r"\b(?:id_(?:rsa|ed25519|ecdsa|dsa)(?:_[\w-]+)?|IdentityFile\s+\S+)\b", ic=False, redact="none",
       check=lambda m, ln, i: "info" if m.group(0) in ("id_rsa", "id_ed25519", "id_ecdsa", "id_dsa") else None),
    # --- identity
    _r("I001", "medium", "identity", "e-mail address", r"(?<![\w.+-])[A-Za-z0-9][\w.+-]{0,63}@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}\b",
       redact="email", check=_check_email),
    _r("I002", "medium", "identity", "internal ticket / chat / wiki system URL",
       r"https?://[\w.-]*(?:atlassian\.net|\.jira\.|jira\.[\w-]+\.|linear\.app|notion\.so|\.slack\.com|trello\.com|asana\.com|plane\.so|monday\.com|clickup\.com|\.sharepoint\.com|dev\.azure\.com|\.visualstudio\.com)[^\s'\"`)>]*",
       ic=True, redact="none"),
    _r("I003", "low", "identity", "SSH-style git remote (git@host:owner/repo)", r"\bgit@[A-Za-z0-9.-]+:[\w.-]+/[\w./-]+", redact="none"),
    # --- egress
    _r("E001", "medium", "egress", "analytics / crash-reporting / telemetry vendor endpoint",
       r"(?i)\b(?:api\.segment\.io|cdn\.segment\.com|api\.mixpanel\.com|api\.amplitude\.com|[\w.-]*ingest\.sentry\.io|browser\.sentry-cdn\.com|[\w.-]*datadoghq\.(?:com|eu)|app\.posthog\.com|[\w.-]*google-analytics\.com|www\.googletagmanager\.com|static\.hotjar\.com|bam\.nr-data\.net|[\w.-]*bugsnag\.com|[\w.-]*rollbar\.com|cdn\.logrocket\.io|plausible\.io/api|telemetry\.[\w-]+\.(?:com|io|dev))\b",
       redact="none"),
    _r("E002", "medium", "egress", "remote asset loaded by markup (script/link/img/font/@import over http(s))",
       r"""(?i)(?:<(?:script|link|img|iframe|source|video|audio)\b[^>]*?\b(?:src|href)\s*=\s*["']?https?://(?!(?:localhost|127\.0\.0\.1))[^"'\s>]+|@import\s+url\(\s*["']?https?://[^)"'\s]+|url\(\s*["']?https?://(?:fonts\.(?:googleapis|gstatic)|cdn\.)[^)"'\s]+)""",
       redact="none", fixture_downgrade=False),
    # --- misc committed-content markers
    _r("M001", "low", "identity", "agent credential-store path or session-transcript reference",
       r"\.(?:claude/\.credentials\.json|codex/auth\.json|config/cursor/auth\.json)|antigravity-oauth-token|\.claude/(?:projects|todos)\b|agent-transcripts", redact="path"),
]

# path-level rules (tracked files and every path ever added in history)
PATH_RULES: list[tuple[str, str, str, str, re.Pattern[str]]] = [
    ("F001", "critical", "file", "env file (secrets by convention)", re.compile(r"(^|/)\.env(\.[\w.-]+)?$|(^|/)[\w.-]+\.env$")),
    ("F002", "critical", "file", "key/keystore/credential file", re.compile(
        r"(^|/)(id_(rsa|ed25519|ecdsa|dsa)|[\w.-]+\.(pem|key|p12|pfx|jks|keystore|kdbx|gpg|asc|ppk)|\.netrc|\.pypirc|\.npmrc|\.git-credentials|credentials(\.json)?|service[-_]account[\w.-]*\.json|\.aws/credentials|kubeconfig|\.kube/config)$")),
    ("F003", "high", "file", "log, trace or session transcript", re.compile(r"(^|/)[\w.-]+\.(log|jsonl|ndjson|trace|har|pcap)$|(^|/)(sessions?|transcripts?|\.claude|\.grok|\.codex)/")),
    ("F004", "medium", "file", "database / binary data blob", re.compile(r"\.(db|sqlite3?|mdb|rdb|dump|bak|pickle|pkl|npy|parquet)$")),
    ("F005", "medium", "file", "archive / disk image / compiled artifact", re.compile(r"\.(zip|tar|tgz|gz|bz2|xz|7z|rar|whl|egg|jar|war|iso|qcow2|img|vmdk|so|dylib|dll|exe|o|a|class)$")),
    ("F006", "low", "file", "editor/tool cache or bytecode", re.compile(r"(^|/)(__pycache__|\.mypy_cache|\.ruff_cache|\.pytest_cache|\.idea|\.vscode|node_modules|\.venv)(/|$)|\.py[co]$|\.DS_Store$|\.sw[po]$")),
    ("F007", "medium", "file", "run output / scratch directory", re.compile(r"(^|/)(runs?|\.darkos|\.run|output|outputs|scratch|tmp|\.tmp|\.cache|artifacts/runs)(/|$)")),
]
FILE_RULE_DESC = {r[0]: r[3] for r in PATH_RULES}
FILE_RULE_DESC["F008"] = "large file (over --max-file-bytes)"
FILE_RULE_DESC["F009"] = "symlink that leaves the repository or has an absolute target"


# --------------------------------------------------------------------------------------
# configuration: allowlist, terms
# --------------------------------------------------------------------------------------
@dataclass
class AllowEntry:
    rule: str
    path: str
    match: Optional[re.Pattern[str]] = None
    line: Optional[int] = None
    used: int = 0


def load_allowlist(path: Optional[Path]) -> list[AllowEntry]:
    entries: list[AllowEntry] = []
    if not path or not path.is_file():
        return entries
    for n, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        body = raw.split(" #", 1)[0].strip() if not raw.lstrip().startswith("#") else ""
        if not body:
            continue
        try:
            toks = shlex.split(body)
        except ValueError as exc:
            die(f"allowlist {path}:{n}: {exc}")
        if len(toks) < 2:
            die(f"allowlist {path}:{n}: need RULE_GLOB PATH_GLOB")
        e = AllowEntry(toks[0], toks[1])
        rest = toks[2:]
        while rest:
            flag = rest.pop(0)
            if flag == "--match" and rest:
                e.match = re.compile(rest.pop(0))
            elif flag == "--line" and rest:
                e.line = int(rest.pop(0))
            else:
                die(f"allowlist {path}:{n}: unknown token {flag!r}")
        entries.append(e)
    return entries


def allowed(entries: list[AllowEntry], f: Finding, line_text: str) -> bool:
    for e in entries:
        if not fnmatch.fnmatchcase(f.rule, e.rule):
            continue
        if not fnmatch.fnmatchcase(f.path, e.path):
            continue
        if e.line is not None and e.line != f.line:
            continue
        if e.match is not None and not e.match.search(line_text):
            continue
        e.used += 1
        return True
    return False


def load_terms(specs: Iterable[str], term_file: Optional[Path]) -> list[tuple[re.Pattern[str], str]]:
    raw: list[str] = list(specs)
    if term_file and term_file.is_file():
        raw += [ln.strip() for ln in term_file.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.lstrip().startswith("#")]
    out: list[tuple[re.Pattern[str], str]] = []
    for spec in raw:
        sev = "high"
        pat = spec
        m = re.match(r"^(.*)=(info|low|medium|high|critical)$", spec)
        if m:
            pat, sev = m.group(1), m.group(2)
        try:
            out.append((re.compile(pat, re.IGNORECASE), sev))
        except re.error as exc:
            die(f"invalid --term {len(out) + 1}: {exc}")
    return out


# --------------------------------------------------------------------------------------
# git plumbing
# --------------------------------------------------------------------------------------
def git(root: Path, *args: str, text: bool = True, check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=text, check=check)


def repo_root(start: Path) -> Path:
    try:
        out = subprocess.run(["git", "-C", str(start), "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return Path(out)
    except (subprocess.CalledProcessError, FileNotFoundError):
        die("not inside a git repository (or git missing)")


def list_files(root: Path, include_untracked: bool) -> list[str]:
    out = git(root, "ls-files", "-z", text=False).stdout.split(b"\0")
    files = [p.decode("utf-8", "surrogateescape") for p in out if p]
    if include_untracked:
        extra = git(root, "ls-files", "-z", "-o", "--exclude-standard", text=False).stdout.split(b"\0")
        files += [p.decode("utf-8", "surrogateescape") for p in extra if p]
    return sorted(set(files))


# --------------------------------------------------------------------------------------
# scanning
# --------------------------------------------------------------------------------------
class Scanner:
    def __init__(self, root: Path, allow: list[AllowEntry], terms: list[tuple[re.Pattern[str], str]],
                 max_file_bytes: int, min_sev: str, include_info: bool, inline_ignore: bool = True):
        self.root = root
        self.allow = allow
        self.terms = terms
        self.max_file_bytes = max_file_bytes
        self.min_rank = SEV_RANK[min_sev]
        self.include_info = include_info
        self.inline_ignore = inline_ignore
        self.findings: list[Finding] = []
        self.suppressed = 0
        self.files_scanned = 0
        self.bytes_scanned = 0

    # -- emission
    def _emit(self, f: Finding, line_text: str) -> None:
        if SEV_RANK[f.severity] == 0 and not self.include_info:
            return
        if SEV_RANK[f.severity] != 0 and SEV_RANK[f.severity] < self.min_rank:
            return
        if self.inline_ignore and "sensitive-ignore" in line_text:
            self.suppressed += 1
            return
        if allowed(self.allow, f, line_text):
            self.suppressed += 1
            return
        self.findings.append(f)

    # -- path rules
    def scan_path(self, path: str, source: str = "worktree", commit: str = "") -> None:
        base = path.rsplit("/", 1)[-1]
        for rid, sev, cat, desc, pat in PATH_RULES:
            if pat.search(path):
                if rid == "F001" and re.search(r"\.(example|sample|template|dist)$", base):
                    continue
                if rid == "F002" and re.search(r"\.(pub|example|sample)$", base):
                    continue
                f = Finding(rid, sev, cat, path, 0, base if cat == "file" else "", desc, fingerprint(path), source, commit)
                self._emit(f, "")
        for pat, sev in self.terms:  # private terms in file names
            if pat.search(path):
                self._emit(Finding("T001", sev, "term", path, 0, "<private-term> in file name",
                                   "caller-supplied private term", fingerprint(path), source, commit), "")

    # -- line rules
    def scan_lines(self, path: str, lines: list[str], source: str = "worktree", commit: str = "",
                   line_offset: int = 0, binary: bool = False, secrets_only: bool = False) -> None:
        in_fixture = bool(FIXTURE_PATH_RE.search(path))
        for idx, line in enumerate(lines):
            if len(line) > MAX_LINE_CHARS:
                line = line[:MAX_LINE_CHARS]
            if not line.strip():
                continue
            lineno = line_offset + idx + 1
            for rule in LINE_RULES:
                if secrets_only and rule.category != "secret":
                    continue
                for m in rule.pattern.finditer(line):
                    sev = rule.severity
                    if rule.check is not None:
                        override = rule.check(m, lines, idx)
                        if override:
                            sev = override
                    if (in_fixture and rule.fixture_downgrade and rule.category == "secret"
                            and SEV_RANK[sev] > 0
                            and (looks_placeholder(m.group(0)) or shannon(_body(m.groupdict().get('v') or m.group(0))) < FIXTURE_ENTROPY_FLOOR)):
                        sev = "info"  # test fixture: placeholder-looking or low-entropy, not a real credential
                    f = Finding(rule.id, sev, rule.category, path, lineno, redact(rule, m), rule.description,
                                fingerprint(m.group(0)), source, commit, extra={"binary": True} if binary else {})
                    self._emit(f, line)
            for pat, sev in self.terms:
                m = pat.search(line)
                if m:
                    self._emit(Finding("T001", sev, "term", path, lineno, "<private-term>", "caller-supplied private term",
                                       fingerprint(m.group(0)), source, commit), line)

    # -- worktree
    def scan_worktree(self, files: list[str]) -> None:
        for rel in files:
            p = self.root / rel
            self.scan_path(rel)
            if p.is_symlink():
                target = os.readlink(p)
                resolved = (p.parent / target).resolve() if not os.path.isabs(target) else Path(target)
                try:
                    resolved.relative_to(self.root.resolve())
                    inside = not os.path.isabs(target)
                except ValueError:
                    inside = False
                if not inside:
                    self._emit(Finding("F009", "high", "file", rel, 0, "symlink target leaves repo or is absolute",
                                       FILE_RULE_DESC["F009"], fingerprint(rel + target)), "")
                continue
            if not p.is_file():
                continue
            size = p.stat().st_size
            self.files_scanned += 1
            self.bytes_scanned += min(size, MAX_TEXT_BYTES)
            if size > self.max_file_bytes:
                self._emit(Finding("F008", "low", "file", rel, 0, f"{size // 1024} KiB", FILE_RULE_DESC["F008"],
                                   fingerprint(rel)), "")
            if size > MAX_TEXT_BYTES:
                continue
            data = p.read_bytes()
            self._scan_blob(rel, data)

    def _scan_blob(self, rel: str, data: bytes, source: str = "worktree", commit: str = "") -> None:
        is_binary = b"\0" in data[:8192]
        if is_binary:
            runs = re.findall(rb"[\x20-\x7e]{8,}", data)
            lines = [r.decode("ascii", "replace") for r in runs]
            self.scan_lines(rel, lines, source, commit, binary=True)
            return
        text = data.decode("utf-8", "replace")
        lines = text.splitlines()
        if any("sensitive-ignore-file" in ln for ln in lines[:5]):
            self.suppressed += 1
            return
        secrets_only = Path(rel).suffix in TEXT_SKIP_SUFFIXES
        self.scan_lines(rel, lines, source, commit, secrets_only=secrets_only)

    # -- history
    def scan_history(self, rev_args: list[str]) -> dict[str, object]:
        """Added lines of every commit on every ref, commit metadata, and every path ever added."""
        stats: dict[str, object] = {"commits": 0, "identities": {}}
        # 1. paths ever added
        names = git(self.root, "log", *rev_args, "--name-only", "--diff-filter=A", "--format=%x00%H").stdout
        seen_paths: set[str] = set()
        cur = ""
        for ln in names.splitlines():
            if ln.startswith("\0"):
                cur = ln[1:]
            elif ln and ln not in seen_paths:
                seen_paths.add(ln)
                self.scan_path(ln, "history", cur[:12])
        # 2. metadata
        meta = git(self.root, "log", *rev_args, "--format=%x01%H%x00%an%x00%ae%x00%cn%x00%ce%x00%s%x00%b%x02").stdout
        ident: dict[str, int] = {}
        for rec in meta.split("\x02"):
            rec = rec.lstrip("\n")
            if not rec.startswith("\x01"):
                continue
            h, an, ae, cn, ce, subj, body = (rec[1:].split("\0", 6) + [""] * 7)[:7]
            stats["commits"] = int(stats["commits"]) + 1  # type: ignore[call-overload]
            for who in (f"{an} <{ae}>", f"{cn} <{ce}>"):
                ident[who] = ident.get(who, 0) + 1
            msg = (subj + "\n" + body).splitlines()
            self.scan_lines(f"<commit-message:{h[:12]}>", msg, "history", h[:12])
        stats["identities"] = ident
        # 3. patch stream (added lines only), deduplicated by (rule, path, fingerprint)
        proc = subprocess.Popen(["git", "-C", str(self.root), "log", *rev_args, "-p", "-U0", "--no-color",
                                 "--no-ext-diff", "--no-textconv", "--format=%x01%H"],
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        assert proc.stdout is not None
        commit = ""
        path = ""
        batch: list[str] = []
        first: dict[tuple[str, str, str], Finding] = {}

        def flush() -> None:
            nonlocal batch
            if batch and path:
                saved, self.findings = self.findings, []
                self.scan_lines(path, batch, "history", commit[:12])
                fresh, self.findings = self.findings, saved
                for f in fresh:
                    k = (f.rule, f.path, f.fingerprint)
                    if k in first:
                        first[k].commits += 1
                    else:
                        f.commits = 1
                        first[k] = f
                        self.findings.append(f)
            batch = []

        for raw in proc.stdout:
            ln = raw.decode("utf-8", "replace").rstrip("\n")
            if ln.startswith("\x01"):
                flush()
                commit = ln[1:]
                path = ""
            elif ln.startswith("+++ "):
                flush()
                path = ln[6:] if ln.startswith("+++ b/") else ""
            elif ln.startswith("+") and path:
                batch.append(ln[1:])
        flush()
        proc.wait()
        wt = {(f.rule, f.path, f.fingerprint) for f in self.findings if f.source == "worktree"}
        keep = [f for f in self.findings if f.source == "worktree" or (f.rule, f.path, f.fingerprint) not in wt]
        stats["also_in_worktree"] = len(self.findings) - len(keep)
        self.findings = keep
        return stats


# --------------------------------------------------------------------------------------
# output
# --------------------------------------------------------------------------------------
def summarize(findings: list[Finding]) -> dict[str, int]:
    out = {s: 0 for s in SEVERITIES[::-1]}
    for f in findings:
        out[f.severity] += 1
    return out


def render_text(findings: list[Finding], meta: dict[str, object], show_hint: bool = True) -> str:
    order = sorted(findings, key=lambda f: (-SEV_RANK[f.severity], f.category, f.path, f.line, f.rule))
    lines = []
    for f in order:
        loc = f"{f.path}:{f.line}" if f.line else f.path
        src = f" [history {f.commit}{'+' + str(f.commits - 1) if f.commits > 1 else ''}]" if f.source == "history" else ""
        lines.append(f"{f.severity.upper():8} {f.rule}  {loc}{src}  {f.hint}  ({f.description})")
    counts = summarize(findings)
    lines.append("")
    lines.append("summary: " + ", ".join(f"{k}={v}" for k, v in counts.items() if v or k != "info")
                 + f" | files={meta['files']} suppressed={meta['suppressed']}")
    return "\n".join(lines)


def emit_allowlist(findings: list[Finding]) -> str:
    seen: dict[tuple[str, str], int] = {}
    for f in findings:
        if f.path.startswith("<commit-message"):
            continue
        seen[(f.rule, f.path)] = seen.get((f.rule, f.path), 0) + 1
    out = ["# generated: review every line and replace the reason before committing"]
    for (rule, path), n in sorted(seen.items()):
        out.append(f"{rule:5} {shlex.quote(path)}  # TODO reason ({n} hits)")
    return "\n".join(out)


# --------------------------------------------------------------------------------------
# self-test (no network, throwaway repo; fake credentials are assembled at run time)
# --------------------------------------------------------------------------------------
def self_test() -> int:
    import shutil
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="scan-sensitive-selftest-"))
    failures: list[str] = []

    def check(name: str, cond: bool) -> None:
        if not cond:
            failures.append(name)

    try:
        def run(*a: str) -> subprocess.CompletedProcess:
            return subprocess.run(["git", "-C", str(tmp), *a], capture_output=True, text=True, check=True)

        run("init", "-q")
        run("config", "user.email", "dev@example.com")
        run("config", "user.name", "dev")
        gh_tok = "gh" + "p_" + "".join(chr(65 + (i * 7) % 26) if i % 2 else str(i % 10) for i in range(36))
        aws = "AK" + "IA" + "QWERTYUIOP234567"
        (tmp / "app.py").write_text(f'TOKEN = "{gh_tok}"\nKEY = "{aws}"\nP = "/home/jdoe/work/x"\nok = 1\n')
        (tmp / ".env").write_text("A=b\n")
        (tmp / "notes.md").write_text("mail me at jdoe@gmail.com, build box is secretbox.lan, ssh ci@bx17\n")
        (tmp / "doc.md").write_text("see /home/user/x and a@example.com\n")
        run("add", "-A")
        run("commit", "-q", "-m", "seed")
        (tmp / "app.py").write_text("ok = 1\n")  # secret removed from HEAD, still in history
        run("commit", "-qam", "scrub")

        def scan(*a: str) -> tuple[int, dict]:
            buf = subprocess.run([sys.executable, str(Path(__file__).resolve()), "--root", str(tmp), "--json", *a],
                                 capture_output=True, text=True)
            return buf.returncode, (json.loads(buf.stdout) if buf.stdout.strip() else {})

        rc, d = scan()
        rules = {(f["rule"], f["path"]) for f in d.get("findings", [])}
        check("exit 1 on findings", rc == 1)
        check(".env flagged", ("F001", ".env") in rules)
        check("email flagged", ("I001", "notes.md") in rules)
        check("host flagged", ("H002", "notes.md") in rules and ("H003", "notes.md") in rules)
        check("placeholder user not flagged", not any(p == "doc.md" for _, p in rules))
        check("HEAD secret gone", not any(r.startswith("S") for r, _ in rules))
        rc, d = scan("--history")
        hist = [f for f in d.get("findings", []) if f["source"] == "history" and f["rule"] in ("S003", "S002", "P001")]
        check("history finds removed secret", {f["rule"] for f in hist} >= {"S003", "S002", "P001"})
        blob = json.dumps(d)
        check("no secret value in output", gh_tok not in blob and aws not in blob and "jdoe" not in blob)
        allow = tmp / "allow.txt"
        allow.write_text("F001 .env  # fixture\nI001 notes.md  # ok\nH00* notes.md --match 'secretbox|bx17'  # ok\n")
        rc, d = scan("--allowlist", str(allow))
        check("allowlist silences findings", rc == 0 and not d["findings"])
        rc, d = scan("--allowlist", str(allow), "--term", "secretbox")
        check("term overrides allowlist scope", rc == 1 and any(f["rule"] == "T001" for f in d["findings"]))
        (tmp / "notes.md").write_text("clean\n")
        (tmp / ".env").unlink()
        run("add", "-A")
        run("commit", "-qm", "clean")
        rc, d = scan()
        check("exit 0 when clean", rc == 0)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if failures:
        print("self-test FAILED: " + "; ".join(failures), file=sys.stderr)
        return 1
    print("self-test ok")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description="Scan a repo for sensitive content before a public release.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--root", type=Path, default=None, help="repository root (default: repo containing this script)")
    ap.add_argument("--history", action="store_true", help="also scan added lines/paths/metadata of every commit on every ref")
    ap.add_argument("--rev", action="append", default=[], help="rev args for --history instead of --all (repeatable)")
    ap.add_argument("--untracked", action="store_true", help="include untracked, non-ignored files")
    ap.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    ap.add_argument("--min-severity", choices=SEVERITIES[1:], default="low", help="report/fail threshold (default low)")
    ap.add_argument("--include-info", action="store_true", help="show info-level (probable fixture/placeholder) hits")
    ap.add_argument("--fail-on", choices=SEVERITIES[1:], default=None, help="exit 1 only at or above this level (default: --min-severity)")
    ap.add_argument("--allowlist", type=Path, default=None, help="allowlist file (default: <root>/.sensitive-allowlist if present)")
    ap.add_argument("--term", action="append", default=[], metavar="REGEX[=SEV]", help="private term to flag (repeatable)")
    ap.add_argument("--term-file", type=Path, default=None, help="file with one private-term regex per line")
    ap.add_argument("--max-file-bytes", type=int, default=DEFAULT_MAX_FILE_BYTES, help="flag tracked files larger than this (default 1 MiB)")
    ap.add_argument("--paths", nargs="*", default=None, help="limit the worktree scan to these repo-relative path prefixes")
    ap.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                    help="skip paths matching this fnmatch glob (repeatable), e.g. 'planning/*' to model a ship set")
    ap.add_argument("--emit-allowlist", action="store_true", help="print allowlist lines for current findings and exit 0")
    ap.add_argument("--no-inline-ignore", action="store_true", help="ignore 'sensitive-ignore' markers")
    ap.add_argument("--self-test", action="store_true", help="run the built-in tests in a throwaway repo and exit")
    ap.add_argument("--list-rules", action="store_true", help="list rule ids and exit")
    return ap


def main(argv: Optional[list[str]] = None) -> int:
    ap = build_parser()
    args = ap.parse_args(argv)
    if args.self_test:
        return self_test()
    if args.list_rules:
        for r in LINE_RULES:
            print(f"{r.id}  {r.severity:8} {r.category:9} {r.description}")
        for rid, sev, cat, desc, _ in PATH_RULES:
            print(f"{rid}  {sev:8} {cat:9} {desc}")
        print(f"F008  low      file      {FILE_RULE_DESC['F008']}\nF009  high     file      {FILE_RULE_DESC['F009']}")
        print("T001  (as given) term     caller-supplied private term")
        return 0
    root = args.root.resolve() if args.root else repo_root(Path(__file__).resolve().parent)
    root = repo_root(root)
    allow_path = args.allowlist or (root / ".sensitive-allowlist")
    allow = load_allowlist(allow_path)
    term_file = args.term_file or (Path(os.environ["SENSITIVE_SCAN_TERMS_FILE"]) if os.environ.get("SENSITIVE_SCAN_TERMS_FILE") else None)
    terms = load_terms(args.term, term_file)
    sc = Scanner(root, allow, terms, args.max_file_bytes, args.min_severity, args.include_info,
                 inline_ignore=not args.no_inline_ignore)

    files = list_files(root, args.untracked)
    if args.paths:
        files = [f for f in files if any(f == p or f.startswith(p.rstrip("/") + "/") for p in args.paths)]
    if args.exclude:
        files = [f for f in files if not any(fnmatch.fnmatchcase(f, g) for g in args.exclude)]
    sc.scan_worktree(files)
    hist_stats: dict[str, object] = {}
    if args.history:
        hist_stats = sc.scan_history(args.rev or ["--all"])

    findings = sc.findings
    meta: dict[str, object] = {"root": ".", "files": sc.files_scanned, "suppressed": sc.suppressed,
                               "history": bool(args.history), "rules": len(LINE_RULES) + len(PATH_RULES) + 2,
                               "unused_allowlist_entries": [f"{e.rule} {e.path}" for e in allow if e.used == 0]}
    if hist_stats:
        meta["commits"] = hist_stats["commits"]
        meta["history_hits_also_in_worktree"] = hist_stats.get("also_in_worktree", 0)
        meta["identities"] = {k: v for k, v in sorted(hist_stats["identities"].items())}  # type: ignore[union-attr]
    if args.emit_allowlist:
        print(emit_allowlist(findings))
        return 0
    if args.json:
        print(json.dumps({"summary": summarize(findings), "meta": meta,
                          "findings": [f.as_dict() for f in sorted(findings, key=lambda f: (-SEV_RANK[f.severity], f.path, f.line))]},
                         indent=2))
    else:
        print(render_text(findings, meta))
        if meta["unused_allowlist_entries"]:
            print(f"note: {len(meta['unused_allowlist_entries'])} allowlist entries matched nothing (stale?)")  # type: ignore[arg-type]
    fail_rank = SEV_RANK[args.fail_on or args.min_severity]
    return 1 if any(SEV_RANK[f.severity] >= max(fail_rank, 1) for f in findings) else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except BrokenPipeError:
        sys.exit(1)
