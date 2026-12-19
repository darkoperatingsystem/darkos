"""Tests for Autonomous Lifecycle: RepositoryScaffolder, InitCommand, IntentIngestor, GitCommitter."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

import pytest

from unittest.mock import MagicMock, patch

from darkos.cli import main
from darkos.commands import CommandRegistry, InitCommand
from darkos.control import (
    CodeSynthesizer,
    CommitResult,
    CVMExecutor,
    FilePatch,
    GitCommitter,
    GenericLLMClient,
    IntentContext,
    IntentIngestor,
    RepositoryScaffolder,
    ScaffoldingResult,
    SynthesisResult,
    FactoryRuntime,
)


def test_scaffolder_directory_topology(tmp_path: Path):
    """Test that RepositoryScaffolder creates canonical topology and backwards-compat symlinks."""
    target_repo = tmp_path / "test_node"
    result = RepositoryScaffolder.bootstrap_repository(
        target_path=target_repo,
        name="Test Node",
        stratum_tier=60,
        desc="A test operational node",
    )

    assert isinstance(result, ScaffoldingResult)
    assert result.compliance_passed is True
    assert result.slug == "test_node"
    assert result.stratum_tier == 60
    assert result.target_path == target_repo.resolve()

    # Verify directory structure
    expected_dirs = [
        target_repo / "planning" / "intent",
        target_repo / "planning" / "codebase",
        target_repo / "planning" / "plans",
        target_repo / "planning" / "playbooks",
        target_repo / "journal",
        target_repo / "artifacts" / "incidental",
        target_repo / "artifacts" / "media",
        target_repo / "security-reports",
        target_repo / "ontology",
        target_repo / "docs" / "superpowers" / "plans",
        target_repo / "scripts",
        target_repo / "tools",
        target_repo / ".github",
        target_repo / "src" / "test_node",
        target_repo / "test",
    ]
    for d in expected_dirs:
        assert d.is_dir(), f"Expected directory missing: {d}"

    # Verify core files exist
    expected_files = [
        target_repo / "planning" / "factory.config.json",
        target_repo / "planning" / "INTENT.md",
        target_repo / "planning" / "PROJECT.md",
        target_repo / "planning" / "ROADMAP.md",
        target_repo / "planning" / "STATE.md",
        target_repo / "README.md",
        target_repo / "HOW_TO_USE.md",
        target_repo / "ARCHITECTURE.md",
        target_repo / "docs" / "superpowers" / "REPLAY_PLAYBOOK.md",
        target_repo / "src" / "test_node" / "__init__.py",
        target_repo / "src" / "test_node" / "core.py",
        target_repo / "src" / "test_node" / "cli.py",
        target_repo / "test" / "test_core.py",
        target_repo / "pyproject.toml",
        target_repo / "security-reports" / "initial_audit.md",
        target_repo / "ontology" / "domain.ttl",
    ]
    for f in expected_files:
        assert f.is_file(), f"Expected file missing: {f}"


def test_scaffolder_poset_tier_config(tmp_path: Path):
    """Test that factory.config.json contains correct Poset Tier, schema, and passes self-test."""
    for tier, expected_name in [
        (10, "Infrastructure & Utility"),
        (30, "Knowledge Graphs & Data Arch"),
        (50, "Autonomous AI Agent Swarms"),
        (60, "Developer Tooling & CLI"),
    ]:
        repo_path = tmp_path / f"node_tier_{tier}"
        res = RepositoryScaffolder.bootstrap_repository(
            target_path=repo_path,
            name=f"Node Tier {tier}",
            stratum_tier=tier,
        )
        assert res.compliance_passed is True

        cfg_file = repo_path / "planning" / "factory.config.json"
        assert cfg_file.is_file()
        cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))

        assert cfg_data["stratum_tier"] == tier
        assert cfg_data["stratum_name"] == expected_name
        assert "compliance_grade" not in cfg_data
        assert "anchors" in cfg_data
        assert cfg_data["anchors"]["harmony_block_id"] == "collective-harmony"

    # Verify that the generated package test suite runs and passes
    node_dir = tmp_path / "node_tier_60"
    pytest_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "test/test_core.py", "-v"],
        cwd=str(node_dir),
        capture_output=True,
        text=True,
    )
    assert pytest_proc.returncode == 0, f"Generated test_core.py failed:\n{pytest_proc.stdout}\n{pytest_proc.stderr}"

    # Verify compliance script execution if bash is available
    compliance_script = node_dir / "scripts" / "verify_factory_compliance.sh"
    if compliance_script.is_file():
        comp_proc = subprocess.run(
            ["bash", str(compliance_script), str(node_dir)],
            capture_output=True,
            text=True,
        )
        assert comp_proc.returncode == 0, f"Compliance check failed:\n{comp_proc.stdout}\n{comp_proc.stderr}"
        assert "STRUCTURE CHECK: 11/11 present" in comp_proc.stdout


def test_cli_init_command(tmp_path: Path, capsys):
    """Test darkos init and aliases dispatch via CommandRegistry."""
    registry = CommandRegistry()

    # 1. Test registration of init and aliases
    cmds = registry.list_commands()
    assert "init" in cmds
    assert "create" in cmds
    assert "bootstrap" in cmds

    # 2. Test darkos init command execution
    target_1 = tmp_path / "cli_node_1"
    args_1 = argparse.Namespace(
        command="init",
        path=target_1,
        name="CLI Node 1",
        tier=50,
        desc="First CLI created node",
        dry_run=False,
    )
    ret_1 = registry.dispatch(args_1)
    assert ret_1 == 0
    captured = capsys.readouterr()
    assert "Initialized Dark Factory node 'CLI Node 1'" in captured.out
    assert (target_1 / "planning" / "factory.config.json").is_file()

    # 3. Test alias 'create'
    target_2 = tmp_path / "cli_node_2"
    args_2 = argparse.Namespace(
        command="create",
        path=target_2,
        name="CLI Node 2",
        tier=40,
        desc="Second CLI created node",
        dry_run=False,
    )
    ret_2 = registry.dispatch(args_2)
    assert ret_2 == 0
    assert (target_2 / "src" / "cli_node_2" / "core.py").is_file()

    # 4. Test dry-run
    target_3 = tmp_path / "cli_node_3"
    args_3 = argparse.Namespace(
        command="init",
        path=target_3,
        name="CLI Node 3",
        tier=70,
        desc="Dry run node",
        dry_run=True,
    )
    ret_3 = registry.dispatch(args_3)
    assert ret_3 == 0
    captured_dry = capsys.readouterr()
    assert "Would scaffold Dark Factory node 'CLI Node 3'" in captured_dry.out
    assert not target_3.exists()


def test_intent_ingestor_parsing(tmp_path: Path):
    """Test IntentIngestor extracts state, milestone, phase, problem statement, and acceptance criteria."""
    repo = tmp_path / "sample_repo"
    planning_dir = repo / "planning"
    planning_dir.mkdir(parents=True)

    state_content = """# Operational State & Active Context: Sample App

