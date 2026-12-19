"""Synchronization coordinator managing repository injection and verification."""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional

from .indexer import CollectiveIndexer
from .injector import AnchorInjector
from .models import (
    CollectiveRepoRecord,
    InjectionResult,
    InjectionSpec,
    VerificationResult,
)


class CollectiveSyncEngine:
    """Coordinates non-destructive seeding and document verification across repositories."""

    def __init__(
        self,
        feed_path: Optional[Path] = None,
        db_path: Optional[Path | str] = None,
    ) -> None:
        self.records: Dict[str, CollectiveRepoRecord] = CollectiveIndexer.load_from_feed(
            feed_path=feed_path, db_path=db_path
        )

    def inject_repository(
        self,
        target_repo: Path,
        block_id: str = "ecosystem-synergy",
    ) -> List[InjectionResult]:
        """Injects passive ecosystem directives and knowledge into a repository."""
        repo_path = Path(target_repo).resolve()
        repo_name = repo_path.name
        results: List[InjectionResult] = []

        block_content = CollectiveIndexer.render_repo_ecosystem_block(repo_name, self.records)

        # 1. Inject into .planning/codebase/ECOSYSTEM.md
        eco_file = repo_path / ".planning" / "codebase" / "ECOSYSTEM.md"
        results.append(
            AnchorInjector.inject(
                InjectionSpec(
                    target_file=eco_file,
                    block_id=f"{block_id}-codebase",
                    content=block_content,
                    create_if_missing=True,
                ),
                repo_root=repo_path,
            )
        )

        # 2. Inject into .planning/PROJECT.md if present
        project_file = repo_path / ".planning" / "PROJECT.md"
        if project_file.exists():
            results.append(
                AnchorInjector.inject(
                    InjectionSpec(
                        target_file=project_file,
                        block_id=f"{block_id}-project",
                        content=block_content,
                        create_if_missing=False,
                    ),
                    repo_root=repo_path,
                )
            )

        return results

    def seed_master_index(self, target_repo: Path) -> InjectionResult:
        """Seeds or updates docs/COLLECTIVE_INDEX.md."""
        repo_path = Path(target_repo).resolve()
        index_file = repo_path / "docs" / "COLLECTIVE_INDEX.md"
        content = CollectiveIndexer.render_collective_index_document(self.records)

        return AnchorInjector.inject(
            InjectionSpec(
                target_file=index_file,
                block_id="master-collective-index",
                content=content,
                create_if_missing=True,
            ),
            repo_root=repo_path,
        )

    def verify_repository(self, target_repo: Path) -> List[VerificationResult]:
        """Verifies all markdown files in target repository for anchor consistency."""
        repo_path = Path(target_repo).resolve()
        results: List[VerificationResult] = []

        for md_path in repo_path.rglob("*.md"):
            if any(part in (".git", ".venv", "venv", "node_modules", "target") for part in md_path.parts):
                continue
            ver_res = AnchorInjector.verify_file(md_path)
            if ver_res.balanced_anchors_count > 0 or not ver_res.is_valid:
                results.append(ver_res)

        return results
