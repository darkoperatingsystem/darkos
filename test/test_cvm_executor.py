"""
Comprehensive Multi-Tier Verification Suite for DarkOS CVM & Container Virtualization Sandbox.
Covers:
- test_base_executor_contract: BaseExecutor ABC enforcement and subclassing
- test_subprocess_executor_base_compliance: SubprocessExecutor BaseExecutor compliance & telemetry
- test_executor_factory_resolution: Dynamic backend resolution for all supported engine kinds
- test_executor_factory_auto_mode: Automatic runtime probe and seamless fallback in auto mode
- test_cvm_argument_generation: OCI/Docker container arguments, mounts, users, limits & flags
- test_cvm_memory_cpu_validation: Strict regex validation for memory and CPU cap strings
- test_cvm_is_available_and_detect_runtime: Runtime detection and daemon availability probing
- test_cvm_run_command_mock_success: Container execution success telemetry
- test_cvm_run_command_mock_timeout: Dual-tier timeout termination (docker kill + process group SIGKILL)
- test_cvm_daemon_failure_fallback: Daemon connection error handling with fallback and strict mode
- test_cvm_missing_runtime_fallback: Missing runtime (FileNotFoundError) handling
- test_safety_officer_with_cvm_executor: SafetyOfficer LangGraph node integration with CVMExecutor
- test_boot_cli_cvm_options: DarkOS boot CLI flags, startup banner, and cockpit sandbox badges
- test_e2e_factory_boot_with_cvm_sandbox: Full E2E autonomous factory self-repair loop with CVM sandbox
"""

import os
from pathlib import Path
import signal
import subprocess
import time
from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest

from darkos.cli import build_parser, main
from darkos.commands.registry import CommandRegistry
from darkos.control.cvm import CVMExecutor, IsolationBoundaryError, UpstreamPoisoningProtectionError
from darkos.control.executor import BaseExecutor, ExecutorFactory, IsolationUnavailable, SubprocessExecutor
from darkos.control.machinery import build_factory_machinery
from darkos.control.roles import FactoryState, line_lead_node, safety_officer_node
from darkos.control.runtime import FactoryRuntime


# ============================================================================
# 1. Base Executor Contract & Subprocess Compliance
# ============================================================================

def test_base_executor_contract():
    """Verifies BaseExecutor is an ABC that cannot be directly instantiated."""
    # Attempting to instantiate BaseExecutor directly must raise TypeError
    with pytest.raises(TypeError):
        BaseExecutor()  # type: ignore

    # Subclass without implementing run_command must also fail instantiation
    class IncompleteExecutor(BaseExecutor):
        pass

    with pytest.raises(TypeError):
        IncompleteExecutor()  # type: ignore

    # Concrete subclass implementing run_command can be instantiated
    class ConcreteExecutor(BaseExecutor):
        def run_command(
            self,
            command: str,
            cwd: Any,
            timeout_seconds: float = 30.0,
            env_overrides: Any = None,
        ) -> Dict[str, Any]:
            return {
                "command": command,
                "exit_code": 0,
                "stdout": "ok",
                "stderr": "",
                "duration_seconds": 0.1,
                "passed": True,
                "timed_out": False,
                "executor": "mock",
            }

    executor = ConcreteExecutor()
    res = executor.run_command("pytest", cwd=".")
    assert res["passed"] is True
    assert res["executor"] == "mock"


def test_subprocess_executor_base_compliance(tmp_path: Path):
    """Verifies SubprocessExecutor complies with BaseExecutor ABC and telemetry schema."""
    executor = SubprocessExecutor()
    assert isinstance(executor, BaseExecutor)

    # Instance-based execution
    res = executor.run_command('python3 -c "print(\'subprocess_test\')"', cwd=tmp_path)
    assert res["passed"] is True
    assert res["exit_code"] == 0
    assert "subprocess_test" in res["stdout"]
    assert res["stderr"] == ""
    assert res["timed_out"] is False
    assert res["duration_seconds"] >= 0
    assert res["executor"] == "subprocess"

    # Classmethod dual-mode execution compatibility
    res_cls = SubprocessExecutor.run_command(
        'python3 -c "print(\'classmethod_test\')"', cwd=tmp_path
    )
    assert res_cls["passed"] is True
    assert "classmethod_test" in res_cls["stdout"]
    assert res_cls["executor"] == "subprocess"


