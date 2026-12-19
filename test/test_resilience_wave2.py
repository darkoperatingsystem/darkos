"""
Unit and Integration Tests for Phase 34.7 Wave 2: Cognitive Substrate & Circuit Breaker Hardening
Validates:
1. Balanced brace JSON extraction respecting string escapes, fences, and prose.
2. Circuit breaker state machine (CLOSED -> OPEN -> HALF_OPEN -> CLOSED).
3. Multi-tier LLM provider cascade (Cloud -> Local probe -> Deterministic offline fallback).
4. Token window budgeting and traceback-targeted context prioritization in CodeSynthesizer.
"""

import json
from pathlib import Path
import time
from unittest.mock import MagicMock, patch
import urllib.error
import pytest

from darkos.control.llm import (
    GenericLLMClient,
    CircuitBreaker,
    extract_balanced_json,
    strip_secrets,
)
from darkos.control.synthesizer import CodeSynthesizer, FilePatch, SynthesisResult


# ============================================================================
# 1. Balanced JSON Extraction Tests
# ============================================================================

def test_extract_balanced_json_basic():
    """Verify clean JSON object extraction."""
    raw = '{"status": "ok", "value": 42}'
    assert extract_balanced_json(raw) == {"status": "ok", "value": 42}


def test_extract_balanced_json_markdown_fenced():
    """Verify fenced markdown JSON extraction."""
    fenced = """Here is the recommended solution:
```json
{
  "thought": "Refactored code",
  "files": [
    {"path": "src/module.py", "content": "print('hello')"}
  ],
  "test_command": "pytest -v"
}
```
Hope this helps!"""
    res = extract_balanced_json(fenced)
    assert res["thought"] == "Refactored code"
    assert len(res["files"]) == 1
    assert res["test_command"] == "pytest -v"


def test_extract_balanced_json_escaped_quotes_and_braces():
    """Verify parsing with braces and quotes embedded in string literals."""
    complex_text = 'Explaining fix: {"thought": "Used regex \\{1,2\\} and message \\"success\\"", "valid": true} trailing notes'
    res = extract_balanced_json(complex_text)
    assert res["valid"] is True
    assert "regex {1,2}" in res["thought"] or "regex \\{1,2\\}" in res["thought"]


def test_extract_balanced_json_multiple_objects_in_prose():
    """Verify extraction selects the first valid complete object rather than greedy match across all."""
    multi_text = 'First object: {"first": 1} and second object: {"second": 2} and notes.'
    res = extract_balanced_json(multi_text)
    assert res == {"first": 1}


def test_extract_balanced_json_invalid_raises_decode_error():
    """Verify invalid text raises JSONDecodeError."""
    with pytest.raises(json.JSONDecodeError):
        extract_balanced_json("just random text without braces")


# ============================================================================
# 2. Circuit Breaker State Machine Tests
# ============================================================================

def test_circuit_breaker_closed_state():
    """Verify circuit breaker starts in CLOSED state and allows execution."""
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=0.2)
    assert cb.state == "CLOSED"
    assert cb.can_execute() is True


def test_circuit_breaker_trips_to_open():
    """Verify circuit breaker trips to OPEN after failure threshold exceeded."""
    cb = CircuitBreaker(failure_threshold=3, recovery_timeout=0.2)
    cb.record_failure()
    assert cb.state == "CLOSED"
    assert cb.can_execute() is True

    cb.record_failure()
    assert cb.state == "CLOSED"
    assert cb.can_execute() is True

    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_execute() is False


def test_circuit_breaker_recovers_to_half_open_and_closed():
    """Verify circuit breaker recovers to HALF_OPEN after timeout and closes on success."""
    cb = CircuitBreaker(failure_threshold=2, recovery_timeout=0.1, half_open_success_threshold=1)
    cb.record_failure()
    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_execute() is False

    # Wait for recovery timeout
    time.sleep(0.15)
    assert cb.can_execute() is True
    assert cb.state == "HALF_OPEN"

    # Successful call closes the circuit
    cb.record_success()
    assert cb.state == "CLOSED"
    assert cb.failure_count == 0
    assert cb.can_execute() is True


def test_circuit_breaker_half_open_re_trips_on_failure():
    """Verify circuit breaker re-trips immediately to OPEN if failure occurs during HALF_OPEN."""
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout=0.1)
    cb.record_failure()
    assert cb.state == "OPEN"

    time.sleep(0.15)
    assert cb.can_execute() is True
    assert cb.state == "HALF_OPEN"

    cb.record_failure()
    assert cb.state == "OPEN"
    assert cb.can_execute() is False


# ============================================================================
# 3. Multi-Tier Provider Cascade Tests (Gate 2)
# ============================================================================

