"""
DarkOS CLI: AST Semantic Lifting and Security/SBOM Alignment Handlers.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any
from ..ontology.ontology_alignment import SchemaAligner
from ..ontology.ontology_graph import TypedRDFGraph
from ..ontology.ontology_lifting import ASTSemanticLifter


def handle_lift_command(args: argparse.Namespace) -> int:
    """Lifts Python source code or directories into an RDF graph."""
    target_path = getattr(args, "target", None)
    if not target_path:
        print("Error: Target Python file or directory required", file=sys.stderr)
        return 1

    p = Path(target_path)
    if not p.exists():
        print(f"Error: Target path not found: {target_path}", file=sys.stderr)
        return 1

    graph = TypedRDFGraph()
    try:
        if p.is_file():
            ASTSemanticLifter.lift_file(p, graph=graph)
        else:
            max_depth = getattr(args, "max_depth", 3)
            ASTSemanticLifter.lift_directory(p, graph=graph, max_depth=max_depth)
    except Exception as e:
        print(f"Error lifting {target_path}: {e}", file=sys.stderr)
        return 1

    return _output_graph(graph, args)


def handle_align_command(args: argparse.Namespace) -> int:
    """Aligns SARIF security reports or SPDX/CycloneDX SBOMs into RDF graph."""
    file_path = getattr(args, "file", None)
    if not file_path:
        print("Error: Target JSON report file required", file=sys.stderr)
        return 1

    p = Path(file_path)
    if not p.is_file():
        print(f"Error: File not found: {file_path}", file=sys.stderr)
        return 1

    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        print(f"Error decoding JSON from {file_path}: {e}", file=sys.stderr)
        return 1

    schema_type = getattr(args, "type", "auto").lower()
    graph = TypedRDFGraph()

    try:
        if schema_type == "sarif" or (schema_type == "auto" and "runs" in data):
            SchemaAligner.align_sarif(data, graph=graph)
        elif schema_type in ("sbom", "spdx", "cyclonedx") or (schema_type == "auto" and ("packages" in data or "components" in data)):
            SchemaAligner.align_sbom(data, graph=graph)
        else:
            print(f"Error: Could not determine format for {file_path}. Specify --type [sarif|sbom]", file=sys.stderr)
            return 1
    except Exception as e:
        print(f"Error aligning {file_path}: {e}", file=sys.stderr)
        return 1

    return _output_graph(graph, args)


def _output_graph(graph: TypedRDFGraph, args: argparse.Namespace) -> int:
    """Serializes graph to requested format and destination."""
    fmt = (getattr(args, "format", "turtle") or "turtle").lower()
    if fmt == "turtle":
        output = graph.to_turtle()
    elif fmt in ("ntriples", "nt"):
        output = graph.to_ntriples()
    elif fmt in ("jsonld", "json-ld", "json"):
        output = json.dumps(graph.to_jsonld(), indent=2) + "\n"
    else:
        print(f"Error: Unsupported format '{fmt}'. Choose turtle, ntriples, or jsonld", file=sys.stderr)
        return 1

    out_file = getattr(args, "output", None)
    if out_file:
        Path(out_file).write_text(output, encoding="utf-8")
        print(f"Generated {len(graph)} triples -> {out_file} ({fmt})")
    else:
        sys.stdout.write(output)
    return 0
