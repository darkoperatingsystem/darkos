"""DarkOS Control Layer: Top-level 5-phase Spec-to-Ship Pipeline Orchestrator."""

from datetime import datetime, timezone
from pathlib import Path
import secrets
import time
from typing import Any, Callable, Dict, List, Optional, Set, Union

from .alignment_wiring import ALIGNMENT_GATE_PATHS, PipelineAlignment
from .budget import BudgetExceededError, BudgetTracker
from .pipeline_helpers import _invoke_compat, _run_coro, _serialize_dag, _serialize_worker_result
from .plan_amend import PlanAmender, TimeFeasibility, amend_from_results, ready_tasks, spec_req_ids, spec_req_texts
from .plan_steer import ConstraintSource, PlanSteering, plan_snapshot
from .plan_slices import cumulative_slice
from .planner_dag import PlannerNode, TaskDAG, TaskNode
from .anchored_spec import ingest_anchored_spec, read_intent_text
from .spec_gate import SpecGate
from .test_synth import SpecTestSynthesizer, TestLockManifest, TestLockViolationError, commit_locked_tests
from ..evolve.gate_lock import GateLockViolationError, ImmutableGateLock
from ..evolve.models import RunTelemetryRecord
from ..evolve.policy_adapter import PolicyAdapter
from ..evolve.self_mod_guard import SelfModificationGuard
from ..evolve.telemetry_miner import TelemetryMiner
from ..isolation.executor import BaseExecutor, ExecutorFactory, host_exec_allowed


