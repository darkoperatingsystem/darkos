"""
DarkOS CLI: In-Memory SPARQL 1.1 Querying and RDF Serialization Handlers.
"""

import argparse
import json
from pathlib import Path
import sys
from typing import Any
from ..ontology.ontology_graph import TypedRDFGraph
from ..ontology.ontology_sparql import SPARQLEngine, SPARQLError


def handle_query_command(args: argparse.Namespace) -> int:
    """Executes a SPARQL 1.1 query against a target ontology file."""
    sparql_query = getattr(args, "sparql", None) or getattr(args, "query", None)
    if not sparql_query:
        print("Error: SPARQL query string required (--sparql or positional argument)", file=sys.stderr)
        return 1

    file_path = getattr(args, "file", None)
    graph = TypedRDFGraph()

    if file_path:
        path = Path(file_path)
        if not path.is_file():
            print(f"Error: Target ontology file not found: {file_path}", file=sys.stderr)
            return 1
        graph.parse_turtle(path.read_text(encoding="utf-8"))
    else:
        # Default to loading canonical tier3_factory_domain.ttl if present
        def_path = Path("ontology/tier3_factory_domain.ttl")
        if def_path.is_file():
            graph.parse_turtle(def_path.read_text(encoding="utf-8"))

    try:
        res = SPARQLEngine.execute_query(graph, sparql_query)
    except SPARQLError as e:
        print(f"SPARQL Error: {e}", file=sys.stderr)
        return 1

    if getattr(args, "json", False):
        print(json.dumps(res.to_json(), indent=2))
    else:
        print(res.to_table())
    return 0


def handle_serialize_command(args: argparse.Namespace) -> int:
    """Serializes an input ontology file into Turtle, N-Triples, or JSON-LD."""
    input_file = getattr(args, "input_file", None)
    if not input_file:
        print("Error: Input RDF file required", file=sys.stderr)
        return 1

    path = Path(input_file)
    if not path.is_file():
        print(f"Error: File not found: {input_file}", file=sys.stderr)
        return 1

    graph = TypedRDFGraph()
    try:
        graph.parse_turtle(path.read_text(encoding="utf-8"))
    except Exception as e:
        print(f"Error parsing {input_file}: {e}", file=sys.stderr)
        return 1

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
        print(f"Serialized {len(graph)} triples to {out_file} ({fmt})")
    else:
        sys.stdout.write(output)
    return 0
