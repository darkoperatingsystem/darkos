"""Static per-agent facts, taken from cvm's lib/agents/<id>.sh drivers (never credential contents)."""

from typing import Dict, Tuple

AGENT_NAMES: Tuple[str, ...] = ("claude", "agy", "cursor", "codex")

# Files (relative to $HOME) that cvm's stage_home copies into the sandbox: subscription logins.
CREDENTIAL_FILES: Dict[str, Tuple[str, ...]] = {
    "claude": (".claude/.credentials.json",),
    "agy": (".gemini/antigravity-cli/antigravity-oauth-token",),
    "codex": (".codex/auth.json",),
    "cursor": (".config/cursor/auth.json",),
}
# Env vars carrying a subscription token (not pay-per-use keys).
SUBSCRIPTION_ENV: Dict[str, Tuple[str, ...]] = {
    "claude": ("CLAUDE_CODE_OAUTH_TOKEN",),
    "agy": (), "codex": (), "cursor": (),
}
# Env vars cvm forwards as API keys (agent_<id>_env_vars minus subscription tokens).
API_KEY_ENV: Dict[str, Tuple[str, ...]] = {
    "claude": ("ANTHROPIC_API_KEY",),
    "agy": ("GEMINI_API_KEY",),
    "codex": ("CODEX_API_KEY", "OPENAI_API_KEY"),
    "cursor": ("CURSOR_API_KEY",),
}
# Every API-key variable that must never leak in subscription mode.
ALL_API_KEY_VARS: Tuple[str, ...] = (
    "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY",
    "CODEX_API_KEY", "CURSOR_API_KEY",
)
LOGIN_HINTS: Dict[str, str] = {
    "claude": "run 'claude auth login' (or 'claude setup-token' and export CLAUDE_CODE_OAUTH_TOKEN)",
    "agy": "run 'agy' once and sign in with Google",
    "codex": "run 'codex login' (ChatGPT account)",
    "cursor": "run 'cursor-agent login'",
}
AUTH_MODES = ("auto", "subscription", "api-key")