class ShipPipeline:
    """Orchestrates Phases 1-5: SpecGate -> PlannerNode -> SpecTestSynthesizer -> WorktreeSwarm -> ReleasePackager."""

    def __init__(
        self, ambiguity_threshold: float = 0.25, allow_mock_smt: bool = False, llm_client: Any = None,
        executor: Optional[BaseExecutor] = None, executor_kind: str = "subprocess",
        budget: Optional[BudgetTracker] = None, max_concurrency: int = 4, sign: bool = True,
        on_event: Optional[Callable[[str, Dict[str, Any]], None]] = None,
        enforce_gate_lock: bool = True, use_adaptive_policy: bool = True, record_telemetry: bool = False,
        test_cmd: str = "", test_timeout: Optional[float] = None, alignment_repair_fn: Optional[Callable[..., Any]] = None,
        profile: Any = None, steer_source: Optional[ConstraintSource] = None,
    ) -> None:
        self.steer_source = steer_source
        self.ambiguity_threshold, self.allow_mock_smt, self.llm_client = ambiguity_threshold, allow_mock_smt, llm_client
        self.executor, self.executor_kind, self.test_cmd, self.test_timeout = executor, executor_kind, test_cmd, test_timeout
        self.budget, self.max_concurrency, self.sign = budget or BudgetTracker(), max_concurrency, sign
        self.on_event, self.enforce_gate_lock = on_event, enforce_gate_lock
        self.use_adaptive_policy, self.record_telemetry = use_adaptive_policy, record_telemetry
        self.alignment_repair_fn = alignment_repair_fn
        if profile is None:
            from ..langs.registry import get_default_profile
            profile = get_default_profile()
        self.profile = profile
        if not self.test_cmd:
            self.test_cmd = profile.test_cmd()

    def _emit(self, node: str, payload: Dict[str, Any]) -> None:
        if self.on_event is not None:
            self.on_event(node, payload)

    def _record_run(self, root: Path, state: Dict[str, Any], started: float) -> None:
        if not self.record_telemetry:
            return
        passed = state.get("status") == "shipped"
        TelemetryMiner.record_run(root, RunTelemetryRecord(
            source="ship_pipeline", timestamp=datetime.now(timezone.utc).isoformat(),
            milestone=str(state.get("milestone", "")), phase=str(state.get("active_phase", "")),
            passed=passed, exit_code=0 if passed else 1,
            duration_seconds=round(time.monotonic() - started, 4),
            tokens_used=sum(int(r.get("tokens_used", 0)) for r in state.get("worktree_results", [])),
            ambiguity_score=state.get("ambiguity_score"),
            failure_reasons=[] if passed else [str(state.get("status", "halted"))],
        ))

    def _budget_gate(self, state: Dict[str, Any], next_phase: int, root: Any, started: Any) -> Optional[Dict[str, Any]]:
        """Return a clean halt result if the run budget is exhausted before `next_phase` starts."""
        check = getattr(self.budget, "check", None)
        if check is None:
            return None
        try:
            check()
        except BudgetExceededError as exc:
            return self._halt(
                state, [str(exc)], history_msg=f"Phase {next_phase} halted: {exc}", root=root, started=started
            )
        return None

    def _halt(
        self, state: Dict[str, Any], errors: List[str], status: str = "halted",
        history_msg: Optional[str] = None, root: Optional[Path] = None, started: Optional[float] = None,
    ) -> Dict[str, Any]:
        state["status"] = status
        state["errors"] = list(errors)
        if history_msg:
            state.setdefault("history", []).append(history_msg)
        if root is not None and started is not None:
            self._record_run(root, state, started)
        return state

    def run(self, repo_path: Union[Path, str], milestone: str = "M1", phase: str = "Phase 1", instruction: str = "") -> Dict[str, Any]:
        """Execute all 5 Spec-to-Ship phases and return a FactoryState-compatible dict."""
        started = time.monotonic()
        root = Path(repo_path).resolve()
        state: Dict[str, Any] = {
            "milestone": milestone, "active_phase": phase, "target_dir": str(root), "instruction": instruction,
            "status": "running", "errors": [], "history": [], "test_results": {},
        }

        align, align_errs = PipelineAlignment.load(root, self._emit, self.alignment_repair_fn)
        if align_errs:
            return self._halt(state, align_errs, history_msg="Halted: intent anchor failed verification.", root=root, started=started)
        emit = align.observer if align else self._emit
        extra = ALIGNMENT_GATE_PATHS if align else None

        eff_ambiguity, eff_concurrency = self.ambiguity_threshold, self.max_concurrency
        if self.use_adaptive_policy and (root / "planning/adaptive_policy.json").is_file():
            policy = PolicyAdapter.load_policy(root)
            eff_ambiguity = min(self.ambiguity_threshold, policy.ambiguity_threshold)
            eff_concurrency = min(self.max_concurrency, policy.max_wave_concurrency)
            state["adaptive_policy"] = policy.to_dict()

        # Phase 1: Spec Ingestion, Ambiguity Gate & SMT Verification
        gate = SpecGate(ambiguity_threshold=eff_ambiguity, allow_mock_smt=self.allow_mock_smt)
        if align:  # anchored: derive the spec through the refiner's path so spec_hash inputs are identical (instruction is ignored)
            spec = ingest_anchored_spec(gate, root, read_intent_text(root))[0]
        else:
            spec = gate.ingest_and_score(root, instruction=instruction, llm_client=self.llm_client)
        state["milestone"], state["active_phase"], state["ambiguity_score"] = spec.milestone or milestone, spec.phase or phase, spec.ambiguity_score
        emit("spec_gate", {"ambiguity_score": spec.ambiguity_score, "findings": len(spec.findings)})

        if spec.ambiguity_score > eff_ambiguity:
            reasons = [f.reason for f in spec.findings] or [f"Ambiguity score {spec.ambiguity_score} exceeds threshold."]
            return self._halt(state, reasons, status="spec_ambiguous", history_msg="Phase 1 halted: spec ambiguous.", root=root, started=started)

        spec = gate.verify_invariants(spec)
        if not spec.smt_verified:
            reasons = [f.reason for f in spec.findings if f.severity == "blocker"] or ["SMT invariant verification failed."]
            return self._halt(state, reasons, history_msg="Phase 1 halted: SMT invariant verification failed.", root=root, started=started)
        state["history"].append(f"Phase 1 passed: ambiguity={spec.ambiguity_score:.2f}, smt_verified=True")
        halted = self._budget_gate(state, 2, root, started)  # B1.2: enforce budget between phases
        if halted is not None:
            return halted

        hmac_key: Optional[bytes] = None
        gate_lock = None
        if self.enforce_gate_lock:
            hmac_key = secrets.token_bytes(32)
            gate_lock = ImmutableGateLock.capture(root, extra_paths=extra, hmac_key=hmac_key)
            state["gate_lock_sha256"] = gate_lock.manifest_sha256

        # Phase 2: Planner Node & Disjoint Task DAG
        try:
            dag = PlannerNode(profile=self.profile).plan(spec, llm_client=self.llm_client)
        except (RuntimeError, ValueError) as exc:
            return self._halt(state, [str(exc)], history_msg=f"Phase 2 halted: {exc}", root=root, started=started)
        state["spec_hash"], state["task_dag"] = dag.spec_hash, _serialize_dag(dag)
        if align and (mismatch := align.check_spec_hash(dag.spec_hash)):
            return self._halt(state, mismatch, history_msg="Phase 2 halted: anchor/spec hash mismatch.", root=root, started=started)
        dag_errors = dag.validate_disjoint_waves()
        emit("planner_dag", {"spec_hash": dag.spec_hash, "tasks": len(dag.nodes), "errors": dag_errors})
        if self.enforce_gate_lock:
            gate_errors = SelfModificationGuard.validate_dag_for_self_mod(dag)
            if gate_errors:
                return self._halt(state, gate_errors, status="gate_lock_violation", history_msg="Phase 2 halted: gate lock violation.", root=root, started=started)
        if dag_errors:
            return self._halt(state, dag_errors, history_msg="Phase 2 halted: TaskDAG validation failed.", root=root, started=started)
        waves: List[List[TaskNode]] = dag.topological_waves()
        self._emit("plan_graph", plan_snapshot(dag, set()))
        state["history"].append(f"Phase 2 passed: {len(dag.nodes)} task(s) across {len(waves)} wave(s).")
        halted = self._budget_gate(state, 3, root, started)  # B1.2: enforce budget between phases
        if halted is not None:
            return halted

        # Phase 3: Spec-Driven Test Synthesis & Red Baseline Lock
        exec_engine = self.executor or ExecutorFactory.get_executor(
            kind=self.executor_kind,
            allow_host=host_exec_allowed(),
            image=getattr(self.profile, "sandbox_image", None) or "darkos/cvm:latest",
            profile=self.profile,
        )
        allow_sim = getattr(self.llm_client, "provider", None) == "mock"
        synth = SpecTestSynthesizer(profile=self.profile, allow_simulated_red=allow_sim)
        try:
            test_paths = synth.synthesize_tests(root, spec, dag=dag, llm_client=self.llm_client)
            lock: TestLockManifest = _invoke_compat(
                synth.verify_red_baseline, root, test_paths, executor=exec_engine, timeout_seconds=self.test_timeout,
            )
        except Exception as exc:
            return self._halt(state, [str(exc)], history_msg=f"Phase 3 halted: {exc}", root=root, started=started)

        state["test_lock_hashes"] = dict(lock.hashes)
        emit("test_synth", {"locked_files": len(lock.hashes), "red_failed": lock.red_failed_count})
        state["history"].append(f"Phase 3 passed: {len(lock.hashes)} test file(s) locked, red_failed={lock.red_failed_count}.")
        # Commit locked tests so Phase 4 merges are not blocked by an untracked/dirty tree.
        commit_locked_tests(root, lock)
        halted = self._budget_gate(state, 4, root, started)  # B1.2: enforce budget between phases
        if halted is not None:
            return halted

        if self.enforce_gate_lock:
            if gate_lock is not None and gate_lock.hashes:
                # Phase 3 intentionally rewrites acceptance tests. Pre-P3 capture may already
                # include those paths from a prior run; allow content change (sha256_mismatch)
                # and brand-new synth files (unexpected_gate_file) for locked synth paths only.
                synth_paths = {Path(p).as_posix() for p in lock.hashes}
                _ok_synth = {"unexpected_gate_file", "sha256_mismatch"}
                pre_p3 = [
                    v for v in ImmutableGateLock.verify(root, gate_lock, hmac_key=hmac_key)
                    if not (v.path in synth_paths and v.reason in _ok_synth)
                ]
                if pre_p3:
                    return self._halt(state, [f"{v.path}: {v.reason}" for v in pre_p3], status="gate_lock_violation", history_msg="Phase 3 halted: gate lock violation.", root=root, started=started)
            gate_lock = ImmutableGateLock.capture(root, extra_paths=extra, hmac_key=hmac_key)
            state["gate_lock_sha256"] = gate_lock.manifest_sha256

        # Phase 4: Worktree Swarm Execution & Deterministic Wave Merge
        from .worktree_swarm import WorktreeSwarmRunner
        from .worktree_merge import WorktreeMerger

        # B1.3: workers get a phase-child of the shared budget (55% share by default)
        try:
            from .run_budget import RunBudget as _RB
            if isinstance(self.budget, _RB):
                workers_budget: Any = self.budget.reserve("workers", 0.55)
            else:
                workers_budget = self.budget
        except ImportError:
            workers_budget = self.budget

        runner = _invoke_compat(
            WorktreeSwarmRunner, repo_path=root, executor=exec_engine, llm_client=self.llm_client,
            per_worker_budget=workers_budget, max_concurrency=eff_concurrency,
            test_cmd=self.test_cmd, test_timeout=self.test_timeout, keep_worktrees=bool(align),
            profile=self.profile, plan_rev=getattr(dag, "plan_rev", 1), trailer_ctx=align,
        )
        # Construct without kwargs: WorktreeMerger has no __init__ profile arg;
        # profile is passed to merge_wave (filtered by _invoke_compat when unsupported).
        # Bare WorktreeMerger() also keeps test stubs that define _Merger() working.
        merger = WorktreeMerger()
        target_branch = f"factory/{state['milestone']}-{state['active_phase'].replace(' ', '-')}"
        all_results: List[Dict[str, Any]] = []
        merged_tasks: List[TaskNode] = []
        done: Set[str] = set()
        feasibility = TimeFeasibility(self.budget)
        req_ids = spec_req_ids(self.profile, spec, dag)
        amender = PlanAmender(req_ids, req_texts=spec_req_texts(self.profile, spec), feasibility=feasibility)
        steering = PlanSteering(self.steer_source, req_ids)
        wave_idx = -1

        def adopt(new_dag: TaskDAG) -> TaskDAG:
            new_dag = steering.stamp(new_dag, done)
            state["task_dag"] = _serialize_dag(new_dag)
            state["history"].append(f"Plan amended to rev {new_dag.plan_rev}: {new_dag.reason}")
            runner.plan_rev = new_dag.plan_rev
            self._emit("plan_graph", plan_snapshot(new_dag, done))
            return new_dag

        while True:
            if (steered := steering.poll(dag, done, emit)) is not None:
                dag = adopt(steered)
            if not (wave := ready_tasks(dag, done)):
                break
            wave_idx += 1
            if align:
                align.begin_wave(wave)
            results = _run_coro(_invoke_compat(runner.execute_wave, wave, spec, lock, gate_lock=gate_lock))
            all_results.extend(_serialize_worker_result(r) for r in results)
            feasibility.note(getattr(r, "duration_seconds", 0.0) for r in results)
            try:
                failed = [r for r in results if not getattr(r, "tests_passed", False)]
                if failed:
                    errs = [getattr(r, "error", None) or f"Task {getattr(r, 'task_id', '?')} failed tests" for r in failed]
                    new_dag, amend_notes = amend_from_results(amender, dag, failed, done, emit)
                    if new_dag is None:
                        state["worktree_results"] = all_results
                        is_gate_err = any("gate lock violation" in e.lower() or "immutable gate" in e.lower() for e in errs)
                        status = "gate_lock_violation" if is_gate_err else "halted"
                        return self._halt(state, errs + amend_notes, status=status, history_msg=f"Phase 4 halted at wave {wave_idx}: {status}.", root=root, started=started)
                    dag = adopt(new_dag)
                green = [r for r in results if getattr(r, "tests_passed", False)]
                green_ids = {getattr(r, "task_id", "") for r in green}
                green_wave = [n for n in wave if n.task_id in green_ids]
                if align and green and (align_halt := align.evaluate_wave(dag, green_wave, green, lock, gate_lock, hmac_key)):
                    state["worktree_results"], state["alignment_verdict"] = all_results, align.verdict
                    emit("worktree_swarm", {"wave": wave_idx, "workers": len(results), "merged": False, "verdict": "off_course", "errors": align_halt})
                    return self._halt(state, align_halt, history_msg=f"Phase 4 halted at wave {wave_idx}: alignment off_course.", root=root, started=started)
                if align and green and hasattr(runner, "commit_repairs"):
                    runner.commit_repairs(green)  # repaired files must reach the task branch before merge
            finally:
                if align and hasattr(runner, "cleanup_worktrees"):
                    runner.cleanup_worktrees(results)
            if not green:
                continue  # every task in the wave was requeued by the amendment
            done |= green_ids
            merged_tasks.extend(green_wave)
            final_wave = len(done) == len(dag.nodes)
            merge_slice = None if (final_wave or self.test_cmd) else cumulative_slice(merged_tasks, lock, self.profile)
            merge_report = _invoke_compat(
                merger.merge_wave, root, target_branch, green, lock,
                executor=exec_engine, gate_lock=gate_lock, gate_hmac_key=hmac_key,
                test_cmd=self.test_cmd, test_timeout=self.test_timeout, budget=self.budget,
                profile=self.profile, test_selectors=merge_slice, plan_rev=getattr(dag, "plan_rev", 1), trailer_ctx=align,
            )
            emit("worktree_swarm", {"wave": wave_idx, "workers": len(results), "merged": True, "merged_tasks": sorted(green_ids),
                                    **({"verdict": align.verdict} if align else {})})
            conflicts = getattr(merge_report, "conflicts", None)
            if conflicts or getattr(merge_report, "success", True) is False:
                state["worktree_results"] = all_results
                err = getattr(merge_report, "error", None) or f"Wave {wave_idx} merge conflict: {conflicts}"
                status = "gate_lock_violation" if getattr(merge_report, "lock_intact", True) is False and "gate lock" in err.lower() else "halted"
                return self._halt(state, [err], status=status, history_msg=f"Phase 4 halted: {status}.", root=root, started=started)
            amender.note_progress(len(green))

        state["worktree_results"] = all_results
        try:
            SpecTestSynthesizer.assert_lock_intact(root, lock)
        except TestLockViolationError as exc:
            return self._halt(state, [str(exc)], history_msg=f"Phase 4 halted: {exc}", root=root, started=started)

        if self.enforce_gate_lock and gate_lock is not None:
            try:
                ImmutableGateLock.assert_intact(root, gate_lock, hmac_key=hmac_key)
            except GateLockViolationError as exc:
                return self._halt(state, [str(exc)], status="gate_lock_violation", history_msg=f"Phase 4 halted: {exc}", root=root, started=started)

        # Phase 5: Post-Build Ontology, Compliance & Release Packaging
        from .release_packager import ReleasePackager

        test_results = {
            "passed": True, "exit_code": 0,
            "red_green": {"red_failed": lock.red_failed_count, "green_passed": lock.red_failed_count, "green_failed": 0},
        }
        state["test_results"] = test_results
        pkg_kw: Dict[str, Any] = {"alignment": align.package_alignment()} if align else {}
        report = _invoke_compat(ReleasePackager().package, root, milestone=state["milestone"], phase=state["active_phase"], test_results=test_results, sign=self.sign, **pkg_kw)
        emit("release_packager", {"branch": report.branch, "commit_sha": report.commit_sha, "errors": report.errors})
        if report.errors:
            return self._halt(state, list(report.errors), history_msg="Phase 5 halted: release packaging failed.", root=root, started=started)

        state["status"], state["branch"], state["commit_sha"] = "shipped", report.branch, report.commit_sha
        state["history"].append(f"Phase 5 passed: shipped on {report.branch} ({report.commit_sha}).")
        self._record_run(root, state, started)
        return state
