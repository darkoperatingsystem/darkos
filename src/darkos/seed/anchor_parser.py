"""Stateful anchor parser with code-fence immunity for non-destructive block extraction."""

from __future__ import annotations

import re
from typing import List, Tuple

START_REGEX = re.compile(r"<!--\s*(?:SEED_BRAIN_GH_START|DARKOS_SEED_START):\s*([a-zA-Z0-9_\-\.]+)\s*-->")
END_REGEX = re.compile(r"<!--\s*(?:SEED_BRAIN_GH_END|DARKOS_SEED_END):\s*([a-zA-Z0-9_\-\.]+)\s*-->")


class AnchorParser:
    """Parses and verifies block anchors while guaranteeing immunity inside code fences."""

    @classmethod
    def mask_code_fences(cls, content: str) -> str:
        """Replaces lines inside markdown code fences with whitespace preserving exact offsets."""
        lines = content.splitlines(keepends=True)
        masked_lines: List[str] = []
        in_fence = False
        fence_marker = ""

        for line in lines:
            stripped = line.strip()
            if stripped.startswith("```") or stripped.startswith("~~~"):
                marker = stripped[:3]
                if not in_fence:
                    in_fence = True
                    fence_marker = marker
                    masked_lines.append(line)
                elif marker == fence_marker:
                    in_fence = False
                    masked_lines.append(line)
                else:
                    masked_lines.append(" " * (len(line) - 1) + "\n" if line.endswith("\n") else " " * len(line))
            elif in_fence:
                # Mask entire content inside fence with spaces
                masked_lines.append(" " * (len(line) - 1) + "\n" if line.endswith("\n") else " " * len(line))
            else:
                # Mask inline code spans with equivalent spaces to preserve character offsets
                masked_line = re.sub(r"(`+)(.+?)\1", lambda m: " " * len(m.group(0)), line)
                masked_lines.append(masked_line)

        return "".join(masked_lines)

    @classmethod
    def find_markers(cls, content: str) -> Tuple[List[re.Match], List[re.Match]]:
        """Finds start and end markers excluding occurrences within code fences."""
        masked = cls.mask_code_fences(content)
        starts = list(START_REGEX.finditer(masked))
        ends = list(END_REGEX.finditer(masked))
        return starts, ends

    @classmethod
    def verify_anchors(cls, content: str) -> Tuple[bool, int, List[str], List[str]]:
        """Verifies that all block anchors are balanced, properly ordered, and non-overlapping."""
        starts, ends = cls.find_markers(content)
        start_ids = [m.group(1) for m in starts]
        end_ids = [m.group(1) for m in ends]

        unbalanced: List[str] = []
        errors: List[str] = []

        if len(starts) != len(ends):
            errors.append(f"Mismatched count: {len(starts)} start markers vs {len(ends)} end markers")

        for s_id in start_ids:
            if s_id not in end_ids:
                unbalanced.append(s_id)
                errors.append(f"Missing end marker for block ID: {s_id}")

        for e_id in end_ids:
            if e_id not in start_ids:
                unbalanced.append(e_id)
                errors.append(f"Missing start marker for block ID: {e_id}")

        for s_match in starts:
            s_id = s_match.group(1)
            matching_end = next((e for e in ends if e.group(1) == s_id), None)
            if matching_end and matching_end.start() < s_match.end():
                errors.append(f"End marker precedes start marker for block ID: {s_id}")

        is_valid = len(errors) == 0
        balanced_count = len(starts) if is_valid else 0
        return is_valid, balanced_count, list(set(unbalanced)), errors
