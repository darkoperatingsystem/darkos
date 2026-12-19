"""Concurrent Wave Execution Engine & Task Pipeline (Phase 45.2).

Dispatches tasks across Poset waves with intra-wave parallelism (ThreadPoolExecutor),
strict inter-wave barriers, timeout enforcement, and fail-fast circuit breaking.
"""

import os
import shlex
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from ..isolation.executor import ExecutorFactory, IsolationUnavailable, host_exec_allowed
from ..state_paths import darkos_paths
from .scheduler import PosetWave, PosetWaveScheduler, WaveSchedulePlan
from .workspace import WorkspaceTopologyMapper


@dataclass
class TaskDefinition:
    """Configuration contract for a task dispatched across the Poset mesh."""
    command: str
    name: str = "task"
    description: str = ""
    timeout_seconds: int = 60
    env: Optional[Dict[str, str]] = None
    continue_on_error: bool = False
    max_concurrency: int = 4
    sandbox: Optional[Dict[str, Any]] = None


@dataclass
class RepoTaskResult:
    """Execution telemetry and exit state for a single repository task."""
    repo_name: str
    domain: str
    wave_index: int
    success: bool
    return_code: int = 0
    stdout: str = ""
    stderr: str = ""
    duration_seconds: float = 0.0
    error_message: Optional[str] = None
    skipped: bool = False


@dataclass
class WaveExecutionReport:
    """Aggregated execution summary across all scheduled Poset waves."""
    task_name: str
    total_waves: int
    waves_executed: int
    total_repos: int
    succeeded_count: int
    failed_count: int
    skipped_count: int
    results: List[RepoTaskResult] = field(default_factory=list)
    duration_seconds: float = 0.0
    aborted_early: bool = False
    abort_reason: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "task_name": self.task_name,
            "total_waves": self.total_waves,
            "waves_executed": self.waves_executed,
            "total_repos": self.total_repos,
            "succeeded_count": self.succeeded_count,
            "failed_count": self.failed_count,
            "skipped_count": self.skipped_count,
            "duration_seconds": round(self.duration_seconds, 4),
            "aborted_early": self.aborted_early,
            "abort_reason": self.abort_reason,
            "results": [
                {
                    "repo_name": r.repo_name,
                    "domain": r.domain,
                    "wave_index": r.wave_index,
                    "success": r.success,
                    "return_code": r.return_code,
                    "duration_seconds": round(r.duration_seconds, 4),
                    "skipped": r.skipped,
                    "error_message": r.error_message,
                }
                for r in self.results
            ],
        }


