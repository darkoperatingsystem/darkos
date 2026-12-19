"""
Unit & Integration Tests for Factory Boot-Up & Execution Infrastructure: Runtime, Checkpointer & LLM Client.
Covers:
- test_factory_runtime (CheckpointerFactory, StateGraph machinery, FactoryRuntime, anti-spinning)
- test_llm_client (GenericLLMClient, retry backoff, JSON extraction, strip_secrets)
"""

import asyncio
import json
import os
from pathlib import Path
from typing import Any, Dict
from unittest.mock import MagicMock, patch
import urllib.error

import pytest

from darkos.control.graph import CompiledGraph, MemorySaver as PureMemorySaver, StateGraph, END
from darkos.control.llm import GenericLLMClient, strip_secrets
from darkos.control.machinery import build_factory_machinery
from darkos.control.roles import (
    FactoryState,
    factory_manager_node,
    supervisor_node,
    line_lead_node,
    safety_officer_node,
)
from darkos.control.checkpointer import CheckpointerFactory
from darkos.control.runtime import FactoryRuntime


def test_factory_runtime(tmp_path: Path):
    """Verifies CheckpointerFactory, StateGraph machinery, and FactoryRuntime execution."""
    # 1. Test CheckpointerFactory fallback hierarchies
    checkpointer_none = asyncio.run(CheckpointerFactory.create(None))
    assert checkpointer_none is not None

    # Postgres fallback on connection failure
    checkpointer_pg = asyncio.run(CheckpointerFactory.create("postgres://invalid:5432/darkos"))
    assert checkpointer_pg is not None

    # SQLite checkpointer fallback
    with patch.dict(os.environ, {"DARKOS_SQLITE_PATH": str(tmp_path / "test.db")}):
        checkpointer_sq = asyncio.run(CheckpointerFactory.create(None))
        assert checkpointer_sq is not None

    # 2. Test build_factory_machinery compilation
    machinery = build_factory_machinery(checkpointer=checkpointer_none)
    assert machinery is not None

    # 3. Test successful execution flow with passing command
    events_recorded = []
    def record_event(node: str, data: dict):
        events_recorded.append(node)

    runtime_pass = FactoryRuntime(
        target_dir=tmp_path,
        milestone="M28",
        active_phase="Phase 28",
        max_iterations=3,
        executor_kind="host",
        on_event=record_event,
    )

    with patch("darkos.control.roles.line_lead_node") as mock_line_lead:
        mock_line_lead.side_effect = lambda state: {
            "iteration_count": state.get("iteration_count", 0) + 1,
            "command_to_run": 'python3 -c "import sys; sys.exit(0)"',
            "code_diff": "",
            "security_verdict": "pending",
        }
        final_state = runtime_pass.run_sync("Run passing test command", thread_id="test_pass_thread")
        assert final_state["status"] == "shipped"
        assert final_state["security_score"] == 100
        assert final_state["security_verdict"] == "approved"
        assert final_state["test_results"]["passed"] is True
        assert "manager" in events_recorded
        assert "supervisor" in events_recorded

    # 4. Test Anti-Spinning Invariant when tests repeatedly fail
    with patch("darkos.control.roles.line_lead_node") as mock_line_lead_fail:
        mock_line_lead_fail.side_effect = lambda state: {
            "iteration_count": state.get("iteration_count", 0) + 1,
            "command_to_run": 'python3 -c "import sys; sys.exit(1)"',
            "code_diff": "",
            "security_verdict": "pending",
        }
        runtime_spin = FactoryRuntime(
            target_dir=tmp_path,
            milestone="M28",
            active_phase="Phase 28",
            max_iterations=2,
            executor_kind="host",
        )
        spin_state = runtime_spin.run_sync("Run failing test", thread_id="test_spin_thread")
        assert spin_state["status"] == "halted"
        assert spin_state["iteration_count"] >= 2
        assert any("Anti-spinning" in err for err in spin_state.get("errors", []))

    # 5. Test individual role node handlers
    st_complete: FactoryState = {"status": "phase_complete", "iteration_count": 1, "max_iterations": 5}  # type: ignore
    mgr_res = factory_manager_node(st_complete)
    assert mgr_res["status"] == "shipped"

    st_exceeded: FactoryState = {"status": "running", "iteration_count": 5, "max_iterations": 5}  # type: ignore
    mgr_halt = factory_manager_node(st_exceeded)
    assert mgr_halt["status"] == "halted"

    st_halted: FactoryState = {"status": "halted", "iteration_count": 1, "max_iterations": 5}  # type: ignore
    assert factory_manager_node(st_halted)["status"] == "halted"

    st_running: FactoryState = {"status": "running", "iteration_count": 0, "max_iterations": 5, "milestone": "M28"}  # type: ignore
    assert factory_manager_node(st_running)["status"] == "running"

    sup_pass = supervisor_node({"test_results": {"passed": True}, "iteration_count": 1, "max_iterations": 5, "active_phase": "Phase 28"})  # type: ignore
    assert sup_pass["status"] == "phase_complete"

    sup_spin = supervisor_node({"test_results": {"passed": False}, "iteration_count": 5, "max_iterations": 5, "active_phase": "Phase 28"})  # type: ignore
    assert sup_spin["status"] == "halted"

    ll_spin = line_lead_node({"iteration_count": 5, "max_iterations": 5})  # type: ignore
    assert ll_spin["status"] == "halted"

    ll_norm = line_lead_node({"iteration_count": 1, "max_iterations": 5, "command_to_run": "pytest -v"})  # type: ignore
    assert ll_norm["iteration_count"] == 2
    assert ll_norm["command_to_run"] == "pytest -v"

    # 6. Test pure StateGraph and MemorySaver mechanics
    mem_saver = PureMemorySaver()
    mem_saver.put({"configurable": {"thread_id": "t1"}}, {"val": 10})
    assert mem_saver.get({"configurable": {"thread_id": "t1"}}) == {"val": 10}
    assert mem_saver.get({"configurable": {"thread_id": "none"}}) is None

    async def test_async_mem():
        await mem_saver.aput({"configurable": {"thread_id": "t2"}}, {"val": 20})
        res = await mem_saver.aget({"configurable": {"thread_id": "t2"}})
        assert res == {"val": 20}
    asyncio.run(test_async_mem())

    sg = StateGraph(dict)
    sg.add_node("step1", lambda s: {"step1": True})
    sg.add_node("step2", lambda s: {"step2": True})
    sg.set_entry_point("step1")
    sg.add_edge("step1", "step2")
    compiled = sg.compile(checkpointer=mem_saver)
    res_graph = compiled.invoke({"init": True}, config={"configurable": {"thread_id": "t_graph"}})
    assert res_graph.get("step1") is True
    assert res_graph.get("step2") is True