def test_llm_client_offline_deterministic_fallback(monkeypatch):
    """Verify Gate 2: GenericLLMClient without API key triggers clean deterministic fallback with zero 401 retries."""
    monkeypatch.delenv("DARKOS_LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("DARKOS_LOCAL_LLM_URL", raising=False)

    client = GenericLLMClient()
    # Mock probe_local_server to return None (offline environment)
    with patch.object(GenericLLMClient, "probe_local_server", return_value=None):
        res = client.complete("system instruction", "user task prompt", json_output=True)
        assert res["provider"] == "deterministic-offline"
        assert "Offline deterministic fallback" in res["thought"]
        assert res["files"] == []
        assert res["test_command"] == "pytest -v"


def test_llm_client_local_server_probe_routing(monkeypatch):
    """Verify Tier 2: Routes to responsive local inference server when cloud key is absent."""
    monkeypatch.delenv("DARKOS_LLM_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    client = GenericLLMClient()

    mock_resp = MagicMock()
    mock_resp.read.return_value = json.dumps({
        "choices": [{"message": {"content": '{"thought": "local ollama fix", "files": []}'}}]
    }).encode("utf-8")
    mock_resp.__enter__.return_value = mock_resp

    with patch.object(GenericLLMClient, "probe_local_server", return_value="http://localhost:11434/v1"):
        with patch("urllib.request.urlopen", return_value=mock_resp) as mock_url:
            res = client.complete("sys", "usr", json_output=True)
            assert res["thought"] == "local ollama fix"
            # Verify request was sent to local endpoint
            called_req = mock_url.call_args[0][0]
            assert "localhost:11434" in called_req.full_url


def test_llm_client_circuit_breaker_tripped_falls_back():
    """Verify that when circuit breaker is OPEN, client falls back cleanly without HTTP request."""
    cb = CircuitBreaker(failure_threshold=1)
    cb.record_failure()
    assert cb.state == "OPEN"

    client = GenericLLMClient(api_key="real-key", circuit_breaker=cb)
    with patch.object(GenericLLMClient, "probe_local_server", return_value=None):
        with patch("urllib.request.urlopen") as mock_url:
            res = client.complete("sys", "usr", json_output=True, fallback=True)
            assert res["provider"] == "deterministic-offline"
            assert not mock_url.called


# ============================================================================
# 4. Token Budgeting & Traceback Prioritization Tests
# ============================================================================

def test_synthesizer_traceback_prioritization(tmp_path):
    """Verify collect_source_context prioritizes files referenced in traceback frames."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()
    (src_dir / "unrelated.py").write_text("# unrelated\nx = 1\n", encoding="utf-8")
    (src_dir / "failing_target.py").write_text("# target\ndef broken(): raise ValueError()\n", encoding="utf-8")

    traceback_snippet = f'Traceback (most recent call last):\n  File "{src_dir / "failing_target.py"}", line 2, in broken\nValueError'

    context = CodeSynthesizer.collect_source_context(
        target_dir=tmp_path,
        max_files=10,
        traceback_text=traceback_snippet,
    )

    file_keys = list(context.keys())
    assert len(file_keys) == 2
    # Failing file must appear first in context order
    assert file_keys[0] == "src/failing_target.py"
    assert file_keys[1] == "src/unrelated.py"


def test_synthesizer_token_budget_truncation(tmp_path):
    """Verify source context truncates cleanly when exceeding token budget allowance."""
    src_dir = tmp_path / "src"
    src_dir.mkdir()

    large_code = "def foo():\n    print('test')\n" * 50  # ~1350 characters
    (src_dir / "large.py").write_text(large_code, encoding="utf-8")
    (src_dir / "second.py").write_text("def bar(): return 42\n", encoding="utf-8")

    # Set strict budget of 500 characters
    context = CodeSynthesizer.collect_source_context(
        target_dir=tmp_path,
        max_files=10,
        token_budget_chars=500,
    )

    assert "src/large.py" in context
    assert len(context["src/large.py"]) <= 550
    assert "[truncated to fit token budget]" in context["src/large.py"]
    # Second file should not have been added because budget was exhausted
    assert "src/second.py" not in context


def test_synthesizer_deterministic_offline_handling(tmp_path):
    """Verify synthesize_and_apply reports clean error when offline fallback is active."""
    mock_client = MagicMock(spec=GenericLLMClient)
    mock_client.complete.return_value = {
        "thought": "Offline deterministic fallback (no remote cloud key or local inference daemon available).",
        "files": [],
        "test_command": "pytest -v",
        "provider": "deterministic-offline",
    }

    test_results = {"exit_code": 1, "stdout": "", "stderr": "Error: test failure"}
    res = CodeSynthesizer.synthesize_and_apply(
        target_dir=tmp_path,
        instruction="Fix the test",
        test_results=test_results,
        llm_client=mock_client,
    )

    assert res.success is False
    assert "Offline deterministic fallback active" in res.error