# ============================================================================
# 2. Executor Factory Resolution & Auto Mode Probing
# ============================================================================

def test_executor_factory_resolution():
    """Tests ExecutorFactory.get_executor() resolves valid engines and rejects invalid ones."""
    # Subprocess alias resolution
    for kind in ("subprocess", "local", "host", "SUBPROCESS", "  local  "):
        exec_instance = ExecutorFactory.get_executor(kind)
        assert isinstance(exec_instance, SubprocessExecutor)

    # CVM alias resolution
    for kind in ("docker", "cvm", "container", "DOCKER", "  cvm  "):
        exec_instance = ExecutorFactory.get_executor(
            kind=kind,
            image="darkos/custom:v2",
            offline=True,
            memory_limit="4g",
            cpu_limit="4.0",
            fallback_on_error=False,
        )
        assert isinstance(exec_instance, CVMExecutor)
        assert exec_instance.image == "darkos/custom:v2"
        assert exec_instance.offline is True
        assert exec_instance.memory_limit == "4g"
        assert exec_instance.cpu_limit == "4.0"
        assert exec_instance.fallback_on_error is False

    # Invalid engine kind raises ValueError
    with pytest.raises(ValueError) as exc_info:
        ExecutorFactory.get_executor("invalid_kind")
    assert "Unknown executor kind 'invalid_kind'" in str(exc_info.value)


def test_executor_factory_auto_mode():
    """Tests ExecutorFactory auto mode resolution based on CVMExecutor availability."""
    # When CVM is available, auto returns CVMExecutor
    with patch("darkos.isolation.cvm.CVMExecutor.is_available", return_value=True):
        auto_cvm = ExecutorFactory.get_executor("auto")
        assert isinstance(auto_cvm, CVMExecutor)

    # When CVM is unavailable, auto fails closed unless host exec is explicitly allowed
    with patch("darkos.isolation.cvm.CVMExecutor.is_available", return_value=False):
        with pytest.raises(IsolationUnavailable):
            ExecutorFactory.get_executor("auto")
        auto_sub = ExecutorFactory.get_executor("auto", allow_host=True)
        assert isinstance(auto_sub, SubprocessExecutor)


# ============================================================================
# 3. CVM Argument Formulation, Validation & Probing
# ============================================================================

def test_cvm_argument_generation(tmp_path: Path):
    """Tests CVMExecutor._build_container_args() verifies OCI security and sandbox flags."""
    cvm = CVMExecutor(
        image="darkos/cvm:latest",
        offline=True,
        memory_limit="2g",
        cpu_limit="2.0",
        read_only=True,
        tmpfs_size="64m",
    )

    container_name = "test-cvm-container-01"
    args = cvm._build_container_args(
        command="pytest -v test/",
        target_dir=tmp_path,
        container_name=container_name,
        env_overrides={"CUSTOM_VAR": "val123"},
    )

    # Core container invocation
    assert args[0] in ("docker", "podman")
    assert args[1] == "run"
    assert "--rm" in args
    assert "--name" in args
    assert args[args.index("--name") + 1] == container_name

    # Mount and working directory
    assert "-v" in args
    assert f"{tmp_path.resolve()}:/workspace" in args
    assert "-w" in args
    assert "/workspace" in args

    # Non-root user mapping: docker gets --user uid:gid, rootless podman keeps the caller's id
    assert "--user" in args if args[0] == "docker" else "--userns=keep-id" in args

    # Resource caps
    assert "--memory" in args
    assert args[args.index("--memory") + 1] == "2g"
    assert "--cpus" in args
    assert args[args.index("--cpus") + 1] == "2.0"
    assert "--pids-limit" in args
    assert args[args.index("--pids-limit") + 1] == "256"

    # Hermetic network isolation (offline=True)
    assert "--network" in args
    assert args[args.index("--network") + 1] == "none"

    # Security options and readonly filesystem
    assert "--read-only" in args
    assert "--tmpfs" in args
    assert "/tmp:rw,noexec,nosuid,size=64m" in args
    assert "--security-opt" in args
    assert "no-new-privileges:true" in args

    # Environment variables
    assert "-e" in args
    assert "PYTHONPATH=/workspace" in args
    assert "CUSTOM_VAR=val123" in args

    # Image and entry command
    assert "darkos/cvm:latest" in args
    assert "sh" in args
    assert "-c" in args
    assert "pytest -v test/" in args

    # Test online network mode (offline=False)
    cvm_online = CVMExecutor(offline=False)
    args_online = cvm_online._build_container_args(
        command="pytest",
        target_dir=tmp_path,
        container_name="test-online",
    )
    assert args_online[args_online.index("--network") + 1] == "bridge"