def test_llm_client():
    """Verifies GenericLLMClient, retry backoff, JSON parsing, and strip_secrets."""
    raw_text = "My OpenAI key is sk-1234567890abcdef1234567890 and Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9 and ghp_1234567890abcdef1234567890abcdef1234 and password = 'admin_password123'"
    sanitized = strip_secrets(raw_text)
    assert "sk-1234567890abcdef1234567890" not in sanitized
    assert "ghp_1234567890abcdef1234567890abcdef1234" not in sanitized
    assert "admin_password123" not in sanitized
    assert "[REDACTED_SECRET]" in sanitized

    assert strip_secrets(12345) == 12345  # type: ignore
    clean_text = "def add(a: int, b: int) -> int:\n    return a + b"
    assert strip_secrets(clean_text) == clean_text

    client = GenericLLMClient(api_key="mock-key", max_retries=3)
    json_block = "Here is the response:\n```json\n{\n  \"code_diff\": \"+ return a + b\",\n  \"test_command\": \"pytest test_calc.py\"\n}\n```\nHope that helps!"
    parsed = client._extract_json(json_block)
    assert parsed["code_diff"] == "+ return a + b"
    assert parsed["test_command"] == "pytest test_calc.py"

    raw_json = "{\"status\": \"ok\", \"count\": 42}"
    assert client._extract_json(raw_json) == {"status": "ok", "count": 42}

    with pytest.raises(json.JSONDecodeError):
        client._extract_json("not valid json at all")

    fake_response_content = json.dumps({
        "choices": [{
            "message": {
                "content": "```json\n{\"thought\": \"fixed\", \"code_diff\": \"fix\"}\n```"
            }
        }]
    }).encode("utf-8")

    mock_resp = MagicMock()
    mock_resp.read.return_value = fake_response_content
    mock_resp.__enter__.return_value = mock_resp

    with patch("urllib.request.urlopen", return_value=mock_resp):
        res = client.complete("system instruction", "user prompt", json_output=True)
        assert res["thought"] == "fixed"
        assert res["code_diff"] == "fix"

        res_text = client.complete("system instruction", "user prompt", json_output=False)
        assert "text" in res_text

    attempts = 0
    def mock_urlopen_retry(req, timeout=45):
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise urllib.error.HTTPError(req.full_url, 500, "Internal Server Error", {}, None)
        return mock_resp

    with patch("urllib.request.urlopen", side_effect=mock_urlopen_retry):
        with patch("time.sleep") as mock_sleep:
            res = client.complete("system", "user", json_output=True)
            assert res["thought"] == "fixed"
            assert attempts == 2
            assert mock_sleep.called

    def mock_urlopen_fail(req, timeout=45):
        raise urllib.error.HTTPError(req.full_url, 429, "Rate limit: key sk-1234567890abcdef1234567890 exceeded", {}, None)

    with patch("urllib.request.urlopen", side_effect=mock_urlopen_fail):
        with patch("time.sleep"):
            with pytest.raises(RuntimeError) as exc_info:
                client.complete("sys", "usr")
            err_str = str(exc_info.value)
            assert "LLM API failure after 3 attempts" in err_str
            assert "sk-1234567890abcdef1234567890" not in err_str
            assert "[REDACTED_SECRET]" in err_str
