"""Non-destructive document injection engine with atomic writes and CRMA isolation."""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Optional

from .anchor_parser import AnchorParser
from .models import InjectionAction, InjectionResult, InjectionSpec, VerificationResult


class AnchorInjector:
    """Safely injects and synchronizes non-destructive blocks in markdown and text files."""

    @staticmethod
    def render_block(block_id: str, content: str, header_comment: Optional[str] = None) -> str:
        """Renders complete demarcated block string."""
        clean_content = content.strip()
        lines = [f"<!-- SEED_BRAIN_GH_START: {block_id} -->"]
        if header_comment:
            lines.append(f"<!-- {header_comment.strip()} -->")
        lines.append(clean_content)
        lines.append(f"<!-- SEED_BRAIN_GH_END: {block_id} -->")
        return "\n".join(lines)

    @classmethod
    def inject(cls, spec: InjectionSpec, repo_root: Optional[Path] = None) -> InjectionResult:
        """Injects or replaces a block in the specified target file with CRMA jail checks."""
        target_path = Path(spec.target_file).resolve()

        if repo_root:
            root_resolved = Path(repo_root).resolve()
            try:
                target_path.relative_to(root_resolved)
            except ValueError:
                return InjectionResult(
                    target_file=str(target_path),
                    block_id=spec.block_id,
                    action=InjectionAction.SKIPPED,
                    success=False,
                    error=f"CRMA boundary violation: target path {target_path} escapes root {root_resolved}",
                )

        target_path.parent.mkdir(parents=True, exist_ok=True)
        new_block_str = cls.render_block(spec.block_id, spec.content, spec.header_comment)

        if not target_path.exists():
            if not spec.create_if_missing:
                return InjectionResult(
                    target_file=str(target_path),
                    block_id=spec.block_id,
                    action=InjectionAction.SKIPPED,
                    success=False,
                    error="Target file does not exist and create_if_missing is False",
                )
            cls._atomic_write(target_path, new_block_str + "\n")
            return InjectionResult(
                target_file=str(target_path),
                block_id=spec.block_id,
                action=InjectionAction.INSERTED,
                success=True,
                bytes_written=len(new_block_str.encode("utf-8")),
            )

        original_content = target_path.read_text(encoding="utf-8")
        pattern = re.compile(
            rf"<!--\s*(?:SEED_BRAIN_GH_START|DARKOS_SEED_START):\s*{re.escape(spec.block_id)}\s*-->.*?"
            rf"<!--\s*(?:SEED_BRAIN_GH_END|DARKOS_SEED_END):\s*{re.escape(spec.block_id)}\s*-->",
            re.DOTALL,
        )

        match = pattern.search(original_content)
        if match:
            existing_block = match.group(0)
            if existing_block == new_block_str:
                return InjectionResult(
                    target_file=str(target_path),
                    block_id=spec.block_id,
                    action=InjectionAction.UNCHANGED,
                    success=True,
                    bytes_written=0,
                )

            updated_content = (
                original_content[:match.start()]
                + new_block_str
                + original_content[match.end():]
            )
            cls._atomic_write(target_path, updated_content)
            return InjectionResult(
                target_file=str(target_path),
                block_id=spec.block_id,
                action=InjectionAction.REPLACED,
                success=True,
                bytes_written=len(updated_content.encode("utf-8")),
            )
        else:
            separator = "\n\n" if original_content.strip() else ""
            updated_content = original_content.rstrip() + separator + new_block_str + "\n"
            cls._atomic_write(target_path, updated_content)
            return InjectionResult(
                target_file=str(target_path),
                block_id=spec.block_id,
                action=InjectionAction.INSERTED,
                success=True,
                bytes_written=len(updated_content.encode("utf-8")),
            )

    @classmethod
    def verify_file(cls, file_path: Path) -> VerificationResult:
        """Verifies that all block anchors in a file are balanced and non-overlapping."""
        path = Path(file_path).resolve()
        if not path.exists():
            return VerificationResult(target_file=str(path), is_valid=False, errors=["File does not exist"])

        content = path.read_text(encoding="utf-8", errors="ignore")
        is_valid, count, unbal, errs = AnchorParser.verify_anchors(content)
        return VerificationResult(
            target_file=str(path),
            is_valid=is_valid,
            balanced_anchors_count=count,
            unbalanced_anchors=unbal,
            errors=errs,
        )

    @staticmethod
    def _atomic_write(file_path: Path, content: str) -> None:
        """Safely writes content to file using atomic replacement."""
        dir_path = file_path.parent
        with tempfile.NamedTemporaryFile("w", dir=dir_path, delete=False, encoding="utf-8") as tf:
            tf.write(content)
            temp_name = tf.name
        os.replace(temp_name, file_path)


# Backward-compatibility alias
DocumentInjector = AnchorInjector