def test_cvm_memory_cpu_validation():
    """Verifies strict regex validation for memory and CPU cap arguments."""
    # Valid memory limits
    for valid_mem in ("512m", "2g", "4G", "1024k", "100K", "1024", None, ""):
        cvm = CVMExecutor(memory_limit=valid_mem)
        expected = str(valid_mem).strip() if valid_mem else None
        assert cvm.memory_limit == expected

    # Invalid memory limits raise ValueError
    for invalid_mem in ("2gb", "invalid", "2.0g", "-5g", "100x", "2 g"):
        with pytest.raises(ValueError):
            CVMExecutor(memory_limit=invalid_mem)

    # Valid CPU limits
    for valid_cpu in ("1.5", "2", "2.0", "0.5", "8", None, ""):
        cvm = CVMExecutor(cpu_limit=valid_cpu)
        expected = str(valid_cpu).strip() if valid_cpu else None
        assert cvm.cpu_limit == expected

    # Invalid CPU limits raise ValueError
    for invalid_cpu in ("2cpus", "invalid", "2.0.0", "-1.0", "1,5", "2 cpus"):
        with pytest.raises(ValueError):
            CVMExecutor(cpu_limit=invalid_cpu)


def test_cvm_is_available_and_detect_runtime():
    """Tests CVMExecutor runtime binary detection and daemon probing."""
    # Test _detect_runtime
    with patch("shutil.which", side_effect=lambda bin_name: "/usr/bin/docker" if bin_name == "docker" else None):
        assert CVMExecutor._detect_runtime() == "docker"

    with patch("shutil.which", side_effect=lambda bin_name: "/usr/bin/podman" if bin_name == "podman" else None):
        assert CVMExecutor._detect_runtime() == "podman"

    # Test is_available() - binary missing
    with patch("shutil.which", return_value=None):
        assert CVMExecutor.is_available() is False

    # Test is_available() - binary exists and version returns 0
    mock_res = MagicMock()
    mock_res.returncode = 0
    with patch("shutil.which", return_value="/usr/bin/docker"), patch("subprocess.run", return_value=mock_res):
        assert CVMExecutor.is_available() is True

    # Test is_available() - timeout or exception
    with patch("shutil.which", return_value="/usr/bin/docker"), patch("subprocess.run", side_effect=subprocess.TimeoutExpired("docker version", 1.5)):
        assert CVMExecutor.is_available() is False


# ============================================================================
# 4. CVM Execution, Timeout Termination & Fallback Behavior
# ============================================================================

def test_cvm_run_command_mock_success(tmp_path: Path):
    """Mocks successful container command execution in CVMExecutor."""
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.communicate.return_value = ("=== 5 passed in 0.45s ===\n", "")

    with patch("subprocess.Popen", return_value=mock_proc):
        cvm = CVMExecutor()
        res = cvm.run_command("pytest -v", cwd=tmp_path)

        assert res["passed"] is True
        assert res["exit_code"] == 0
        assert "5 passed" in res["stdout"]
        assert res["stderr"] == ""
        assert res["timed_out"] is False
        assert res["duration_seconds"] >= 0
        assert res["executor"] == "cvm"


