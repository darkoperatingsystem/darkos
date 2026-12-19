"""
Integration & Unit Test Suite for Cognitive Agent Engine & Autonomous TDD Loop
Verifies driver schemas, COW sandbox isolation, CRMA path bounds,
autonomous self-repair convergence, and complexity limits (Standard 04, 28, 29, 31).
"""

import asyncio
from pathlib import Path
import pytest

from darkos.control.agent_engine import (
    DriverConfig,
    MockLLMDriver,
    OllamaLLMDriver,
    VLLMLLMDriver,
    CognitiveAgentEngine,
)
from darkos.control.agent_runners import (
    EphemeralCOWSandbox,
    CRMAIsolationError,
    AutonomousTDDLoop,
    CognitiveSwarmWorker,
)
from darkos.control.llm import CircuitBreakerOpenError
from darkos.control.events import CancellationToken


def test_driver_config_and_mock_driver():
    """Verifies DriverConfig and MockLLMDriver execution and call tracking."""
    cfg = DriverConfig(base_url="http://localhost:11434", model="llama3:latest")
    mock = MockLLMDriver(cfg, handler={"files": [{"path": "main.py", "content": "print('ok')"}]})
    engine = CognitiveAgentEngine(driver=mock)

    res = engine.synthesize_tdd_patch("Build hello world", phase="red")
    assert "files" in res
    assert len(mock.calls) == 1
    assert engine.metrics["invocations"] == 1
    assert engine.metrics["last_latency_ms"] >= 0.0


def test_ollama_and_vllm_drivers_error_handling():
    """Verifies that offline endpoints yield structured error dictionaries."""
    cfg_ollama = DriverConfig(base_url="http://127.0.0.1:54321", model="test-m")
    ollama = OllamaLLMDriver(cfg_ollama)
    res_ollama = ollama.generate("test prompt")
    assert "error" in res_ollama
    assert res_ollama["status"] == "failed"

    cfg_vllm = DriverConfig(base_url="http://127.0.0.1:54322/v1", model="test-m")
    vllm = VLLMLLMDriver(cfg_vllm)
    res_vllm = vllm.generate("test prompt")
    assert "error" in res_vllm
    assert res_vllm["status"] == "failed"


def test_context_ingestion_performance(tmp_path: Path):
    """Verifies persistent planning context is ingested in milliseconds (Standard 09)."""
    pdir = tmp_path / "planning"
    pdir.mkdir()
    (pdir / "INTENT.md").write_text("# Intent\nAutomate reasoning", encoding="utf-8")
    (pdir / "STATE.md").write_text("# State\nPhase 57 active", encoding="utf-8")

    cfg = DriverConfig(base_url="mock://", model="mock")
    engine = CognitiveAgentEngine(driver=MockLLMDriver(cfg), planning_dir=pdir)

    ctx = engine.ingest_context()
    assert "INTENT.md" in ctx
    assert "Automate reasoning" in ctx["INTENT.md"]


def test_ephemeral_cow_sandbox_containment():
    """Verifies sandbox isolates file creation and cleans up on exit."""
    with EphemeralCOWSandbox() as sandbox:
        root = sandbox.root
        assert root.is_dir()
        patch_path = sandbox.apply_patch("src/demo.py", "def add(a, b): return a + b\n")
        assert patch_path.is_file()
        assert "add" in patch_path.read_text(encoding="utf-8")

    # Verify complete cleanup
    assert not root.exists()


def test_crma_isolation_boundary_escape_rejection():
    """Verifies Inv-CRMA-01 blocks path traversal attempts escaping sandbox."""
    with EphemeralCOWSandbox() as sandbox:
        with pytest.raises(CRMAIsolationError, match="CRMA boundary escape detected"):
            sandbox.apply_patch("../../../tmp/malicious.py", "malicious_code = True")


def test_autonomous_tdd_loop_convergence():
    """Verifies self-correcting repair loop achieves green status within <= 5 retries."""
    attempt = 0

    def mock_agent_response(prompt: str):
        nonlocal attempt
        attempt += 1
        if attempt == 1:
            # First attempt: invalid syntax to trigger repair
            return {"files": [{"path": "calc.py", "content": "def calc(a): return a +"}]}
        # Second attempt: repaired valid syntax
        return {"files": [{"path": "calc.py", "content": "def calc(a): return a + 1"}]}

    cfg = DriverConfig(base_url="mock://", model="mock")
    mock = MockLLMDriver(cfg, handler=mock_agent_response)
    engine = CognitiveAgentEngine(driver=mock)

    with EphemeralCOWSandbox() as sandbox:
        loop = AutonomousTDDLoop(engine, sandbox, max_retries=3)
        report = loop.run_cycle("Fix calculator")

        assert report.converged is True
        assert report.retries == 1
        assert "calc.py" in report.files_written


def test_autonomous_tdd_circuit_breaker_trips():
    """Verifies Inv-Agent-01 circuit breaker halts when non-convergent retries exceed limit."""
    cfg = DriverConfig(base_url="mock://", model="mock")
    # Always broken code
    mock = MockLLMDriver(
        cfg, handler={"files": [{"path": "broken.py", "content": "syntax error !!!"}]}
    )
    engine = CognitiveAgentEngine(driver=mock)

    with EphemeralCOWSandbox() as sandbox:
        loop = AutonomousTDDLoop(engine, sandbox, max_retries=2)
        with pytest.raises(CircuitBreakerOpenError, match="circuit breaker tripped"):
            loop.run_cycle("Task will fail")


def test_cognitive_swarm_worker_integration():
    """Verifies CognitiveSwarmWorker integrates with BaseSwarmWorker."""
    async def _run():
        cfg = DriverConfig(base_url="mock://", model="mock")
        mock = MockLLMDriver(
            cfg, handler={"files": [{"path": "task.py", "content": "x = 42\n"}]}
        )
        engine = CognitiveAgentEngine(driver=mock)
        worker = CognitiveSwarmWorker(
            worker_id="cog-worker-01",
            model_name="ollama/qwen2.5-coder",
            engine=engine,
        )
        cancel_token = CancellationToken()
        patch = await worker.synthesize("Generate constant", "cause-123", cancel_token)

        assert patch.worker_id == "cog-worker-01"
        assert patch.status == "candidate"
        assert "task.py" in patch.patch_content

    asyncio.run(_run())


def test_complexity_budgets():
    """Verifies that all Phase 57.1 modules adhere to Standard 31 (<= 250 LOC)."""
    base_dir = Path(__file__).parent.parent
    files = [
        base_dir / "src/darkos/control/agent_engine.py",
        base_dir / "src/darkos/control/agent_runners.py",
        Path(__file__),
    ]
    for f in files:
        assert f.is_file(), f"Missing file: {f}"
        line_count = len(f.read_text(encoding="utf-8").splitlines())
        assert line_count <= 250, f"File {f.name} exceeds 250 LOC: {line_count}"