class WaveTaskExecutor:
    """Executes wave-partitioned tasks across sovereign repository boundaries."""

    def __init__(
        self,
        mapper: Optional[WorkspaceTopologyMapper] = None,
        scheduler: Optional[PosetWaveScheduler] = None,
        ecosystem_root: Optional[Path] = None,
    ) -> None:
        self.mapper = mapper or WorkspaceTopologyMapper()
        self.scheduler = scheduler or PosetWaveScheduler(self.mapper)
        self.ecosystem_root = (ecosystem_root or darkos_paths().ecosystem_root).resolve()

    def resolve_repo_dir(self, repo_name: str, domain: str) -> Path:
        """Resolves local absolute filesystem path for a repository."""
        if repo_name in ("local", "self", "."):
            return Path.cwd().resolve()
        canonical = self.mapper.get_canonical_name(repo_name)
        candidate = (self.ecosystem_root / domain / canonical).resolve()
        if candidate.exists():
            return candidate
        flat = (self.ecosystem_root / canonical).resolve()
        if flat.exists():
            return flat
        return candidate

    def execute_repo_task(
        self, repo_name: str, domain: str, wave_index: int, task_def: TaskDefinition, dry_run: bool = False
    ) -> RepoTaskResult:
        """Executes a single repository task in isolation."""
        t0 = time.time()
        repo_dir = self.resolve_repo_dir(repo_name, domain)
        if dry_run:
            return RepoTaskResult(
                repo_name, domain, wave_index, True, 0,
                stdout=f"[DRY RUN] Would execute '{task_def.command}' in {repo_dir}",
                duration_seconds=round(time.time() - t0, 4),
            )
        if not repo_dir.exists() or not repo_dir.is_dir():
            return RepoTaskResult(
                repo_name, domain, wave_index, False, -1,
                error_message=f"Repository directory does not exist: {repo_dir}",
                duration_seconds=round(time.time() - t0, 4),
            )

        cmd = task_def.command.format(
            repo_name=repo_name, domain=domain, repo_path=str(repo_dir), ecosystem_root=str(self.ecosystem_root)
        )
        env = os.environ.copy()
        if task_def.env:
            env.update(task_def.env)

        try:
            # Never use a shell: parse into argv; unquoted shell operators are rejected.
            lexer = shlex.shlex(cmd, posix=True, punctuation_chars=True)
            lexer.whitespace_split = True
            args = list(lexer)
            if any(t and set(t) <= set("();<>|&") for t in args):
                return RepoTaskResult(
                    repo_name, domain, wave_index, False, -1,
                    error_message="Shell operators (| & ; < >) are not supported; "
                    "commands run without a shell. Quote literals or use a script.",
                    duration_seconds=round(time.time() - t0, 4),
                )
            if task_def.sandbox:
                return self._run_sandboxed(repo_name, domain, wave_index, task_def, cmd, repo_dir, t0)
            proc = subprocess.run(
                args, cwd=str(repo_dir), capture_output=True, text=True,
                timeout=task_def.timeout_seconds, env=env, shell=False,
            )
            return RepoTaskResult(
                repo_name, domain, wave_index, (proc.returncode == 0), proc.returncode,
                stdout=proc.stdout, stderr=proc.stderr, duration_seconds=round(time.time() - t0, 4)
            )
        except subprocess.TimeoutExpired as te:
            out = te.stdout.decode() if isinstance(te.stdout, bytes) else (te.stdout or "")
            err = te.stderr.decode() if isinstance(te.stderr, bytes) else (te.stderr or "")
            return RepoTaskResult(
                repo_name, domain, wave_index, False, -1, stdout=out, stderr=err,
                error_message=f"Task timed out after {task_def.timeout_seconds}s",
                duration_seconds=round(time.time() - t0, 4)
            )
        except Exception as e:
            return RepoTaskResult(
                repo_name, domain, wave_index, False, -1, error_message=str(e),
                duration_seconds=round(time.time() - t0, 4)
            )

    def _run_sandboxed(
        self, repo_name: str, domain: str, wave_index: int, task_def: TaskDefinition,
        cmd: str, repo_dir: Path, t0: float,
    ) -> RepoTaskResult:
        """Run ``cmd`` as its DarkLang sandbox directive says, or fail; never downgrade."""
        sandbox = task_def.sandbox or {}
        kind = str(sandbox.get("isolation") or "host").lower()
        offline = str(sandbox.get("network") or "offline").lower() not in ("online", "bridge", "host")

        def refuse(why: str) -> RepoTaskResult:
            return RepoTaskResult(repo_name, domain, wave_index, False, -1, error_message=why,
                                  duration_seconds=round(time.time() - t0, 4))

        if kind == "cvm":
            options: Dict[str, Any] = {"kind": "cvm", "offline": offline, "use_cow": bool(sandbox.get("cow"))}
            if sandbox.get("image"):
                options["image"] = sandbox["image"]
            if sandbox.get("memory"):
                options["memory_limit"] = str(sandbox["memory"])
            if sandbox.get("cpus"):
                options["cpu_limit"] = str(sandbox["cpus"])
        elif kind == "host" and host_exec_allowed():
            options = {"kind": "host"}
        else:
            return refuse(
                f"Sandbox directive cannot be honoured: isolation '{kind}' "
                + ("needs DARKOS_ALLOW_HOST_EXEC=1" if kind == "host" else "is not supported by the dispatcher")
            )
        try:
            res = ExecutorFactory.get_executor(**options).run_command(
                cmd, cwd=repo_dir, timeout_seconds=task_def.timeout_seconds, env_overrides=task_def.env
            )
        except IsolationUnavailable as exc:
            return refuse(str(exc))
        code = int(res.get("exit_code", -1))
        return RepoTaskResult(
            repo_name, domain, wave_index, code == 0, code, stdout=str(res.get("stdout", "")),
            stderr=str(res.get("stderr", "")), duration_seconds=round(time.time() - t0, 4),
        )

    def execute_wave(
        self, wave: PosetWave, task_def: TaskDefinition, dry_run: bool = False
    ) -> List[RepoTaskResult]:
        """Dispatches tasks concurrently within a single Poset wave."""
        if not wave.repo_names:
            return []
        concurrency = max(1, min(task_def.max_concurrency, len(wave.repo_names)))
        results: List[RepoTaskResult] = []
        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            futures = {
                pool.submit(
                    self.execute_repo_task, repo,
                    self.mapper.get_domain_for_repo(repo) or "unclassified",
                    wave.wave_index, task_def, dry_run
                ): repo
                for repo in wave.repo_names
            }
            for fut in as_completed(futures):
                results.append(fut.result())
        results.sort(key=lambda r: r.repo_name)
        return results

    def dispatch_wave_task(
        self,
        task_def: TaskDefinition,
        repo_filter: Optional[List[str]] = None,
        domain_filter: Optional[str] = None,
        fail_fast: bool = True,
        dry_run: bool = False,
    ) -> WaveExecutionReport:
        """Coordinates topological wave dispatch with barrier sync and fail-fast abort."""
        t0 = time.time()
        plan = self.scheduler.build_wave_schedule(repo_filter, domain_filter)
        all_results: List[RepoTaskResult] = []
        waves_run, aborted, reason = 0, False, None

        for idx, wave in enumerate(plan.waves):
            wave_res = self.execute_wave(wave, task_def, dry_run=dry_run)
            all_results.extend(wave_res)
            waves_run += 1

            failed = [r for r in wave_res if not r.success]
            if failed and fail_fast and not task_def.continue_on_error:
                aborted = True
                failed_names = ", ".join(r.repo_name for r in failed)
                reason = f"Wave {wave.wave_index} failed in: {failed_names}"
                for rem in plan.waves[idx + 1:]:
                    for repo in rem.repo_names:
                        dom = self.mapper.get_domain_for_repo(repo) or "unclassified"
                        all_results.append(RepoTaskResult(
                            repo, dom, rem.wave_index, False, 0, skipped=True,
                            error_message="Skipped due to upstream wave failure"
                        ))
                break

        return WaveExecutionReport(
            task_name=task_def.name, total_waves=plan.total_waves, waves_executed=waves_run,
            total_repos=plan.total_repos,
            succeeded_count=sum(1 for r in all_results if r.success and not r.skipped),
            failed_count=sum(1 for r in all_results if not r.success and not r.skipped),
            skipped_count=sum(1 for r in all_results if r.skipped),
            results=all_results, duration_seconds=time.time() - t0,
            aborted_early=aborted, abort_reason=reason
        )

    def render_report_table(self, report: WaveExecutionReport) -> str:
        """Renders formatted ASCII summary table for execution telemetry."""
        lines = [
            "=" * 80,
            f"                     POSET TASK EXECUTION: {report.task_name.upper()}",
            "=" * 80,
            f"Target Repos: {report.total_repos} | Waves: {report.waves_executed}/{report.total_waves} | Time: {report.duration_seconds:.2f}s",
            f"Summary: {report.succeeded_count} PASSED, {report.failed_count} FAILED, {report.skipped_count} SKIPPED",
        ]
        if report.aborted_early:
            lines.append(f"CIRCUIT BREAKER: {report.abort_reason}")
        lines.extend([
            "-" * 80,
            f"{'Wave':<7} {'Repository':<22} {'Domain':<22} {'Status':<8} {'Code':<6} {'Time'}",
            "-" * 80,
        ])
        for r in report.results:
            status = "SKIP" if r.skipped else ("PASS" if r.success else "FAIL")
            lines.append(f"W{r.wave_index:<6} {r.repo_name:<22} {r.domain:<22} {status:<8} {r.return_code:<6} {r.duration_seconds:.2f}s")
        lines.append("=" * 80)
        return "\n".join(lines)

    def dispatch_darklang_manifest(
        self,
        manifest_path: Union[str, Path],
        dry_run: bool = False,
        continue_on_error: bool = False,
        fail_fast: bool = True,
        bridge: Optional[Any] = None,
    ) -> WaveExecutionReport:
        """Executes a declarative DarkLang manifest through Poset topological waves.

        1. Runs compile-time SMT invariant verification via native darklang bridge.
        2. Compiles manifest into DarkIR AST.
        3. Partitions phases and steps into waves across target repositories.
        4. Dispatches wave operations with barrier synchronization and fail-fast abort.
        """
        t0 = time.time()
        from ..lang.bridge import RustDarkLangBridge

        compiler = bridge or RustDarkLangBridge()
        if not compiler.is_available():
            return WaveExecutionReport(
                task_name=f"darklang:{Path(manifest_path).name}",
                total_waves=0,
                waves_executed=0,
                total_repos=0,
                succeeded_count=0,
                failed_count=1,
                skipped_count=0,
                aborted_early=True,
                abort_reason="Native darklang compiler binary not found or not executable",
            )

        # 1. Pre-flight invariant and SMT solving
        is_valid, check_report = compiler.check(manifest_path, json_mode=True)
        if not is_valid:
            errors = []
            if isinstance(check_report, dict) and "diagnostics" in check_report:
                for d in check_report.get("diagnostics", []):
                    if d.get("severity") == "FATAL":
                        errors.append(f"[{d.get('code')}] {d.get('message')}")
            reason = "; ".join(errors) if errors else "Manifest failed static invariant verification"
            return WaveExecutionReport(
                task_name=f"darklang:{Path(manifest_path).name}",
                total_waves=0,
                waves_executed=0,
                total_repos=0,
                succeeded_count=0,
                failed_count=1,
                skipped_count=0,
                aborted_early=True,
                abort_reason=f"Pre-flight verification failed: {reason}",
            )

        # 1b. Pre-flight Ontological Firewall verification
        from ..ontology.ontology import OntoFireBridge
        manifest_p = Path(manifest_path)
        if manifest_p.suffix in [".json", ".yaml", ".yml", ".ttl"]:
            onto_report = OntoFireBridge.validate_payload(manifest_path)
            if not onto_report.get("is_valid", True):
                claims = [v.get("claim", "Semantic violation") for v in onto_report.get("violations", [])]
                reason = "; ".join(claims) if claims else "Ontological Firewall rejection"
                return WaveExecutionReport(
                    task_name=f"darklang:{manifest_p.name}",
                    total_waves=0,
                    waves_executed=0,
                    total_repos=0,
                    succeeded_count=0,
                    failed_count=1,
                    skipped_count=0,
                    aborted_early=True,
                    abort_reason=f"Ontological firewall rejected manifest: {reason}",
                )

        # 2. Inspect AST
        ast_data = compiler.inspect(manifest_path, json_mode=True)
        if not isinstance(ast_data, dict):
            return WaveExecutionReport(
                task_name=f"darklang:{Path(manifest_path).name}",
                total_waves=0,
                waves_executed=0,
                total_repos=0,
                succeeded_count=0,
                failed_count=1,
                skipped_count=0,
                aborted_early=True,
                abort_reason="Failed to inspect compiled DarkIR AST",
            )

        # 3. Extract multi-repo targets and workflows
        intent = ast_data.get("intent") or {}
        targets_node = intent.get("targets")
        target_node = intent.get("target")

        global_repos = []
        global_domain = None
        if targets_node:
            global_repos = targets_node.get("repos", [])
            global_domain = targets_node.get("domain")
        elif target_node and target_node.get("repository"):
            global_repos = [target_node["repository"]]

        workflows = ast_data.get("workflows", [])
        if not workflows:
            return WaveExecutionReport(
                task_name=intent.get("name", "darklang_workflow"),
                total_waves=0,
                waves_executed=0,
                total_repos=len(global_repos),
                succeeded_count=0,
                failed_count=0,
                skipped_count=0,
            )

        wf = workflows[0]
        wf_timeout = wf.get("timeout_seconds", 60)
        phases = wf.get("phases", [])

        # 4. Group phases into wave buckets
        wave_buckets: Dict[int, List[Dict[str, Any]]] = {}
        for idx, phase in enumerate(phases):
            wave_idx = phase.get("wave") if phase.get("wave") is not None else (idx + 1)
            wave_buckets.setdefault(wave_idx, []).append(phase)

        sorted_waves = sorted(wave_buckets.keys())
        total_waves = len(sorted_waves)

        all_results: List[RepoTaskResult] = []
        waves_run, aborted, abort_reason = 0, False, None

        for wave_idx in sorted_waves:
            wave_phases = wave_buckets[wave_idx]
            wave_results: List[RepoTaskResult] = []

            for phase in wave_phases:
                phase_domain = phase.get("domain") or global_domain or "unclassified"
                phase_repos = global_repos if global_repos else ["local"]

                for step in phase.get("steps", []):
                    step_name = step.get("name", "step")
                    # Extract operations
                    ops = step.get("operations", [])
                    cmds = []
                    for op in ops:
                        if isinstance(op, dict):
                            op_type = op.get("type")
                            payload = op.get("payload")
                            if op_type in ["Exec", "Run"] and isinstance(payload, str):
                                cmds.append(payload)
                            elif op_type == "Git" and isinstance(payload, str):
                                cmds.append(f"git {payload}")
                            else:
                                for key in ["exec", "run", "verify", "git", "assert"]:
                                    if key in op and isinstance(op[key], str):
                                        cmds.append(op[key])
                        elif isinstance(op, str):
                            cmds.append(op)

                    step_cmd = " && ".join(cmds) if cmds else "true"
                    task_def = TaskDefinition(
                        command=step_cmd,
                        name=f"{phase.get('name')}.{step_name}",
                        timeout_seconds=wf_timeout,
                        continue_on_error=continue_on_error,
                        sandbox=step.get("sandbox") or phase.get("sandbox"),
                    )

                    for repo in phase_repos:
                        repo_res = self.execute_repo_task(
                            repo_name=repo,
                            domain=phase_domain,
                            wave_index=wave_idx,
                            task_def=task_def,
                            dry_run=dry_run,
                        )
                        wave_results.append(repo_res)

            all_results.extend(wave_results)
            waves_run += 1

            failed = [r for r in wave_results if not r.success]
            if failed and fail_fast and not continue_on_error:
                aborted = True
                failed_str = ", ".join(f"{r.repo_name}:{r.error_message or 'failed'}" for r in failed)
                abort_reason = f"Wave {wave_idx} failed: {failed_str}"
                break

        return WaveExecutionReport(
            task_name=wf.get("name", intent.get("name", "darklang_dispatch")),
            total_waves=total_waves,
            waves_executed=waves_run,
            total_repos=len(global_repos) if global_repos else 1,
            succeeded_count=sum(1 for r in all_results if r.success and not r.skipped),
            failed_count=sum(1 for r in all_results if not r.success and not r.skipped),
            skipped_count=sum(1 for r in all_results if r.skipped),
            results=all_results,
            duration_seconds=time.time() - t0,
            aborted_early=aborted,
            abort_reason=abort_reason,
        )
