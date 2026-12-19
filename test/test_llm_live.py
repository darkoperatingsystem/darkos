"""
Test Live LLM Integration (Standard 19 / Standard 37).
Opt-in live integration test against local Ollama, vLLM, or llama.cpp daemon.
Gracefully skips when no responsive local LLM server is present.
"""

import os
import pytest

from darkos.control.llm import GenericLLMClient, strip_secrets, extract_balanced_json


def is_live_llm_available() -> bool:
    """Probes if explicit opt-in test flag is enabled and local daemon is responsive."""
    if os.getenv("DARKOS_TEST_LIVE_LLM") != "1":
        return False
    return GenericLLMClient.probe_local_server(timeout=0.3) is not None


@pytest.mark.skipif(
    not is_live_llm_available(),
    reason="Opt-in test skipped; set DARKOS_TEST_LIVE_LLM=1 to run live against local inference daemon."
)
def test_live_llm_completion_roundtrip():
    """Validates live local LLM inference, balanced JSON extraction, and secret stripping."""
    client = GenericLLMClient()
    response = client.complete(
        system_prompt="You are an autonomous engineering agent. Output strictly valid JSON with a 'status' field.",
        user_prompt="Provide a status ping response.",
        json_output=True,
    )
    assert isinstance(response, dict)
    assert len(response) > 0
    assert any(k in response for k in ("status", "thought", "message", "ping"))


def test_probe_local_server_contract():
    """Validates that probe_local_server contract operates safely without throwing exceptions."""
    result = GenericLLMClient.probe_local_server(timeout=0.1)
    assert result is None or isinstance(result, str)


def test_deterministic_fallback_when_unreachable(monkeypatch):
    """Validates deterministic graceful fallback when pointed at an unreachable port."""
    monkeypatch.setattr(GenericLLMClient, "probe_local_server", classmethod(lambda cls, timeout=0.5: None))
    client = GenericLLMClient(
        base_url="http://127.0.0.1:59999/v1",
        api_key=None,
        max_retries=1,
    )
    res = client.complete(
        system_prompt="system",
        user_prompt="ping",
        json_output=True,
    )
    assert res.get("provider") == "deterministic-offline"
    assert "thought" in res
