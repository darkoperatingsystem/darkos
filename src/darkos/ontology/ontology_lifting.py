"""
DarkOS Control Layer: AST-to-RDF Semantic Lifting Engine.
Translates Python AST structures into DSF-O and BFO/CCO ontological entities.
"""

import ast
from pathlib import Path
from typing import Any, List, Optional, Union
from .ontology_graph import DSFO, Literal, Namespace, Node, RDF, RDFS, Triple, TypedRDFGraph, URIRef


class LiftingError(Exception):
    """Base exception for semantic lifting errors."""


class ASTSemanticLifter:
    """Extracts syntax declarations and translates them into typed RDF graph triples."""

    MAX_FILE_SIZE_BYTES = 5 * 1024 * 1024  # 5 MB cap (Inv-Lifting-01)

    @classmethod
    def lift_code(
        cls,
        source: str,
        filename: str = "in_memory.py",
        graph: Optional[TypedRDFGraph] = None,
        repo_name: str = "workspace",
    ) -> TypedRDFGraph:
        """Parses Python source code and populates graph with DSF-O AST entities."""
        g = graph if graph is not None else TypedRDFGraph()
        clean_file = filename.replace("\\", "/").lstrip("/")
        file_id = clean_file.replace("/", "_").replace(".", "_")

        try:
            tree = ast.parse(source, filename=filename)
        except SyntaxError as e:
            raise LiftingError(f"Syntax error lifting {filename}: {e}")

        mod_uri = URIRef(f"urn:darkos:module:{file_id}")
        g.add(mod_uri, RDF.type, DSFO["SourceFile"])
        g.add(mod_uri, RDF.type, DSFO["ASTSyntaxNode"])
        g.add(mod_uri, RDFS.label, Literal(clean_file))
        g.add(mod_uri, DSFO["filePath"], Literal(clean_file))
        g.add(mod_uri, DSFO["lineCount"], Literal(len(source.splitlines())))

        docstring = ast.get_docstring(tree)
        if docstring:
            g.add(mod_uri, RDFS.comment, Literal(docstring.strip()))

        cls._traverse_ast(tree, mod_uri, file_id, g)
        return g

    @classmethod
    def lift_file(
        cls,
        file_path: Union[str, Path],
        graph: Optional[TypedRDFGraph] = None,
        repo_name: str = "workspace",
    ) -> TypedRDFGraph:
        """Reads a local Python source file and lifts it into an RDF graph."""
        path = Path(file_path)
        if not path.is_file():
            raise LiftingError(f"Source file not found: {file_path}")
        if path.stat().st_size > cls.MAX_FILE_SIZE_BYTES:
            raise LiftingError(
                f"File size {path.stat().st_size} exceeds {cls.MAX_FILE_SIZE_BYTES} bytes (Inv-Lifting-01)"
            )
        source = path.read_text(encoding="utf-8")
        return cls.lift_code(source, filename=str(path), graph=graph, repo_name=repo_name)

    @classmethod
    def lift_directory(
        cls,
        dir_path: Union[str, Path],
        graph: Optional[TypedRDFGraph] = None,
        repo_name: str = "workspace",
        max_depth: int = 3,
    ) -> TypedRDFGraph:
        """Recursively lifts all Python files within a directory up to max_depth."""
        root = Path(dir_path)
        if not root.is_dir():
            raise LiftingError(f"Directory not found: {dir_path}")
        g = graph if graph is not None else TypedRDFGraph()

        for path in sorted(root.rglob("*.py")):
            rel = path.relative_to(root)
            if len(rel.parts) <= max_depth and not any(p.startswith((".", "__pycache__", "venv")) for p in rel.parts):
                cls.lift_file(path, graph=g, repo_name=repo_name)
        return g

    @classmethod
    def _traverse_ast(
        cls,
        node: ast.AST,
        mod_uri: URIRef,
        file_id: str,
        graph: TypedRDFGraph,
    ) -> None:
        """Walks AST and constructs typed class, function, and import entities."""
        for child in ast.walk(node):
            if isinstance(child, ast.ClassDef):
                cls_uri = URIRef(f"urn:darkos:class:{file_id}:{child.name}")
                graph.add(cls_uri, RDF.type, DSFO["ClassDefinition"])
                graph.add(cls_uri, RDF.type, DSFO["ASTSyntaxNode"])
                graph.add(cls_uri, RDFS.label, Literal(f"class {child.name}"))
                graph.add(cls_uri, DSFO["name"], Literal(child.name))
                graph.add(cls_uri, DSFO["startLine"], Literal(child.lineno))
                graph.add(mod_uri, DSFO["hasPartNode"], cls_uri)

                doc = ast.get_docstring(child)
                if doc:
                    graph.add(cls_uri, RDFS.comment, Literal(doc.strip()))

                for base in child.bases:
                    base_name = getattr(base, "id", None) or getattr(base, "attr", None)
                    if base_name:
                        graph.add(cls_uri, DSFO["inheritsFrom"], Literal(str(base_name)))

            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                fn_uri = URIRef(f"urn:darkos:function:{file_id}:{child.name}:{child.lineno}")
                graph.add(fn_uri, RDF.type, DSFO["FunctionDefinition"])
                graph.add(fn_uri, RDF.type, DSFO["ASTSyntaxNode"])
                graph.add(fn_uri, RDFS.label, Literal(f"def {child.name}"))
                graph.add(fn_uri, DSFO["name"], Literal(child.name))
                graph.add(fn_uri, DSFO["startLine"], Literal(child.lineno))
                graph.add(mod_uri, DSFO["hasPartNode"], fn_uri)

                doc = ast.get_docstring(child)
                if doc:
                    graph.add(fn_uri, RDFS.comment, Literal(doc.strip()))

            elif isinstance(child, ast.Import):
                for alias in child.names:
                    imp_uri = URIRef(f"urn:darkos:import:{file_id}:{alias.name}")
                    graph.add(imp_uri, RDF.type, DSFO["ImportStatement"])
                    graph.add(imp_uri, RDFS.label, Literal(f"import {alias.name}"))
                    graph.add(imp_uri, DSFO["importedModule"], Literal(alias.name))
                    graph.add(mod_uri, DSFO["hasPartNode"], imp_uri)

            elif isinstance(child, ast.ImportFrom):
                mod = child.module or ""
                for alias in child.names:
                    full_name = f"{mod}.{alias.name}" if mod else alias.name
                    imp_uri = URIRef(f"urn:darkos:import:{file_id}:{full_name}")
                    graph.add(imp_uri, RDF.type, DSFO["ImportStatement"])
                    graph.add(imp_uri, RDFS.label, Literal(f"from {mod} import {alias.name}"))
                    graph.add(imp_uri, DSFO["importedModule"], Literal(full_name))
                    graph.add(mod_uri, DSFO["hasPartNode"], imp_uri)
