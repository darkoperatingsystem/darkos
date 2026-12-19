"""Tests for Phase 3 Spec-Driven Test Synthesizer & SHA-256 Hash Lock."""

from dataclasses import dataclass
from pathlib import Path
from typing import List

import pytest

from darkos.control.llm_mock import MockLLMClient
from darkos.control.test_synth import (
    SpecTestSynthesizer,
    TestLockManifest,
    TestLockViolationError,
)
from darkos.isolation.executor import SubprocessExecutor


@dataclass
class _StubSpec:
    title: str
    acceptance_criteria: List[str]


class _BadSyntaxLLM:
    provider = "stub"

    def complete(self, system_prompt: str, user_prompt: str, json_output: bool = True):
        return {
            "files": [
                {
                    "path": "test/test_broken.py",
                    "content": "def test_bad(:\n    assert False\n",
                }
            ]
        }


class _ValidLLM:
    provider = "stub"

    def complete(self, system_prompt: str, user_prompt: str, json_output: bool = True):
        return {
            "files": [
                {
                    "path": "test/test_llm_spec.py",
                    "content": "def test_llm_criterion():\n    assert False, 'not built yet'\n",
                }
            ]
        }


def test_synthesized_tests_fail_on_red_baseline_deterministic(tmp_path: Path) -> None:
    spec = _StubSpec(
        title="Widget Service",
        acceptance_criteria=["Create widget returns 201", "List widgets returns JSON array"],
    )
    synth = SpecTestSynthesizer()

    test_paths = synth.synthesize_tests(tmp_path, spec, dag=None, llm_client=None)
    assert len(test_paths) == 1
    assert test_paths[0].relative_to(tmp_path).as_posix() == "test/test_acceptance_spec.py"

    manifest = synth.verify_red_baseline(tmp_path, test_paths)
    assert isinstance(manifest, TestLockManifest)
    assert manifest.red_failed_count == 2
    assert "test/test_acceptance_spec.py" in manifest.hashes
    assert len(manifest.hashes["test/test_acceptance_spec.py"]) == 64
    assert synth.verify_lock_intact(tmp_path, manifest) == []
    synth.assert_lock_intact(tmp_path, manifest)


def test_synthesized_tests_with_mock_llm_and_executor(tmp_path: Path) -> None:
    spec = _StubSpec(title="Auth", acceptance_criteria=["Login issues JWT"])
    synth = SpecTestSynthesizer()

    test_paths = synth.synthesize_tests(tmp_path, spec, dag={"nodes": []}, llm_client=MockLLMClient())
    manifest = synth.verify_red_baseline(tmp_path, test_paths, executor=SubprocessExecutor)
    assert manifest.red_failed_count >= 1
    assert synth.verify_lock_intact(tmp_path, manifest) == []


def test_synthesized_tests_with_valid_llm(tmp_path: Path) -> None:
    spec = _StubSpec(title="LLM", acceptance_criteria=["Criterion A"])
    synth = SpecTestSynthesizer()

    test_paths = synth.synthesize_tests(tmp_path, spec, dag=None, llm_client=_ValidLLM())
    manifest = synth.verify_red_baseline(tmp_path, test_paths)
    assert manifest.red_failed_count == 1
    assert "test/test_llm_spec.py" in manifest.hashes


def test_syntax_broken_llm_output_raises_without_writing_or_locking(tmp_path: Path) -> None:
    spec = _StubSpec(title="Broken", acceptance_criteria=["Must parse"])
    synth = SpecTestSynthesizer()

    with pytest.raises(SyntaxError):
        synth.synthesize_tests(tmp_path, spec, dag=None, llm_client=_BadSyntaxLLM())

    assert not (tmp_path / "test" / "test_broken.py").exists()


def test_syntax_broken_file_halts_verify_red_baseline(tmp_path: Path) -> None:
    test_file = tmp_path / "test" / "test_bad_syntax.py"
    test_file.parent.mkdir(parents=True)
    test_file.write_text("def test_oops(:\n    pass\n", encoding="utf-8")

    synth = SpecTestSynthesizer()
    with pytest.raises(SyntaxError):
        synth.verify_red_baseline(tmp_path, [test_file])


def test_mutating_or_deleting_locked_test_triggers_lock_violation(tmp_path: Path) -> None:
    spec = _StubSpec(title="Lock", acceptance_criteria=["Immutable test"])
    synth = SpecTestSynthesizer()
    test_paths = synth.synthesize_tests(tmp_path, spec, dag=None)
    manifest = synth.verify_red_baseline(tmp_path, test_paths)

    # Mutate locked test file (e.g. weakening assertion)
    test_paths[0].write_text("def test_acceptance_01_immutable_test():\n    assert True\n", encoding="utf-8")
    mismatches = synth.verify_lock_intact(tmp_path, manifest)
    assert mismatches == ["test/test_acceptance_spec.py"]
    with pytest.raises(TestLockViolationError):
        synth.assert_lock_intact(tmp_path, manifest)

    # Delete locked test file
    test_paths[0].unlink()
    assert synth.verify_lock_intact(tmp_path, manifest) == ["test/test_acceptance_spec.py"]
    with pytest.raises(TestLockViolationError):
        synth.assert_lock_intact(tmp_path, manifest)