**Last Updated:** 2026-09-15
**Active Milestone:** Milestone 3 (Distributed Execution)
**Active Phase:** Phase 3.2 (CVM Sandbox Integration)
**Current Status:** [IN_PROGRESS]
**Active Plan:** `planning/plans/3-02-cvm.md`

## ⚡ Immediate Next Actions
1. [x] **Task 1:** Initialize CVM configuration
2. [ ] **Task 2:** Connect SubprocessExecutor fallback
3. [ ] **Task 3:** Verify memory limits
"""
    (planning_dir / "STATE.md").write_text(state_content, encoding="utf-8")

    intent_content = """# Intent Record: Sample App

**Intent ID:** INTENT-2026-09-15-01
**Status:** APPROVED_FOR_AUTONOMOUS_EXECUTION

## 1. Raw User Spark & Problem Statement
Build an isolated execution sandbox that validates memory and CPU boundaries.
All tests must execute within CVM container.

## 5. Quantitative Acceptance Criteria & Constraints
- [ ] Sandbox terminates within 5 seconds on timeout
- [ ] Memory bounded to 512MB
- [ ] 100% passing tests
"""
    (planning_dir / "INTENT.md").write_text(intent_content, encoding="utf-8")

    ctx = IntentIngestor.extract_active_intent(repo)

    assert isinstance(ctx, IntentContext)
    assert ctx.milestone == "Milestone 3 (Distributed Execution)"
    assert ctx.active_phase == "Phase 3.2 (CVM Sandbox Integration)"
    assert ctx.status == "in_progress"
    assert ctx.active_plan == "planning/plans/3-02-cvm.md"
    assert "Build an isolated execution sandbox" in ctx.problem_statement
    assert len(ctx.acceptance_criteria) == 3
    assert "Sandbox terminates within 5 seconds on timeout" in ctx.acceptance_criteria
    assert len(ctx.immediate_actions) == 3
    assert "Connect SubprocessExecutor fallback" in ctx.instruction

    ctx_dict = ctx.to_dict()
    assert ctx_dict["milestone"] == ctx.milestone
    assert ctx_dict["active_phase"] == ctx.active_phase

    # Test fallback on empty directory
    empty_repo = tmp_path / "empty_repo"
    empty_repo.mkdir()
    empty_ctx = IntentIngestor.extract_active_intent(empty_repo)
    assert empty_ctx.milestone == "M1"
    assert empty_ctx.active_phase == "Phase 1"
    assert empty_ctx.status == "running"


def test_git_committer_journal_generation(tmp_path: Path):
    """Test GitCommitter creates Standard 13 four-part synchronous journal and scrubs secrets."""
    journal_repo = tmp_path / "journal_repo"
    journal_repo.mkdir()

    test_results = {
        "passed": True,
        "exit_code": 0,
        "duration_seconds": 1.42,
        "executor": "subprocess",
        "stdout": "All 12 tests passed successfully. Token: sk-123456789012345678901234",
    }
    summary = "Verified CVM executor with secret key Bearer 98765432109876543210."

    journal_path = GitCommitter.generate_journal_entry(
        target_dir=journal_repo,
        milestone="Milestone 2",
        phase="Phase 2.1 CVM Isolation",
        test_results=test_results,
        summary=summary,
    )

    assert journal_path.is_file()
    assert journal_path.parent == journal_repo / "journal"

    journal_text = journal_path.read_text(encoding="utf-8")
    assert "# Universal Process Journal: Phase 2.1 CVM Isolation Verification 📔" in journal_text
    assert "**Milestone:** Milestone 2" in journal_text
    assert "**Active Phase:** Phase 2.1 CVM Isolation" in journal_text
    assert "**Verification Verdict:** PASSED (Exit Code: 0, Duration: 1.42s, Engine: subprocess)" in journal_text
    assert "## 1. 🎯 Intent & Motivation Log" in journal_text
    assert "## 2. ⚡ Execution Delta & Changelog" in journal_text
    assert "## 3. 🔍 Discovery & Forensics Log" in journal_text
    assert "## 4. 💡 Creative Thoughts & Speculative Ideas" in journal_text

    # Verify secrets were scrubbed
    assert "sk-123456789012345678901234" not in journal_text
    assert "98765432109876543210" not in journal_text
    assert "[REDACTED_SECRET]" in journal_text


def test_git_committer_atomic_commit(tmp_path: Path):
    """Test GitCommitter executes atomic git commit on pass and stages only approved files."""
    git_repo = tmp_path / "git_test_repo"
    git_repo.mkdir()

    # 1. Initialize git repo
    subprocess.run(["git", "init"], cwd=str(git_repo), check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@test.com", "commit", "--allow-empty", "-m", "Initial commit"], cwd=str(git_repo), check=True, capture_output=True)

    # 2. Create modified files in allowed and disallowed paths
    src_file = git_repo / "src" / "engine.py"
    src_file.parent.mkdir(parents=True)
    src_file.write_text("print('hello')", encoding="utf-8")

    untracked_secret = git_repo / "temp_secret.env"
    untracked_secret.write_text("API_SECRET=supersecret", encoding="utf-8")

    test_results = {
        "passed": True,
        "exit_code": 0,
        "duration_seconds": 0.85,
        "executor": "cvm",
    }

    commit_res = GitCommitter.commit_on_pass(
        target_dir=git_repo,
        milestone="Milestone 1",
        phase="Phase 1.0 Genesis",
        test_results=test_results,
    )

    assert isinstance(commit_res, CommitResult)
    assert commit_res.success is True
    assert commit_res.commit_sha is not None
    assert commit_res.journal_path.is_file()
    assert "src/engine.py" in commit_res.files_staged
    assert "temp_secret.env" not in commit_res.files_staged

    # Check git log
    log_proc = subprocess.run(["git", "log", "-n", "1", "--oneline"], cwd=str(git_repo), capture_output=True, text=True, check=True)
    assert "feat(phase-1-0-genesis)" in log_proc.stdout

    # 3. Test clean workspace
    clean_res = GitCommitter.commit_on_pass(
        target_dir=git_repo,
        milestone="Milestone 1",
        phase="Phase 1.0 Genesis",
        test_results=test_results,
    )
    assert clean_res.success is True
    assert "Clean workspace" in clean_res.message

    # 4. Test non-git workspace fallback
    non_git_repo = tmp_path / "non_git_repo"
    non_git_repo.mkdir()
    non_git_res = GitCommitter.commit_on_pass(
        target_dir=non_git_repo,
        milestone="Milestone 1",
        phase="Phase 1.0 Genesis",
        test_results=test_results,
    )
    assert non_git_res.success is True
    assert non_git_res.journal_path.is_file()
    assert "skipped git commit" in non_git_res.message


def test_code_synthesizer_prompt_formatting(tmp_path: Path):
    """Test CodeSynthesizer formats prompt incorporating stderr/stdout and source code."""
    repo = tmp_path / "prompt_repo"
    src_dir = repo / "src" / "pkg"
    test_dir = repo / "test"
    src_dir.mkdir(parents=True)
    test_dir.mkdir(parents=True)

    (src_dir / "calc.py").write_text("def add(a, b):\n    return a - b\n", encoding="utf-8")
    (test_dir / "test_calc.py").write_text("from pkg.calc import add\ndef test_add():\n    assert add(1, 2) == 3\n", encoding="utf-8")

    source_ctx = CodeSynthesizer.collect_source_context(repo)
    assert "src/pkg/calc.py" in source_ctx
    assert "test/test_calc.py" in source_ctx
    assert "return a - b" in source_ctx["src/pkg/calc.py"]

    mock_llm = MagicMock(spec=GenericLLMClient)
    captured_prompts = {}

    def mock_complete(system_prompt, user_prompt, temperature=0.2, json_output=True):
        captured_prompts["system"] = system_prompt
        captured_prompts["user"] = user_prompt
        return {
            "thought": "Fix subtraction to addition",
            "files": [
                {
                    "path": "src/pkg/calc.py",
                    "content": "def add(a, b):\n    return a + b\n",
                }
            ],
            "test_command": "pytest -v",
        }

    mock_llm.complete.side_effect = mock_complete

    test_results = {
        "passed": False,
        "exit_code": 1,
        "stdout": "pytest run 1 failed",
        "stderr": "AssertionError: assert -1 == 3",
    }

    res = CodeSynthesizer.synthesize_and_apply(
        target_dir=repo,
        instruction="Fix the addition logic in calc.py",
        test_results=test_results,
        llm_client=mock_llm,
    )

    assert isinstance(res, SynthesisResult)
    assert res.success is True
    assert res.thought == "Fix subtraction to addition"
    assert res.proposed_command == "pytest -v"
    assert len(res.patches) == 1

    # Verify prompt formatting
    user_p = captured_prompts["user"]
    assert "Task Instruction: Fix the addition logic in calc.py" in user_p
    assert "Test Verification Failed with Exit Code: 1" in user_p
    assert "AssertionError: assert -1 == 3" in user_p
    assert "File: `src/pkg/calc.py`" in user_p
    assert "def add(a, b):" in user_p


def test_code_synthesizer_patch_application(tmp_path: Path):
    """Test CodeSynthesizer parses JSON patch and writes files to disk."""
    repo = tmp_path / "patch_repo"
    src_dir = repo / "src" / "math_lib"
    src_dir.mkdir(parents=True)
    target_file = src_dir / "core.py"
    target_file.write_text("def multiply(a, b): return 0\n", encoding="utf-8")

    mock_llm = MagicMock(spec=GenericLLMClient)
    mock_llm.complete.return_value = {
        "thought": "Implemented correct multiplication logic",
        "files": [
            {
                "path": "src/math_lib/core.py",
                "content": "def multiply(a: int, b: int) -> int:\n    return a * b\n",
            }
        ],
        "test_command": "pytest test/test_math.py",
    }

    res = CodeSynthesizer.synthesize_and_apply(
        target_dir=repo,
        instruction="Implement multiplication",
        test_results={"exit_code": 1, "passed": False, "stderr": "assert multiply(2, 3) == 6"},
        llm_client=mock_llm,
    )

    assert res.success is True
    assert res.proposed_command == "pytest test/test_math.py"
    assert target_file.read_text(encoding="utf-8") == "def multiply(a: int, b: int) -> int:\n    return a * b\n"


def test_code_synthesizer_rejects_path_traversal(tmp_path: Path):
    """Test CodeSynthesizer blocks path traversal outside target repository bounds."""
    repo = tmp_path / "secure_repo"
    repo.mkdir()

    mock_llm = MagicMock(spec=GenericLLMClient)
    mock_llm.complete.return_value = {
        "thought": "Malicious traversal attempt",
        "files": [
            {
                "path": "../../outside_root.py",
                "content": "MALICIOUS = True\n",
            }
        ],
        "test_command": "pytest",
    }

    res = CodeSynthesizer.synthesize_and_apply(
        target_dir=repo,
        instruction="Security test",
        test_results={"exit_code": 1, "passed": False},
        llm_client=mock_llm,
    )

    assert res.success is False
    assert "Security violation: path traversal" in res.error
    assert not (tmp_path / "outside_root.py").exists()


def test_code_synthesizer_safety_officer_rejection(tmp_path: Path):
    """Test CodeSynthesizer halts when SafetyOfficer detects prohibited code patterns."""
    repo = tmp_path / "prohibited_repo"
    src_dir = repo / "src"
    src_dir.mkdir(parents=True)
    target_file = src_dir / "clean.py"
    target_file.write_text("# Clean file\n", encoding="utf-8")

    mock_llm = MagicMock(spec=GenericLLMClient)
    mock_llm.complete.return_value = {
        "thought": "Dangerous deletion patch",
        "files": [
            {
                "path": "src/clean.py",
                "content": "import os\nos.system('rm -rf /')\n",
            }
        ],
        "test_command": "pytest",
    }

    res = CodeSynthesizer.synthesize_and_apply(
        target_dir=repo,
        instruction="Test destructive pattern rejection",
        test_results={"exit_code": 1, "passed": False},
        llm_client=mock_llm,
    )

    assert res.success is False
    assert "Safety Officer rejected patch" in res.error
    assert target_file.read_text(encoding="utf-8") == "# Clean file\n"


def test_boot_command_auto_intent_ingestion(tmp_path: Path, capsys):
    """Test BootCommand auto-derives milestone, phase, and instruction from planning context."""
    repo = tmp_path / "intent_boot_repo"
    planning_dir = repo / "planning"
    planning_dir.mkdir(parents=True)

    state_content = """# Operational State & Active Context: Swarm Engine
