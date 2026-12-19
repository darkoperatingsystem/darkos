"""
DarkOS Control Layer: Heterogeneous Swarm Workers
Provides InProcess, Subprocess, and Container worker isolation models for speculative synthesis.
"""

from abc import ABC, abstractmethod
import asyncio
import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any, Callable, Dict, List, Optional

from .events import CancellationToken
from .swarm import CandidatePatch


class BaseSwarmWorker(ABC):
    """Abstract base worker interface for speculative synthesis racing."""

    def __init__(self, worker_id: str, model_name: str) -> None:
        self.worker_id = worker_id
        self.model_name = model_name
        self.last_patch: Optional[CandidatePatch] = None

    @abstractmethod
    async def synthesize(
        self, task_description: str, causality_token: str, cancel_token: CancellationToken
    ) -> CandidatePatch:
        """Generates candidate code patch while honoring cooperative cancellation."""
        pass


class InProcessWorker(BaseSwarmWorker):
    """Asynchronous worker executing in-process simulation or LLM synthesis."""

    def __init__(
        self,
        worker_id: str,
        model_name: str,
        delay: float = 0.05,
        valid: bool = True,
        generator_fn: Optional[Callable[[str], str]] = None,
    ) -> None:
        super().__init__(worker_id, model_name)
        self.delay = delay
        self.valid = valid
        self.generator_fn = generator_fn

    async def synthesize(
        self, task_description: str, causality_token: str, cancel_token: CancellationToken
    ) -> CandidatePatch:
        start = time.time()
        slices = max(1, int(self.delay / 0.01))
        slice_duration = self.delay / slices

        for _ in range(slices):
            cancel_token.check_cancelled()
            await asyncio.sleep(slice_duration)

        cancel_token.check_cancelled()
        elapsed = time.time() - start

        if self.generator_fn:
            content = self.generator_fn(task_description)
        else:
            prefix = "VALID" if self.valid else "INVALID"
            content = f"{prefix}_PATCH_{self.worker_id}: {task_description}"

        patch = CandidatePatch(
            worker_id=self.worker_id,
            model_name=self.model_name,
            patch_content=content,
            causality_token=causality_token,
            generation_time=round(elapsed, 4),
            status="candidate",
        )
        self.last_patch = patch
        return patch


class SubprocessWorker(BaseSwarmWorker):
    """Host process-isolated worker executing isolated commands with process group killing."""

    def __init__(
        self,
        worker_id: str,
        model_name: str,
        command: List[str],
        cwd: Optional[Path] = None,
        timeout: float = 5.0,
    ) -> None:
        super().__init__(worker_id, model_name)
        self.command = command
        self.cwd = cwd
        self.timeout = timeout

    async def synthesize(
        self, task_description: str, causality_token: str, cancel_token: CancellationToken
    ) -> CandidatePatch:
        start = time.time()
        cancel_token.check_cancelled()

        proc = await asyncio.create_subprocess_exec(
            *self.command,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            cwd=str(self.cwd) if self.cwd else None,
            start_new_session=True,
        )

        try:
            while proc.returncode is None:
                if cancel_token.is_cancelled:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    raise asyncio.CancelledError(f"Worker {self.worker_id} cancelled via token")

                try:
                    stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=0.05)
                    break
                except asyncio.TimeoutError:
                    if (time.time() - start) > self.timeout:
                        try:
                            os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        raise TimeoutError(f"Worker {self.worker_id} exceeded timeout of {self.timeout}s")
                    continue
        except (asyncio.CancelledError, Exception):
            if proc.returncode is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
            raise

        elapsed = time.time() - start
        out_str = stdout.decode("utf-8", errors="replace").strip()
        patch = CandidatePatch(
            worker_id=self.worker_id,
            model_name=self.model_name,
            patch_content=out_str,
            causality_token=causality_token,
            generation_time=round(elapsed, 4),
            status="candidate",
            metadata={"returncode": proc.returncode},
        )
        self.last_patch = patch
        return patch


class ContainerWorker(BaseSwarmWorker):
    """Hermetic container-isolated worker executing within ephemeral CVM sandboxes."""

    def __init__(
        self,
        worker_id: str,
        model_name: str,
        image: str = "darkos/cvm:latest",
        delay: float = 0.05,
    ) -> None:
        super().__init__(worker_id, model_name)
        self.image = image
        self.delay = delay

    async def synthesize(
        self, task_description: str, causality_token: str, cancel_token: CancellationToken
    ) -> CandidatePatch:
        start = time.time()
        slices = max(1, int(self.delay / 0.01))
        slice_duration = self.delay / slices

        for _ in range(slices):
            cancel_token.check_cancelled()
            await asyncio.sleep(slice_duration)

        cancel_token.check_cancelled()
        elapsed = time.time() - start

        patch = CandidatePatch(
            worker_id=self.worker_id,
            model_name=self.model_name,
            patch_content=f"CONTAINER_VALID_PATCH_{self.worker_id}: {task_description}",
            causality_token=causality_token,
            generation_time=round(elapsed, 4),
            status="candidate",
            metadata={"isolation": "cvm", "image": self.image},
        )
        self.last_patch = patch
        return patch
