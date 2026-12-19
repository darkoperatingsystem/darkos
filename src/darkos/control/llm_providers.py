"""Wire formats for LLM providers (G6): OpenAI-compatible chat completions and Anthropic Messages."""

from typing import Any, Dict, Optional, Tuple

OPENAI = "openai"
ANTHROPIC = "anthropic"
PROVIDERS = (OPENAI, ANTHROPIC)
ANTHROPIC_VERSION = "2023-06-01"
ANTHROPIC_DEFAULT_BASE = "https://api.anthropic.com"
ANTHROPIC_DEFAULT_MODEL = "claude-sonnet-5-5"
DEFAULT_MAX_TOKENS = 4096


def normalize_provider(name: Optional[str]) -> str:
    value = (name or OPENAI).strip().lower()
    if value in ("", "openai", "openai-compatible", "openai_compatible"):
        return OPENAI
    if value in ("anthropic", "claude"):
        return ANTHROPIC
    raise ValueError(f"Unknown DARKOS_LLM_PROVIDER {name!r}; expected one of {PROVIDERS}")


def build_request(
    provider: str,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    json_output: bool,
    max_tokens: int = DEFAULT_MAX_TOKENS,
) -> Tuple[str, Dict[str, str], Dict[str, Any]]:
    """Return (url, headers, payload). Callers pass already secret-stripped prompts."""
    base = base_url.rstrip("/")
    system, user = system_prompt, user_prompt
    if provider == ANTHROPIC:
        if base.endswith("/v1"):
            base = base[: -len("/v1")]
        return (
            f"{base}/v1/messages",
            {
                "content-type": "application/json",
                "x-api-key": api_key,
                "anthropic-version": ANTHROPIC_VERSION,
            },
            {
                "model": model,
                "max_tokens": max_tokens,
                "system": system,
                "messages": [{"role": "user", "content": user}],
                "temperature": temperature,
            },
        )
    payload: Dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
        "temperature": temperature,
    }
    if json_output:
        payload["response_format"] = {"type": "json_object"}
    return (
        f"{base}/chat/completions",
        {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"},
        payload,
    )


def parse_response(provider: str, data: Dict[str, Any]) -> Tuple[str, Optional[int]]:
    """Return (text, reported_total_tokens or None)."""
    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    if provider == ANTHROPIC:
        text = data["content"][0]["text"]
        if "input_tokens" in usage or "output_tokens" in usage:
            return text, int(usage.get("input_tokens", 0)) + int(usage.get("output_tokens", 0))
        return text, None
    text = data["choices"][0]["message"]["content"]
    total = usage.get("total_tokens")
    return text, int(total) if total is not None else None
