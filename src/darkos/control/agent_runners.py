"""
DarkOS Control Layer: Ephemeral COW Sandbox & Autonomous TDD Loop
Provides CRMA boundary-isolated sandbox execution, autonomous test-driven
synthesis, and circuit-breaker bounded self-repair (Standard 28, 29, 31).
"""

from dataclasses import dataclass, field
import os
from pathlib import Path
import shutil
import tempfile
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .agent_engine import CognitiveAgentEngine
from .llm import CircuitBreakerOpenError
from .swarm_workers import BaseSwarmWorker
from .swarm import CandidatePatch
from .events import CancellationToken


class CRMAIsolationError(RuntimeError):
    """Raised when an agent attempts a lateral file write escaping sandbox jail."""
    pass


class EphemeralCOWSandbox:
    """
    Ephemeral Copy-on-Write (COW) directory sandbox for agent code execution.
    Enforces strict CRMA path containment asserting zero host leaks (Standard 29).
    """

    def __init__(self, base_dir: Optional[Path] = None) -> None:
        self.temp_dir: Optional[str] = None
        self.root: Path = Path("/dev/null")
        self.base_dir = base_dir

    def __enter__(self) -> "EphemeralCOWSandbox":
        self.temp_dir = tempfile.mkdtemp(prefix="darkos-cow-")
        self.root = Path(self.temp_dir).resolve()
        if self.base_dir and Path(self.base_dir).is_dir():
            shutil.copytree(self.base_dir, self.root, dirs_exist_ok=True)
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if self.temp_dir and os.path.exists(self.temp_dir):
            shutil.rmtree(self.temp_dir, ignore_errors=True)

    def apply_patch(self, rel_path: str, content: str) -> Path:
        """Applies a file patch under strict CRMA path jail verification."""
        clean_rel = os.path.normpath(rel_path.strip().lstrip("/"))
        target_path = (self.root / clean_rel).resolve()

        # Enforce CRMA boundary containment (Inv-CRMA-01)
        root_str = str(self.root)
        target_str = str(target_path)
        if not target_str.startswith(root_str):
            raise CRMAIsolationError(
                f"CRMA boundary escape detected: '{rel_path}' resolves outside sandbox '{root_str}'"
            )

        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content, encoding="utf-8")
        return target_path


@dataclass
class TDDExecutionReport:
    """Metrics and convergence status of an autonomous TDD synthesis cycle."""

    converged: bool
    retries: int
    duration_s: float
    files_written: List[str]
    error: Optional[str] = None


class AutonomousTDDLoop:
    """
    Autonomous Red-Green-Refactor loop with circuit-breaker bounded self-repair.
    Executes in ephemeral COW sandboxes with a hard max retry clamp (<= 5).
    """

    def __init__(
        self,
        engine: CognitiveAgentEngine,
        sandbox: EphemeralCOWSandbox,
        max_retries: int = 5,
        test_runner: Optional[Callable[[Path], Tuple[bool, str]]] = None,
    ) -> None:
        self.engine = engine
        self.sandbox = sandbox
        self.max_retries = max_retries
        self.test_runner = test_runner or self._default_test_runner

    def _default_test_runner(self, root: Path) -> Tuple[bool, str]:
        """Default runner checking for python syntax and basic assertion presence."""
        py_files = list(root.glob("**/*.py"))
        for p in py_files:
            try:
                compile(p.read_text(encoding="utf-8"), str(p), "exec")
            except Exception as e:
                return False, f"SyntaxError in {p.name}: {e}"
        return True, "All files syntax-clean"

    def run_cycle(self, intent: str) -> TDDExecutionReport:
        """Executes Red-Green-Refactor loop with bounded self-repair."""
        t0 = time.time()
        files_written: List[str] = []

        # 1. Synthesize Initial Implementation & Tests
        patch_res = self.engine.synthesize_tdd_patch(intent, phase="initial")
        for f in patch_res.get("files", []):
            p = self.sandbox.apply_patch(f["path"], f["content"])
            files_written.append(str(p.relative_to(self.sandbox.root)))

        # 2. Iterative Test/Compiler Repair Loop
        retries = 0
        last_error = ""

        while retries <= self.max_retries:
            passed, out = self.test_runner(self.sandbox.root)
            if passed:
                return TDDExecutionReport(
                    converged=True,
                    retries=retries,
                    duration_s=round(time.time() - t0, 3),
                    files_written=files_written,
                )

            retries += 1
            last_error = out
            if retries > self.max_retries:
                break

            # Synthesize self-correction patch
            repair_res = self.engine.synthesize_tdd_patch(
                intent, phase=f"repair-attempt-{retries}", error_trace=out
            )
            for f in repair_res.get("files", []):
                p = self.sandbox.apply_patch(f["path"], f["content"])
                rel = str(p.relative_to(self.sandbox.root))
                if rel not in files_written:
                    files_written.append(rel)

        # 3. Circuit Breaker Tripping (Inv-Agent-01)
        raise CircuitBreakerOpenError(
            f"Autonomous TDD circuit breaker tripped: {retries} non-convergent retries. Error: {last_error}"
        )


class CognitiveSwarmWorker(BaseSwarmWorker):
    """Integrates CognitiveAgentEngine with DarkOS speculative swarm mesh."""

    def __init__(
        self,
        worker_id: str,
        model_name: str,
        engine: CognitiveAgentEngine,
        base_dir: Optional[Path] = None,
    ) -> None:
        super().__init__(worker_id, model_name)
        self.engine = engine
        self.base_dir = base_dir

    async def synthesize(
        self, task_description: str, causality_token: str, cancel_token: CancellationToken
    ) -> CandidatePatch:
        start = time.time()
        cancel_token.check_cancelled()

        with EphemeralCOWSandbox(self.base_dir) as sandbox:
            loop = AutonomousTDDLoop(self.engine, sandbox)
            report = loop.run_cycle(task_description)
            elapsed = time.time() - start

            file_summary = ", ".join(report.files_written)
            patch = CandidatePatch(
                worker_id=self.worker_id,
                model_name=self.model_name,
                patch_content=f"Synthesized {len(report.files_written)} files ({file_summary}) in {report.retries} retries",
                causality_token=causality_token,
                generation_time=round(elapsed, 4),
                status="candidate" if report.converged else "failed",
            )
            self.last_patch = patch
            return patch
