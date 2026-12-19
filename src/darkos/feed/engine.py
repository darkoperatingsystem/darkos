"""Sensory Graph Engine coordinating repository extraction, graph building, and dossiers."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional, Tuple

from .dossier import DossierSynthesizer
from .extractor import RepoExtractor
from .graph_db import SQLiteGraphStore
from .models import ArchitectureDigest, RepoMetadata

logger = logging.getLogger("darkos.feed")


class SensoryGraphEngine:
    """High-level sensory nervous system engine for in-process codebase indexing."""

    def __init__(self, default_db_path: Optional[Path | str] = None) -> None:
        self.default_db_path = default_db_path

    def index_repository(
        self,
        repo_path: Path,
        output_dir: Optional[Path] = None,
        db_path: Optional[Path | str] = None,
        metadata: Optional[RepoMetadata] = None,
    ) -> ArchitectureDigest:
        """Extracts repository architecture, records knowledge graph, and outputs dossiers."""
        repo_path = repo_path.resolve()
        logger.info(f"Extracting sensory digest for {repo_path}")

        extractor = RepoExtractor(repo_path=repo_path, metadata=metadata)
        digest = extractor.extract()

        # Ingest into SQLite graph store
        target_db = db_path or self.default_db_path or ":memory:"
        graph_store = SQLiteGraphStore(target_db)
        try:
            graph_store.ingest_digest(digest)
        finally:
            if target_db == ":memory:":
                graph_store.close()

        # Output dossiers if directory requested
        if output_dir:
            out_path = Path(output_dir).resolve()
            synthesizer = DossierSynthesizer(digest)
            md_file, json_file = synthesizer.write_dossier(out_path)
            logger.info(f"Dossier written: {md_file}, {json_file}")

        return digest

    def build_graph(
        self, repo_path: Path, db_path: Optional[Path | str] = None
    ) -> SQLiteGraphStore:
        """Extracts repository and returns an open SQLiteGraphStore populated with its entities."""
        repo_path = repo_path.resolve()
        extractor = RepoExtractor(repo_path=repo_path)
        digest = extractor.extract()

        target_db = db_path or ":memory:"
        store = SQLiteGraphStore(target_db)
        store.ingest_digest(digest)
        return store

    def generate_dossier(
        self, repo_path: Path, output_dir: Path
    ) -> Tuple[Path, Path]:
        """Extracts repository and writes markdown/JSON dossier files."""
        digest = self.index_repository(repo_path, output_dir=output_dir)
        synth = DossierSynthesizer(digest)
        return synth.write_dossier(output_dir)