def test_cvm_run_command_mock_timeout(tmp_path: Path):
    """Mocks TimeoutExpired in CVMExecutor and verifies dual-tier kill termination."""
    mock_proc = MagicMock()
    mock_proc.pid = 4321
    mock_proc.communicate.side_effect = subprocess.TimeoutExpired(
        cmd=["docker", "run"], timeout=10.0
    )

    with patch("subprocess.Popen", return_value=mock_proc), \
         patch("subprocess.run") as mock_sub_run, \
         patch("os.getpgid", return_value=4321), \
         patch("os.killpg") as mock_killpg:

        cvm = CVMExecutor()
        res = cvm.run_command("pytest -v", cwd=tmp_path, timeout_seconds=10.0)

        assert res["passed"] is False
        assert res["exit_code"] == -1
        assert res["timed_out"] is True
        assert res["executor"] == "cvm"
        assert "Container execution timed out and was terminated after 10.0s" in res["stderr"]

        # 1. Tier 1: docker kill <container_name>
        mock_sub_run.assert_called_once()
        kill_args = mock_sub_run.call_args[0][0]
        assert kill_args[0] in ("docker", "podman")
        assert kill_args[1] == "kill"
        assert kill_args[2].startswith("darkos-cvm-")

        # 2. Tier 2: os.killpg(pgid, SIGKILL)
        mock_killpg.assert_called_once_with(4321, signal.SIGKILL)


def test_cvm_daemon_failure_fallback(tmp_path: Path):
    """Verifies CVM catches daemon connection errors and delegates to fallback executor."""
    mock_proc = MagicMock()
    mock_proc.returncode = 1
    mock_proc.communicate.return_value = (
        "",
        "Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
    )

    mock_fallback = MagicMock(spec=BaseExecutor)
    mock_fallback.run_command.return_value = {
        "command": "pytest",
        "exit_code": 0,
        "stdout": "fallback execution passed",
        "stderr": "",
        "duration_seconds": 0.2,
        "passed": True,
        "timed_out": False,
        "executor": "subprocess",
    }

    # Case 1: fallback_on_error=True (explicit opt-in) delegates to fallback_executor
    with patch.object(CVMExecutor, "_image_present", return_value=False), patch("subprocess.Popen", return_value=mock_proc):
        cvm = CVMExecutor(fallback_on_error=True, fallback_executor=mock_fallback)
        res = cvm.run_command("pytest", cwd=tmp_path)

        mock_fallback.run_command.assert_called_once_with(
            command="pytest",
            cwd=tmp_path.resolve(),
            timeout_seconds=30.0,
            env_overrides=None,
        )
        assert res["passed"] is True
        assert res["stdout"] == "fallback execution passed"
        assert res["executor"] == "subprocess"

    # Case 2: fallback_on_error=False returns raw container daemon error
    with patch("subprocess.Popen", return_value=mock_proc):
        cvm_strict = CVMExecutor(fallback_on_error=False)
        res_strict = cvm_strict.run_command("pytest", cwd=tmp_path)

        assert res_strict["passed"] is False
        assert res_strict["exit_code"] == 1
        assert "Cannot connect to the Docker daemon" in res_strict["stderr"]
        assert res_strict["executor"] == "cvm"


def test_cvm_missing_runtime_fallback(tmp_path: Path):
    """Verifies CVM catches FileNotFoundError when runtime binary is missing."""
    mock_fallback = MagicMock(spec=BaseExecutor)
    mock_fallback.run_command.return_value = {
        "command": "pytest",
        "exit_code": 0,
        "stdout": "fallback on missing runtime",
        "stderr": "",
        "duration_seconds": 0.1,
        "passed": True,
        "timed_out": False,
        "executor": "subprocess",
    }

    # Case 1: fallback_on_error=True delegates to fallback
    with patch("subprocess.Popen", side_effect=FileNotFoundError("No such file: 'docker'")):
        cvm = CVMExecutor(fallback_on_error=True, fallback_executor=mock_fallback)
        res = cvm.run_command("pytest", cwd=tmp_path)

        mock_fallback.run_command.assert_called_once()
        assert res["stdout"] == "fallback on missing runtime"
        assert res["executor"] == "subprocess"

    # Case 2: fallback_on_error=False returns error telemetry
    with patch("subprocess.Popen", side_effect=FileNotFoundError("No such file: 'docker'")):
        cvm_strict = CVMExecutor(fallback_on_error=False)
        res_strict = cvm_strict.run_command("pytest", cwd=tmp_path)

        assert res_strict["passed"] is False
        assert res_strict["exit_code"] == -1
        assert "not found" in res_strict["stderr"]
        assert res_strict["executor"] == "cvm"