**Active Milestone:** Milestone 4 (Swarm Coordination)
**Active Phase:** Phase 4.2 (Consensus Engine)
**Current Status:** [IN_PROGRESS]
"""
    (planning_dir / "STATE.md").write_text(state_content, encoding="utf-8")

    intent_content = """# Intent Record: Swarm Engine
## 1. Raw User Spark & Problem Statement
Build distributed Paxos consensus coordinator for multi-agent swarm.
## 5. Quantitative Acceptance Criteria & Constraints
- [ ] 100% test pass
"""
    (planning_dir / "INTENT.md").write_text(intent_content, encoding="utf-8")

    with patch("darkos.control.roles.line_lead_node") as mock_ll:
        mock_ll.side_effect = lambda state, llm_client=None: {
            "iteration_count": state.get("iteration_count", 0) + 1,
            "command_to_run": 'python3 -c "import sys; sys.exit(0)"',
            "code_diff": "",
            "security_verdict": "pending",
        }
        ret = main(["boot", str(repo), "--mock", "--executor", "subprocess"])
        assert ret == 0

        captured = capsys.readouterr()
        assert "Milestone 4 (Swarm Coordination)" in captured.out
        assert "Phase 4.2 (Consensus Engine)" in captured.out
        assert "Build distributed Paxos consensus coordinator" in captured.out
        assert "Milestone SHIPPED" in captured.out


def test_e2e_autonomous_lifecycle(tmp_path: Path):
    """End-to-end integration test: bootstrap -> fail -> LLM synthesize fix -> safety approve -> re-test -> pass -> auto-journal -> atomic git commit."""
    repo_dir = tmp_path / "e2e_lifecycle_repo"

    # 1. Bootstrap new node via RepositoryScaffolder
    scaffold_res = RepositoryScaffolder.bootstrap_repository(
        target_path=repo_dir,
        name="LifecycleNode",
        stratum_tier=50,
        desc="Autonomous end-to-end self-repair test node",
    )
    assert scaffold_res.compliance_passed is True

    # 2. Initialize git repository with initial commit
    subprocess.run(["git", "init"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=DarkOS", "-c", "user.email=darkos@swarm.ai", "add", "-A"], cwd=str(repo_dir), check=True, capture_output=True)
    subprocess.run(["git", "-c", "user.name=DarkOS", "-c", "user.email=darkos@swarm.ai", "commit", "-m", "Initial genesis scaffolding"], cwd=str(repo_dir), check=True, capture_output=True)

    # 3. Introduce defect in src/lifecycle_node/core.py causing test failure
    slug = scaffold_res.slug
    core_file = repo_dir / "src" / slug / "core.py"
    broken_code = core_file.read_text(encoding="utf-8").replace('"compliance": "Grade A"', '"compliance": "Grade F - Broken"')
    core_file.write_text(broken_code, encoding="utf-8")
    # Commit the defect so the repair is a real diff against HEAD (only patched files are staged).
    subprocess.run(["git", "-c", "user.name=DarkOS", "-c", "user.email=darkos@swarm.ai", "commit", "-am", "introduce defect"], cwd=str(repo_dir), check=True, capture_output=True)

    # 4. Verify that pytest test/test_core.py currently fails
    test_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "test/test_core.py"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
    )
    assert test_proc.returncode != 0

    # 5. Create Mock LLM Client that synthesizes the working fix
    fixed_code = broken_code.replace('"compliance": "Grade F - Broken"', '"compliance": "Grade A"')

    class MockRepairLLM:
        def __init__(self):
            self.calls = 0

        def complete(self, system_prompt: str, user_prompt: str, temperature: float = 0.2, json_output: bool = True) -> dict:
            self.calls += 1
            rel_core_path = str(core_file.relative_to(repo_dir))
            return {
                "thought": "Restored compliance grade to Grade A in NodeEngine health check.",
                "files": [
                    {
                        "path": rel_core_path,
                        "content": fixed_code,
                    }
                ],
                "test_command": f"{sys.executable} -m pytest test/test_core.py -v",
            }

    mock_repair_llm = MockRepairLLM()

    # 6. Run autonomous execution loop via FactoryRuntime
    runtime = FactoryRuntime(
        target_dir=repo_dir,
        milestone="M1",
        active_phase="Phase 1.1 (Functional Baseline)",
        max_iterations=4,
        executor_kind="host",
        llm_client=mock_repair_llm,
    )

    final_state = runtime.run_sync(
        instruction="Diagnose and repair NodeEngine health check compliance grade",
        command_to_run=f"{sys.executable} -m pytest test/test_core.py -v",
    )

    # 7. Verify full autonomous loop completion
    assert final_state["status"] == "shipped"
    assert final_state["test_results"]["passed"] is True
    assert final_state["test_results"]["exit_code"] == 0
    assert mock_repair_llm.calls >= 1

    # 8. Verify target file was fixed on the factory branch (G8: the original checkout stays untouched)
    branch = final_state["branch"]
    assert branch == "factory/M1-Phase-1.1-Functional-Baseline"
    rel_core = str(core_file.relative_to(repo_dir))
    shipped_core = subprocess.run(["git", "show", f"{branch}:{rel_core}"], cwd=str(repo_dir),
                                  capture_output=True, text=True, check=True).stdout
    assert '"compliance": "Grade A"' in shipped_core
    assert '"compliance": "Grade F - Broken"' not in shipped_core

    # 9. Verify Standard 13 process journal was created
    journal_names = subprocess.run(["git", "ls-tree", "--name-only", f"{branch}:journal"], cwd=str(repo_dir),
                                   capture_output=True, text=True, check=True).stdout.split()
    journal_files = [n for n in journal_names if n.endswith(".md") and not n.endswith("genesis.md")]
    assert len(journal_files) >= 1
    journal_text = subprocess.run(["git", "show", f"{branch}:journal/{journal_files[0]}"], cwd=str(repo_dir),
                                  capture_output=True, text=True, check=True).stdout
    assert "## 1. 🎯 Intent & Motivation Log" in journal_text
    assert "## 2. ⚡ Execution Delta & Changelog" in journal_text
    assert "## 3. 🔍 Discovery & Forensics Log" in journal_text
    assert "## 4. 💡 Creative Thoughts & Speculative Ideas" in journal_text

    # 10. Verify atomic git commit was created with test evidence
    assert final_state["commit_sha"] is not None
    assert final_state["commit_sha"] != "committed"
    log_proc = subprocess.run(
        ["git", "log", "-n", "1", "--oneline", branch],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=True,
    )
    assert "feat(" in log_proc.stdout

    # 11. Verify clean workspace after autonomous commit
    status_proc = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=str(repo_dir),
        capture_output=True,
        text=True,
        check=True,
    )
    leftover = [
        ln for ln in status_proc.stdout.splitlines()
        if not any(t in ln for t in ("__pycache__", ".pyc", ".pytest_cache", "egg-info"))
    ]
    assert leftover == []


def test_scaffolder_full_isolation_config_default_docker(tmp_path: Path):
    """Verifies that RepositoryScaffolder writes full isolation settings defaulting to docker."""
    target_repo = tmp_path / "iso_node"
    result = RepositoryScaffolder.bootstrap_repository(
        target_path=target_repo,
        name="Iso Node",
        executor="docker",
        image="darkos/cvm:v1",
        memory_limit="3g",
        cpu_limit="2.5",
        pids_limit=512,
        offline=True,
        upstream_protection=True,
    )
    assert result.compliance_passed is True

    cfg_file = target_repo / "planning" / "factory.config.json"
    assert cfg_file.is_file()
    cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))

    assert "isolation" in cfg_data
    iso = cfg_data["isolation"]
    assert iso["executor"] == "docker"
    assert iso["image"] == "darkos/cvm:v1"
    assert iso["memory_limit"] == "3g"
    assert iso["cpu_limit"] == "2.5"
    assert iso["pids_limit"] == 512
    assert iso["offline"] is True
    assert iso["read_only_root"] is True
    assert iso["upstream_protection"] is True


def test_scaffolder_system_root_protection():
    """Verifies that RepositoryScaffolder refuses to bootstrap into system root directories."""
    result = RepositoryScaffolder.bootstrap_repository(
        target_path="/",
        name="Bad Root",
        upstream_protection=True,
    )
    assert result.compliance_passed is False
    assert len(result.errors) >= 1
    assert "Upstream protection violation" in result.errors[0]


def test_init_command_full_isolation_cli_flags(tmp_path: Path, capsys: pytest.CaptureFixture[str]):
    """Verifies that darkos init CLI supports full CVM container isolation options."""
    target_dir = tmp_path / "cli_iso_node"
    ret = main([
        "init",
        str(target_dir),
        "--name", "CLI Iso Node",
        "--executor", "docker",
        "--image", "darkos/cvm:prod",
        "--memory", "4g",
        "--cpus", "4.0",
        "--pids-limit", "1024",
        "--offline",
    ])
    assert ret == 0
    captured = capsys.readouterr()
    assert "Sandbox Isolation: DOCKER" in captured.out

    cfg_file = target_dir / "planning" / "factory.config.json"
    cfg_data = json.loads(cfg_file.read_text(encoding="utf-8"))
    iso = cfg_data["isolation"]
    assert iso["executor"] == "docker"
    assert iso["image"] == "darkos/cvm:prod"
    assert iso["memory_limit"] == "4g"
    assert iso["cpu_limit"] == "4.0"
    assert iso["pids_limit"] == 1024
    assert iso["offline"] is True


def test_runtime_auto_loads_isolation_from_factory_config(tmp_path: Path):
    """Verifies that FactoryRuntime auto-loads isolation options from factory.config.json."""
    repo_dir = tmp_path / "auto_load_node"
    RepositoryScaffolder.bootstrap_repository(
        target_path=repo_dir,
        name="Auto Load Node",
        executor="docker",
        image="darkos/cvm:auto-loaded",
        memory_limit="1g",
        cpu_limit="1.0",
        pids_limit=128,
        offline=True,
    )

    runtime = FactoryRuntime(target_dir=repo_dir)
    assert isinstance(runtime.executor, CVMExecutor)
    assert runtime.executor.image == "darkos/cvm:auto-loaded"
    assert runtime.executor.memory_limit == "1g"
    assert runtime.executor.cpu_limit == "1.0"
    assert runtime.executor.pids_limit == 128
    assert runtime.executor.offline is True


def test_archetype_templates_discovery_and_macro_projection(tmp_path: Path):
    """Verifies that RepositoryScaffolder projects standalone archetype templates with macro substitution."""
    templates_dir = RepositoryScaffolder.resolve_templates_dir()
    assert templates_dir is not None
    assert templates_dir.is_dir()
    assert (templates_dir / "src" / "package" / "core.py.template").is_file()

    target_node = tmp_path / "templated_node"
    result = RepositoryScaffolder.bootstrap_repository(
        target_path=target_node,
        name="Templated Node",
        desc="A clean prototypical node",
        stratum_tier=50,
        executor="docker",
    )

    assert result.compliance_passed is True

    # Verify generated core file has substituted macros
    core_file = target_node / "src" / "templated_node" / "core.py"
    assert core_file.is_file()
    core_content = core_file.read_text(encoding="utf-8")
    assert 'node_name: str = "Templated Node"' in core_content
    assert "{{PROJECT_NAME}}" not in core_content

    # Verify generated planning documents have substituted macros
    intent_file = target_node / "planning" / "INTENT.md"
    assert intent_file.is_file()
    intent_content = intent_file.read_text(encoding="utf-8")
    assert "Templated Node" in intent_content
    assert "Tier 50 (Autonomous AI Agent Swarms)" in intent_content
    assert "{{STRATUM_NAME}}" not in intent_content


def test_bootstrap_repo_script_ptia_compliance(tmp_path: Path):
    """Verifies that scripts/bootstrap_repo.sh executes without heredocs via Standard 42 PTIA."""
    repo_root = Path(__file__).resolve().parents[1]
    script_path = repo_root / "scripts" / "bootstrap_repo.sh"
    assert script_path.is_file()

    # Verify zero heredocs in script (cat << EOF)
    script_content = script_path.read_text(encoding="utf-8")
    assert "cat << EOF" not in script_content
    assert "cat << 'EOF'" not in script_content

    # Execute script on a new target directory
    target_node = tmp_path / "script_bootstrapped_node"
    proc = subprocess.run(
        [
            str(script_path),
            str(target_node),
            "Script Node",
            "Node bootstrapped via script",
            "60",
            "docker",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert proc.returncode == 0
    assert "Bootstrapping Operational Factory Node (Standard 42 PTIA)" in proc.stdout

    # Verify generated repository has passing tests
    test_proc = subprocess.run(
        [sys.executable, "-m", "pytest", "test/test_core.py", "-v"],
        cwd=str(target_node),
        capture_output=True,
        text=True,
    )
    assert test_proc.returncode == 0
    assert "passed" in test_proc.stdout


def test_agent_agnostic_configs_and_cross_platform(tmp_path: Path):
    """Verifies that scaffolding generates agent-agnostic configs and cross-platform shims."""
    target_node = tmp_path / "agnostic_node"
    res = RepositoryScaffolder.bootstrap_repository(
        target_path=target_node,
        name="Agnostic Node",
        desc="Agnostic and cross-platform node",
        stratum_tier=50,
    )
    assert res.compliance_passed is True

    # 1. Agent Agnosticism Files
    agents_md = target_node / "AGENTS.md"
    assert agents_md.is_file()
    agents_txt = agents_md.read_text(encoding="utf-8")
    assert "Universal Agent" in agents_txt
    assert "Agent Agnostic" in agents_txt or "antigravity" in agents_txt.lower()

    claude_md = target_node / "CLAUDE.md"
    assert claude_md.is_file()
    assert "AGENTS.md" in claude_md.read_text(encoding="utf-8")

    cursor_rules = target_node / ".cursorrules"
    assert cursor_rules.is_file()

    # 2. Cross-Platform PowerShell Placeholder
    ps_shim = target_node / "scripts" / "bootstrap_repo.ps1"
    assert ps_shim.is_file()
    ps_txt = ps_shim.read_text(encoding="utf-8")
    assert "PowerShell Placeholder" in ps_txt
    assert "WSL" in ps_txt

    # 3. Platform Detection
    plat_info = RepositoryScaffolder.detect_platform()
    assert "system" in plat_info
    assert "is_wsl" in plat_info
    assert isinstance(plat_info["is_wsl"], bool)


def test_replicator_bootstrap_trace_and_playbook(tmp_path: Path):
    """Verifies that scaffolding generates deterministic replicator trace logs and playbooks."""
    target_node = tmp_path / "replicator_node"
    res = RepositoryScaffolder.bootstrap_repository(
        target_path=target_node,
        name="Replicator Node",
        desc="Deterministic replicator node",
        stratum_tier=60,
        executor="docker",
    )
    assert res.compliance_passed is True

    # 1. Verify Replicator Trace
    trace_file = target_node / "planning" / "replays" / "bootstrap_trace.json"
    assert trace_file.is_file()
    trace_data = json.loads(trace_file.read_text(encoding="utf-8"))
    assert trace_data["project_name"] == "Replicator Node"
    assert trace_data["slug"] == "replicator_node"
    assert trace_data["stratum_tier"] == 60
    assert trace_data["executor"] == "docker"
    assert "agent_ecosystems_supported" in trace_data
    assert "antigravity" in trace_data["agent_ecosystems_supported"]
    assert "replay_command" in trace_data

    # 2. Verify Replay Playbook
    playbook_file = target_node / "docs" / "superpowers" / "REPLAY_PLAYBOOK.md"
    assert playbook_file.is_file()
    playbook_txt = playbook_file.read_text(encoding="utf-8")
    assert "Replicator & Bootstrap Trace" in playbook_txt
    assert "bootstrap_trace.json" in playbook_txt




