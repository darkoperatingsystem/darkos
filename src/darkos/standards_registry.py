"""Registry and parser for Dark Software Factory Standards."""

from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional


@dataclass
class FactoryStandard:
    number: int
    title: str
    status: str
    tier: str
    file_name: str
    summary: str


class StandardsRegistry:
    """Manages the formal library of Dark Factory Standards."""

    @classmethod
    def load_standards(cls, standards_dir: Optional[Path] = None) -> List[FactoryStandard]:
        if not standards_dir or not standards_dir.is_dir():
            # Default to bundled standards directory
            standards_dir = Path(__file__).resolve().parent.parent.parent / "standards"

        standards: List[FactoryStandard] = []
        if not standards_dir.is_dir():
            return standards

        for md_file in sorted(standards_dir.glob("*.md")):
            try:
                num_str = md_file.name.split("_")[0]
                num = int(num_str)
            except ValueError:
                continue

            title = md_file.name
            status = "MANDATORY"
            tier = "Tier 0"
            summary = ""

            with open(md_file, "r", encoding="utf-8") as f:
                lines = f.readlines()

            for line in lines:
                sline = line.strip()
                if sline.startswith("# Standard"):
                    title = sline.lstrip("# ").strip()
                elif sline.startswith("**Status:**"):
                    status = sline.replace("**Status:**", "").strip()
                elif sline.startswith("**Lattice Tier:**"):
                    tier = sline.replace("**Lattice Tier:**", "").strip()
                elif sline.startswith("> **"):
                    summary = sline.strip("> *\"")

            standards.append(
                FactoryStandard(
                    number=num,
                    title=title,
                    status=status,
                    tier=tier,
                    file_name=md_file.name,
                    summary=summary[:120] if summary else "No summary",
                )
            )

        return sorted(standards, key=lambda s: s.number)