# ============================================================================
# 5. Control Layer & LangGraph Integration
# ============================================================================

def test_safety_officer_with_cvm_executor(tmp_path: Path):
    """Tests safety_officer_node and FactoryRuntime machinery with CVMExecutor."""
    mock_cvm = MagicMock(spec=BaseExecutor)
    mock_cvm.run_command.return_value = {
        "command": "pytest -v",
        "exit_code": 0,
        "stdout": "1 passed",
        "stderr": "",
        "duration_seconds": 0.35,
        "passed": True,
        "timed_out": False,
        "executor": "cvm",
    }

    # 1. Test safety_officer_node direct delegation
    state: FactoryState = {
        "milestone": "M28",
        "active_phase": "Phase 28",
        "target_dir": str(tmp_path),
        "instruction": "Test CVM isolation",
        "command_to_run": "pytest -v",
        "code_diff": "",
        "test_results": {},
        "security_score": 100,
        "security_verdict": "pending",
        "security_violations": [],
        "errors": [],
        "iteration_count": 1,
        "max_iterations": 5,
        "status": "running",
        "history": [],
    }

    node_res = safety_officer_node(state, executor=mock_cvm)
    assert node_res["security_verdict"] == "approved"
    assert node_res["security_score"] == 100
    assert node_res["test_results"]["passed"] is True
    assert node_res["test_results"]["executor"] == "cvm"
    mock_cvm.run_command.assert_called_once()
    assert any("cvm" in h.lower() for h in node_res["history"])

    # 2. Test FactoryRuntime integration with CVMExecutor
    runtime = FactoryRuntime(
        target_dir=tmp_path,
        milestone="M28",
        active_phase="Phase 28",
        max_iterations=2,
        executor=mock_cvm,
    )

    with patch("darkos.control.roles.line_lead_node") as mock_ll:
        mock_ll.side_effect = lambda s: {
            "iteration_count": s.get("iteration_count", 0) + 1,
            "command_to_run": "pytest -v",
            "code_diff": "",
            "security_verdict": "pending",
        }
        final_state = runtime.run_sync("Execute autonomous CVM loop", thread_id="test_cvm_rt")
        assert final_state["status"] == "shipped"
        assert final_state["test_results"]["executor"] == "cvm"


# ============================================================================
# 6. CLI Argument Parsing & Live Cockpit Sandbox Badges
# ============================================================================

def test_boot_cli_cvm_options(tmp_path: Path, capsys):
    """Verifies darkos boot CLI accepts all sandbox flags and prints cockpit badges."""
    registry = CommandRegistry()
    parser = build_parser(registry)

    # 1. Verify parser accepts all CVM sandbox arguments
    args = parser.parse_args([
        "boot",
        str(tmp_path),
        "--executor", "docker",
        "--image", "darkos/custom:v1",
        "--offline",
        "--memory", "4g",
        "--cpus", "4.0",
        "--no-fallback",
        "--mock",
    ])

    assert args.executor == "docker"
    assert args.image == "darkos/custom:v1"
    assert args.offline is True
    assert args.memory == "4g"
    assert args.cpus == "4.0"
    assert args.no_fallback is True

    # 2. Execute CLI with mocked CVM execution and verify startup banner + status badge
    mock_cvm_result = {
        "command": "pytest -v",
        "exit_code": 0,
        "stdout": "4 passed in 0.50s",
        "stderr": "",
        "duration_seconds": 0.50,
        "passed": True,
        "timed_out": False,
        "executor": "cvm",
    }

    with patch("darkos.isolation.cvm.CVMExecutor.run_command", return_value=mock_cvm_result), \
         patch("darkos.control.roles.line_lead_node") as mock_ll:

        mock_ll.side_effect = lambda state: {
            "iteration_count": state.get("iteration_count", 0) + 1,
            "command_to_run": "pytest -v",
            "code_diff": "",
            "security_verdict": "pending",
        }

        exit_code = main([
            "boot",
            str(tmp_path),
            "--executor", "docker",
            "--image", "darkos/custom:v1",
            "--offline",
            "--memory", "4g",
            "--cpus", "4.0",
            "--mock",
        ])

        assert exit_code == 0
        captured = capsys.readouterr()

        # Startup banner verification
        assert "Sandbox Engine    : docker (Image: darkos/custom:v1, Memory: 4g, CPUs: 4.0, Offline: True)" in captured.out
        # Test executor cockpit badge verification
        assert "🧪 [TEST EXECUTOR] Result: PASSED (Exit Code: 0, Duration: 0.50s, Sandbox: CVM)" in captured.out
        assert "Milestone SHIPPED" in captured.out


