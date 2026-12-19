"""
DarkOS Control Layer: Factory Runtime Engine
Manages LangGraph StateGraph instantiation, checkpointer persistence, and autonomous loop execution.
"""

import asyncio
import concurrent.futures
import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Union

from ..control import kill_switch
from ..control.boot_session import init_alignment_state
from ..control.checkpointer import CheckpointerFactory
from .executor import BaseExecutor, ExecutorFactory
from .executor_types import host_exec_allowed
from ..control.git import GitCommitter
from ..control.intent import IntentIngestor
from ..control.machinery import build_factory_machinery
from ..control.roles import FactoryState
from ..control.synthesizer import CodeSynthesizer


from .runtime_session import (  # noqa: F401  (re-exported for compatibility)
    FactoryConfigError,
    _apply_state_update,
    _find_budget_error,
    _finalize_session,
    _load_factory_isolation_cfg,
    _write_budget_halt_journal,
)


class FactoryRuntime:
    """Drives the autonomous Dark Software Factory state machine."""

    def __init__(
        self,
        target_dir: Union[Path, str],
        milestone: str = "M28",
        active_phase: str = "Phase 28",
        max_iterations: int = 5,
        db_url: Optional[str] = None,
        on_event: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        executor: Optional[BaseExecutor] = None,
        executor_kind: Optional[str] = None,
        image: Optional[str] = None,
        offline: Optional[bool] = None,
        memory_limit: Optional[str] = None,
        cpu_limit: Optional[str] = None,
        pids_limit: Optional[int] = None,
        read_only: Optional[bool] = None,
        read_only_mounts: Optional[Dict[Union[Path, str], str]] = None,
        cap_drop: Optional[List[str]] = None,
        upstream_protection: Optional[bool] = None,
        fallback_on_error: bool = False,
        allow_host: bool = False,
        llm_client: Optional[Any] = None,
        use_cow: Optional[bool] = None,
        cow_sync_on_success: Optional[bool] = None,
        user_mapping: Optional[str] = None,
        test_timeout: Optional[float] = None,
    ):
        self.target_dir = Path(target_dir).resolve()
        self.milestone = milestone
        self.active_phase = active_phase
        self.max_iterations = max_iterations
        self.db_url = db_url
        self.on_event = on_event or (lambda event, data: None)
        self.llm_client = llm_client
        self.test_timeout = test_timeout

        cfg_iso = _load_factory_isolation_cfg(self.target_dir)
        # Target-repo config is untrusted: it may tune resources/image but can never select
        # host execution, enable network, or relax hardening. Only explicit args / env can.
        cfg_kind = str(cfg_iso.get("executor") or "docker").strip().lower()
        if cfg_kind in ("subprocess", "local", "host") and not host_exec_allowed(allow_host):
            cfg_kind = "docker"
        self.executor = executor or ExecutorFactory.get_executor(
            kind=executor_kind or cfg_kind,
            image=image or cfg_iso.get("image") or "darkos/cvm:latest",
            offline=True if offline is None else offline,
            memory_limit=memory_limit or cfg_iso.get("memory_limit", "2g"),
            cpu_limit=cpu_limit or cfg_iso.get("cpu_limit", "2.0"),
            pids_limit=pids_limit or cfg_iso.get("pids_limit", 256),
            read_only=True if read_only is None else read_only,
            read_only_mounts=read_only_mounts,
            cap_drop=cap_drop,
            upstream_protection=True if upstream_protection is None else upstream_protection,
            fallback_on_error=fallback_on_error,
            allow_host=allow_host,
            use_cow=use_cow if use_cow is not None else cfg_iso.get("use_cow", False),
            cow_sync_on_success=cow_sync_on_success if cow_sync_on_success is not None else cfg_iso.get("cow_sync_on_success", False),
            user_mapping=user_mapping if user_mapping is not None else cfg_iso.get("user_mapping", "auto"),
        )
        self.checkpointer: Optional[Any] = None
        self.graph: Optional[Any] = None

    async def initialize(self) -> None:
        """Prepares checkpointer and compiles StateGraph."""
        self.checkpointer = await CheckpointerFactory.create(self.db_url)
        self.graph = build_factory_machinery(
            checkpointer=self.checkpointer,
            executor=self.executor,
            llm_client=self.llm_client,
        )

    def _resolve_intent(self, instruction: str) -> str:
        """Derives default milestone, phase, and instruction from planning state if needed."""
        has_planning = any((self.target_dir / p).is_file() for p in [
            "planning/STATE.md", ".planning/STATE.md", "planning/INTENT.md", ".planning/INTENT.md"
        ])
        if not has_planning:
            return instruction or "Execute autonomous TDD repair and verification loop"

        intent_ctx = IntentIngestor.extract_active_intent(self.target_dir)
        if self.milestone == "M28" and intent_ctx.milestone and intent_ctx.milestone != "M1":
            self.milestone = intent_ctx.milestone
        if self.active_phase == "Phase 28" and intent_ctx.active_phase and intent_ctx.active_phase != "Phase 1":
            self.active_phase = intent_ctx.active_phase
        if (not instruction or instruction == "Execute autonomous TDD repair and verification loop") and intent_ctx.instruction:
            return intent_ctx.instruction
        return instruction or "Execute autonomous TDD repair and verification loop"

    def _process_event(self, current_state: Dict[str, Any], event: Dict[str, Any]) -> None:
        """Flattens event processing across nodes."""
        for node_name, state_update in event.items():
            if isinstance(state_update, dict):
                _apply_state_update(current_state, node_name, state_update, self.on_event)

    async def execute(
        self,
        instruction: str = "",
        thread_id: str = "default_session",
        command_to_run: str = "",
        code_diff: str = "",
    ) -> FactoryState:
        """Executes the autonomous loop asynchronously to completion."""
        resolved_instr = self._resolve_intent(instruction)
        if not self.graph:
            await self.initialize()

        initial_state: FactoryState = init_alignment_state({  # type: ignore[assignment]
            "milestone": self.milestone,
            "active_phase": self.active_phase,
            "target_dir": str(self.target_dir),
            "instruction": resolved_instr,
            "code_diff": code_diff,
            "command_to_run": command_to_run,
            "test_results": {},
            "security_score": 100,
            "security_verdict": "pending",
            "security_violations": [],
            "errors": [],
            "iteration_count": 0,
            "max_iterations": self.max_iterations,
            "status": "running",
            "history": [],
        })
        test_timeout = getattr(self, "test_timeout", None)
        if test_timeout is not None:
            initial_state["test_timeout"] = test_timeout

        config = {"configurable": {"thread_id": thread_id}}
        current_state: Dict[str, Any] = dict(initial_state)

        halt = kill_switch.is_engaged(thread_id)
        if halt:
            current_state["status"] = "halted"
            current_state["errors"] = [f"Kill switch engaged: {halt.get('reason')} (clear with 'darkos swarm resume')"]
        else:
            async for event in self.graph.astream(initial_state, config=config):
                self._process_event(current_state, event)
                halt = kill_switch.is_engaged(thread_id)
                if halt:
                    current_state["status"] = "halted"
                    current_state.setdefault("errors", []).append(f"Kill switch engaged: {halt.get('reason')}")
                    break

        _finalize_session(current_state, self.target_dir, self.milestone, self.active_phase)
        return current_state  # type: ignore

    def run_sync(
        self,
        instruction: str = "",
        thread_id: str = "default_session",
        command_to_run: str = "",
        code_diff: str = "",
    ) -> FactoryState:
        """Synchronous runner for CLI and synchronous test invocations."""
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None

        if loop and loop.is_running():
            pool = concurrent.futures.ThreadPoolExecutor(max_workers=1)
            try:
                task = lambda: asyncio.run(self.execute(instruction, thread_id, command_to_run, code_diff))
                future = pool.submit(task)
                return future.result()
            finally:
                pool.shutdown(wait=False)
        return asyncio.run(self.execute(instruction, thread_id, command_to_run, code_diff))
