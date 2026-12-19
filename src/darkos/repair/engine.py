"""Cognitive Code Repair Engine executing iterative compiler feedback loops (Standard 50 / Standard 31)."""

from __future__ import annotations

import ast
import difflib
from pathlib import Path
from typing import List, Optional

from .diagnostics import ASTDeficitDiagnoser
from .llm import LLMDriver, MockRepairDriver
from .models import (
    RepairExecutionRecord,
    RepairExecutionSummary,
    RepairPromptPayload,
)
from .prompt import RepairPromptSynthesizer
from .sandbox import COWSandbox


class CognitiveRepairEngine:
    """Orchestrates transactional sandbox repair loops with LLM inference and AST validation."""

    def __init__(
        self,
        repo_path: Path | str,
        driver: Optional[LLMDriver] = None,
        max_retries: int = 3,
    ) -> None:
        self.repo_path = Path(repo_path).resolve()
        self.driver = driver or MockRepairDriver()
        self.max_retries = max_retries

    def repair_repository(
        self,
        apply: bool = False,
        dry_run: bool = True,
    ) -> RepairExecutionSummary:
        """Executes the cognitive repair cycle inside an isolated COW sandbox."""
        summary = RepairExecutionSummary(
            repo_name=self.repo_path.name,
            repo_path=str(self.repo_path),
            dry_run=dry_run,
        )

        sandbox = COWSandbox(self.repo_path)
        sandbox_dir = sandbox.create()

        try:
            diagnoser = ASTDeficitDiagnoser(sandbox_dir)
            synthesizer = RepairPromptSynthesizer(sandbox_dir)
            plan = synthesizer.synthesize_plan()

            summary.total_files_evaluated = len(plan.payloads)
            repaired_files: List[str] = []

            for payload in plan.payloads:
                rec = self._repair_file(sandbox_dir, payload, dry_run=dry_run)
                summary.records.append(rec)
                if rec.status in ("CONVERGED", "SIMULATED"):
                    summary.files_repaired += 1
                    summary.total_deficits_resolved += (rec.initial_deficits - rec.final_deficits)
                    if rec.status == "CONVERGED":
                        repaired_files.append(payload.target_file)
                else:
                    summary.files_failed += 1

            # Transactional sync back if applied and not dry run
            if apply and not dry_run and repaired_files:
                sandbox.sync_back(files=repaired_files)

        finally:
            sandbox.cleanup()

        return summary

    def _repair_file(
        self,
        sandbox_dir: Path,
        payload: RepairPromptPayload,
        dry_run: bool = True,
    ) -> RepairExecutionRecord:
        """Executes iterative repair attempts on a single file within the sandbox."""
        target_path = sandbox_dir / payload.target_file
        original_content = payload.file_content
        initial_deficits = len(payload.deficits)

        if dry_run:
            return RepairExecutionRecord(
                file_path=payload.target_file,
                initial_deficits=initial_deficits,
                final_deficits=0,
                attempts=1,
                status="SIMULATED",
                patch_diff="",
            )

        current_payload = payload
        last_error = ""

        for attempt in range(1, self.max_retries + 1):
            try:
                candidate_code = self.driver.generate_repair(current_payload)
            except Exception as e:
                last_error = str(e)
                continue

            # Verify candidate compiles into valid AST (Inv-Repair-AST-63)
            try:
                ast.parse(candidate_code, filename=str(target_path))
            except SyntaxError as e:
                last_error = f"AST parse failed on attempt {attempt}: {e}"
                # Update payload to feed back compiler error into LLM loop
                current_payload.user_prompt += f"\n\nPrevious attempt failed with syntax error: {e}"
                continue

            # Apply candidate mutation in sandbox
            target_path.write_text(candidate_code, encoding="utf-8")

            # Check remaining deficits
            diagnoser = ASTDeficitDiagnoser(sandbox_dir)
            remaining = diagnoser.diagnose_file(target_path, rel_path=payload.target_file)

            diff = "".join(
                difflib.unified_diff(
                    original_content.splitlines(keepends=True),
                    candidate_code.splitlines(keepends=True),
                    fromfile=f"a/{payload.target_file}",
                    tofile=f"b/{payload.target_file}",
                )
            )

            if len(remaining) == 0 or len(remaining) < initial_deficits:
                return RepairExecutionRecord(
                    file_path=payload.target_file,
                    initial_deficits=initial_deficits,
                    final_deficits=len(remaining),
                    attempts=attempt,
                    status="CONVERGED",
                    patch_diff=diff,
                )

        return RepairExecutionRecord(
            file_path=payload.target_file,
            initial_deficits=initial_deficits,
            final_deficits=initial_deficits,
            attempts=self.max_retries,
            status="FAILED",
            error_message=last_error or "Exhausted retries without deficit resolution",
        )