# ============================================================================
# 7. End-to-End Autonomous Factory Boot with Container Sandbox
# ============================================================================

def test_e2e_factory_boot_with_cvm_sandbox(tmp_path: Path, capsys):
    """End-to-end integration test of autonomous TDD repair loop running in CVM sandbox."""
    # 1. Create a buggy calculator module and test file
    calc_file = tmp_path / "math_lib.py"
    calc_file.write_text("def multiply(a: int, b: int) -> int:\n    # Bug: returns addition\n    return a + b\n")

    test_file = tmp_path / "test_math_lib.py"
    test_file.write_text(
        "from math_lib import multiply\n\n"
        "def test_multiply():\n"
        "    assert multiply(3, 4) == 12\n"
    )

    # 2. Simulate container execution state based on disk contents
    def mock_container_run(command: str, cwd: Any, timeout_seconds: float = 30.0, env_overrides: Any = None) -> Dict[str, Any]:
        # Execute in target directory simulating container environment
        res = SubprocessExecutor.run_command(command, cwd=cwd, timeout_seconds=timeout_seconds, env_overrides=env_overrides)
        # Re-tag telemetry as CVM container executor
        res["executor"] = "cvm"
        return res

    # 3. Simulate autonomous Line Lead self-healing agent
    def autonomous_repair_lead(state: FactoryState) -> Dict[str, Any]:
        iter_count = state.get("iteration_count", 0) + 1
        test_results = state.get("test_results", {})

        if not test_results.get("passed", False):
            # Patch buggy math_lib.py
            calc_file.write_text("def multiply(a: int, b: int) -> int:\n    return a * b\n")
            return {
                "iteration_count": iter_count,
                "command_to_run": 'python3 -c "from math_lib import multiply; assert multiply(3, 4) == 12"',
                "code_diff": "+ def multiply(a: int, b: int) -> int:\n+     return a * b\n",
                "security_verdict": "pending",
                "history": [f"Line Lead: Repaired multiply() in math_lib.py on iteration {iter_count}."],
            }

        return {
            "iteration_count": iter_count,
            "command_to_run": 'python3 -c "from math_lib import multiply; assert multiply(3, 4) == 12"',
            "code_diff": "",
            "security_verdict": "pending",
        }

    # 4. Run the factory boot loop with CVM executor
    with patch("darkos.isolation.cvm.CVMExecutor.run_command", side_effect=mock_container_run), \
         patch("darkos.control.roles.line_lead_node", side_effect=autonomous_repair_lead):

        exit_code = main([
            "boot",
            str(tmp_path),
            "--executor", "docker",
            "--image", "darkos/cvm:latest",
            "--offline",
            "--memory", "2g",
            "--cpus", "2.0",
            "--instruction", "Repair multiplication defect in math_lib.py",
            "--max-iterations", "4",
            "--mock",
        ])

        assert exit_code == 0
        captured = capsys.readouterr()

        # Verify CVM execution in logs
        assert "Sandbox: CVM" in captured.out
        assert "Milestone SHIPPED" in captured.out

        # 5. Verify the code on host disk was repaired
        repaired_content = calc_file.read_text()
        assert "return a * b" in repaired_content

        # 6. Verify independent test execution passes
        final_check = SubprocessExecutor.run_command(
            'python3 -c "from math_lib import multiply; assert multiply(3, 4) == 12"',
            cwd=tmp_path,
        )
        assert final_check["passed"] is True
        assert final_check["exit_code"] == 0


