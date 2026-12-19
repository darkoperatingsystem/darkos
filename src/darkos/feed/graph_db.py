"""Embedded SQLite knowledge graph store for repository structural models."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

from .models import ArchitectureDigest, GraphEdge, GraphNode


class SQLiteGraphStore:
    """Embedded SQLite property graph store with parameterized operations."""

    def __init__(self, db_path: Optional[Path | str] = None) -> None:
        self.db_path = str(db_path) if db_path else ":memory:"
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        """Initializes relational tables for nodes and edges."""
        with self.conn:
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS nodes (
                    id TEXT PRIMARY KEY,
                    label TEXT NOT NULL,
                    properties_json TEXT NOT NULL
                )
                """
            )
            self.conn.execute(
                """
                CREATE TABLE IF NOT EXISTS edges (
                    source_id TEXT NOT NULL,
                    target_id TEXT NOT NULL,
                    rel_type TEXT NOT NULL,
                    properties_json TEXT NOT NULL,
                    PRIMARY KEY (source_id, target_id, rel_type)
                )
                """
            )
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_nodes_label ON nodes(label)")
            self.conn.execute("CREATE INDEX IF NOT EXISTS idx_edges_rel ON edges(rel_type)")

    def upsert_node(self, node: GraphNode) -> None:
        """Inserts or replaces a node in the graph using parameterized SQL."""
        props = json.dumps(node.properties)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO nodes (id, label, properties_json) VALUES (?, ?, ?)",
                (node.id, node.label, props),
            )

    def upsert_edge(self, edge: GraphEdge) -> None:
        """Inserts or replaces a directed edge in the graph using parameterized SQL."""
        props = json.dumps(edge.properties)
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO edges (source_id, target_id, rel_type, properties_json) VALUES (?, ?, ?, ?)",
                (edge.source_id, edge.target_id, edge.relationship_type, props),
            )

    def ingest_digest(self, digest: ArchitectureDigest) -> None:
        """Ingests an entire ArchitectureDigest into graph nodes and relationships."""
        repo_id = f"repo:{digest.owner}/{digest.repo_name}"
        self.upsert_node(
            GraphNode(
                id=repo_id,
                label="Repository",
                properties={
                    "name": digest.repo_name,
                    "owner": digest.owner,
                    "tagline": digest.tagline,
                    "primary_language": digest.primary_language,
                },
            )
        )

        for lang, count in digest.languages.items():
            lang_id = f"lang:{lang.lower()}"
            self.upsert_node(GraphNode(id=lang_id, label="Language", properties={"name": lang}))
            self.upsert_edge(
                GraphEdge(
                    source_id=repo_id,
                    target_id=lang_id,
                    relationship_type="USES_LANGUAGE",
                    properties={"file_count": count},
                )
            )

        for bs in digest.build_systems:
            bs_id = f"build:{bs.value.lower()}"
            self.upsert_node(GraphNode(id=bs_id, label="BuildSystem", properties={"type": bs.value}))
            self.upsert_edge(
                GraphEdge(source_id=repo_id, target_id=bs_id, relationship_type="USES_BUILD_SYSTEM")
            )

        for cap in digest.capabilities:
            cap_id = f"cap:{cap.value.lower()}"
            self.upsert_node(GraphNode(id=cap_id, label="Capability", properties={"name": cap.value}))
            self.upsert_edge(
                GraphEdge(source_id=repo_id, target_id=cap_id, relationship_type="HAS_CAPABILITY")
            )

        for sym in digest.exported_symbols[:50]:
            sym_id = f"sym:{digest.repo_name}:{sym.name}"
            self.upsert_node(
                GraphNode(
                    id=sym_id,
                    label="Symbol",
                    properties={"name": sym.name, "type": sym.symbol_type, "file": sym.file_path},
                )
            )
            self.upsert_edge(
                GraphEdge(source_id=repo_id, target_id=sym_id, relationship_type="EXPORTS_SYMBOL")
            )

    def get_nodes(self, label: Optional[str] = None) -> List[GraphNode]:
        """Queries graph nodes optionally filtered by label."""
        cur = self.conn.cursor()
        if label:
            cur.execute("SELECT id, label, properties_json FROM nodes WHERE label = ?", (label,))
        else:
            cur.execute("SELECT id, label, properties_json FROM nodes")
        return [
            GraphNode(id=row["id"], label=row["label"], properties=json.loads(row["properties_json"]))
            for row in cur.fetchall()
        ]

    def get_edges(self, rel_type: Optional[str] = None) -> List[GraphEdge]:
        """Queries graph edges optionally filtered by relationship type."""
        cur = self.conn.cursor()
        if rel_type:
            cur.execute(
                "SELECT source_id, target_id, rel_type, properties_json FROM edges WHERE rel_type = ?",
                (rel_type,),
            )
        else:
            cur.execute("SELECT source_id, target_id, rel_type, properties_json FROM edges")
        return [
            GraphEdge(
                source_id=row["source_id"],
                target_id=row["target_id"],
                relationship_type=row["rel_type"],
                properties=json.loads(row["properties_json"]),
            )
            for row in cur.fetchall()
        ]

    def count_nodes(self) -> int:
        """Returns total count of nodes in the graph."""
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM nodes")
        return cur.fetchone()[0]

    def count_edges(self) -> int:
        """Returns total count of edges in the graph."""
        cur = self.conn.cursor()
        cur.execute("SELECT COUNT(*) FROM edges")
        return cur.fetchone()[0]

    def close(self) -> None:
        """Closes the underlying SQLite connection."""
        self.conn.close()