def test_cvm_upstream_poisoning_boundary_protection(tmp_path: Path):
    """Verifies that CVMExecutor blocks execution when target directory breaches host boundaries."""
    executor = CVMExecutor(upstream_protection=True)

    # Root '/' must be rejected
    with pytest.raises(UpstreamPoisoningProtectionError, match="breaches protected host system boundaries"):
        executor.run_command("ls", cwd="/")

    # Home directory must be rejected
    with pytest.raises(UpstreamPoisoningProtectionError, match="breaches protected host system boundaries"):
        executor.run_command("ls", cwd=Path.home())

    # Valid subpath must be allowed
    sub_workspace = tmp_path / "valid_workspace"
    sub_workspace.mkdir()
    args = executor._build_container_args("ls", target_dir=sub_workspace, container_name="test-box")
    assert f"{sub_workspace}:/workspace" in args


def test_cvm_read_only_upstream_mounts(tmp_path: Path):
    """Verifies that upstream mounts are strictly enforced with :ro and cannot overwrite /workspace."""
    upstream_dir = tmp_path / "upstream_skills"
    upstream_dir.mkdir()
    target_workspace = tmp_path / "my_project"
    target_workspace.mkdir()

    # Valid read-only mount
    executor = CVMExecutor(
        read_only_mounts={upstream_dir: "/upstream/skills"},
        upstream_protection=True,
    )
    args = executor._build_container_args("ls", target_dir=target_workspace, container_name="test-box")
    assert f"{upstream_dir}:/upstream/skills:ro" in args

    # Attempting to mount over /workspace must raise UpstreamPoisoningProtectionError
    bad_executor = CVMExecutor(
        read_only_mounts={upstream_dir: "/workspace"},
        upstream_protection=True,
    )
    with pytest.raises(UpstreamPoisoningProtectionError, match="Cannot mount upstream intelligence"):
        bad_executor._build_container_args("ls", target_dir=target_workspace, container_name="test-box")


def test_cvm_full_isolation_options(tmp_path: Path):
    """Verifies full isolation parameters: pids-limit, cap-drop, offline network, tmpfs size."""
    workspace = tmp_path / "sandbox_test"
    workspace.mkdir()

    executor = CVMExecutor(
        image="custom/runner:1.0",
        offline=True,
        memory_limit="1g",
        cpu_limit="1.5",
        pids_limit=128,
        read_only=True,
        tmpfs_size="128m",
        cap_drop=["ALL"],
    )

    args = executor._build_container_args("python3 -v", target_dir=workspace, container_name="test-box")
    assert "--pids-limit" in args
    assert "128" in args
    assert "--network" in args
    assert "none" in args
    assert "--tmpfs" in args
    assert "/tmp:rw,noexec,nosuid,size=128m" in args
    assert "--cap-drop" in args
    assert "ALL" in args
    assert "--security-opt" in args
    assert "no-new-privileges:true" in args
    assert "custom/runner:1.0" in args


def test_executor_factory_docker_default_and_full_options(tmp_path: Path):
    """Verifies ExecutorFactory defaults to docker and propagates all isolation options."""
    upstream = tmp_path / "upstream"
    upstream.mkdir()

    # Default invocation
    exec_default = ExecutorFactory.get_executor()
    assert isinstance(exec_default, CVMExecutor)
    assert exec_default.image == "darkos/cvm:latest"
    assert exec_default.memory_limit == "2g"
    assert exec_default.cpu_limit == "2.0"
    assert exec_default.pids_limit == 256
    assert exec_default.read_only is True
    assert exec_default.upstream_protection is True

    # Customized full isolation
    exec_custom = ExecutorFactory.get_executor(
        kind="docker",
        image="darkos/cvm:v2",
        offline=True,
        memory_limit="4g",
        cpu_limit="3.0",
        pids_limit=512,
        read_only_mounts={upstream: "/upstream/core"},
        cap_drop=["ALL"],
    )
    assert isinstance(exec_custom, CVMExecutor)
    assert exec_custom.image == "darkos/cvm:v2"
    assert exec_custom.offline is True
    assert exec_custom.memory_limit == "4g"
    assert exec_custom.cpu_limit == "3.0"
    assert exec_custom.pids_limit == 512
    assert exec_custom.read_only_mounts == {upstream: "/upstream/core"}

